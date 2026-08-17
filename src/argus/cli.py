"""Command-line interface for Argus."""

import os
from pathlib import Path
from typing import Annotated
from uuid import UUID

import typer
from pydantic import ValidationError

from argus import __version__
from argus.config import AgentProfile, ProviderProfile, RoleTemplate, default_team
from argus.migrations import ConfigurationMigrationError, ConfigurationMigrator
from argus.onboarding import Onboarding, OnboardingError, repository_root
from argus.projects import ProjectRegistry
from argus.providers import ProviderRegistry, ProviderRegistryError
from argus.teams import TeamRegistry, TeamRegistryError

app = typer.Typer(
    name="argus",
    help="Local-first orchestration for safe, parallel AI agent teams.",
    no_args_is_help=True,
    rich_markup_mode="markdown",
)

project_app = typer.Typer(help="Register, inspect, and select Projects.")
app.add_typer(project_app, name="project")
team_app = typer.Typer(help="Inspect and configure the Selected Project's Team.")
app.add_typer(team_app, name="team")
role_app = typer.Typer(help="Create declarative RoleTemplates.")
app.add_typer(role_app, name="role")
agent_app = typer.Typer(help="Add and configure AgentProfiles.")
app.add_typer(agent_app, name="agent")
provider_app = typer.Typer(help="Manage user-level ProviderProfiles.")
app.add_typer(provider_app, name="provider")
config_app = typer.Typer(help="Inspect and explicitly migrate configuration.")
app.add_typer(config_app, name="config")


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"argus {__version__}")
        raise typer.Exit


@app.callback()
def cli(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show the installed Argus version and exit.",
        ),
    ] = False,
) -> None:
    """Run the Argus command-line interface."""


@app.command("init")
def initialize(
    repository: Annotated[
        Path,
        typer.Argument(help="Git Repository to initialize."),
    ] = Path("."),
    preset: Annotated[
        str | None,
        typer.Option("--preset", help="Onboarding preset; currently: default."),
    ] = None,
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="Accept preset defaults without prompts."),
    ] = False,
    provider: Annotated[
        str | None,
        typer.Option("--provider", help="Reusable user-level ProviderProfile id."),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option("--model", help="Model declared by the ProviderProfile."),
    ] = None,
    lead_agent: Annotated[
        str,
        typer.Option("--lead-agent", help="Default Team profile selected as Lead Agent."),
    ] = "architect",
    approver: Annotated[
        str,
        typer.Option("--approver", help="Default Team profile selected as approver."),
    ] = "reviewer",
) -> None:
    """Initialize, smoke-test, register, and select a Project."""
    if preset not in {None, "default"}:
        _fail(f"Unknown onboarding preset: {preset}")
    provider_registry = _provider_registry()
    name: str | None = None
    try:
        if yes:
            provider, model = _resolve_provider_assignment(provider_registry, provider, model)
        else:
            name, provider, model, lead_agent, approver = _interactive_setup(
                repository,
                provider_registry,
                provider,
                model,
                lead_agent,
                approver,
            )
        onboarding = Onboarding(provider_registry)
        setup = onboarding.initialize(
            repository,
            name=name,
            provider_profile=provider,
            model=model,
            lead_agent=lead_agent,
            approver=approver,
        )
        registry = _project_registry()
        project = registry.register(Path(setup.repository_root))
        registry.select(project.project_id)
        report = onboarding.doctor(project.repository_root)
        if not report.ready:
            _fail("Project was initialized but its smoke test failed")
    except (OnboardingError, ProviderRegistryError, ValidationError, ValueError) as error:
        _fail(str(error))
    typer.echo(f"Initialized Project {project.name} ({project.project_id})")
    typer.echo("Selected Project for subsequent commands.")
    typer.echo("Onboarding smoke test passed.")


@project_app.command("add")
def add_project(
    repository: Annotated[Path, typer.Argument(help="Configured Git Repository to add.")],
) -> None:
    """Register an initialized Project."""
    project = _project_registry().register(repository)
    typer.echo(f"Registered Project {project.name} ({project.project_id})")


@project_app.command("list")
def list_projects() -> None:
    """List registered Projects and mark the Selected Project."""
    registry = _project_registry()
    selected = registry.selected()
    selected_id = selected.project_id if selected else None
    for project in registry.list():
        marker = "*" if project.project_id == selected_id else " "
        typer.echo(
            f"{marker} {project.project_id} {project.status} "
            f"{project.name} {project.repository_root}"
        )


@project_app.command("select")
def select_project(
    project_id: Annotated[UUID, typer.Argument(help="Project id to select.")],
) -> None:
    """Choose the default Project for subsequent commands."""
    project = _project_registry().select(project_id)
    typer.echo(f"Selected Project {project.name} ({project.project_id})")


@project_app.command("pause")
def pause_project(
    project_id: Annotated[UUID, typer.Argument(help="Project id to pause.")],
) -> None:
    """Pause a registered Project."""
    project = _project_registry().pause(project_id)
    typer.echo(f"Project {project.name} is {project.status}.")


@project_app.command("archive")
def archive_project(
    project_id: Annotated[UUID, typer.Argument(help="Project id to archive.")],
) -> None:
    """Archive a Project registration without deleting its Repository."""
    project = _project_registry().archive(project_id)
    typer.echo(f"Project {project.name} is {project.status}.")


@team_app.command("show")
def show_team() -> None:
    """Show the Selected Project's resolved Team."""
    try:
        team = TeamRegistry().resolve(_selected_repository())
    except TeamRegistryError as error:
        _fail(f"Cannot show Team: {error}")
    typer.echo(f"Lead Agent: {team.lead_agent}")
    typer.echo(f"ReleasePolicy approver: {team.release_policy.approver}")
    for profile in team.agent_profiles:
        assignment = (
            f" {profile.provider_profile}/{profile.model}" if profile.provider_profile else ""
        )
        typer.echo(f"{profile.id} {profile.role_template}{assignment}")


@team_app.command("validate")
def validate_team() -> None:
    """Validate the Selected Project's Team configuration."""
    report = TeamRegistry().validate(_selected_repository())
    if not report.valid:
        for error in report.errors:
            typer.echo(f"Team is invalid: {error}")
        raise typer.Exit(code=1)
    typer.echo("Team is valid.")


@team_app.command("configure-release")
def configure_release_policy(
    approver: Annotated[str, typer.Option("--approver", help="AgentProfile approver id.")],
    fallback: Annotated[
        str | None,
        typer.Option("--fallback", help="Fallback AgentProfile id."),
    ] = None,
    fallback_after: Annotated[
        int | None,
        typer.Option("--fallback-after", min=1, help="Fallback delay in seconds."),
    ] = None,
) -> None:
    """Configure the ReleasePolicy as one validated change."""
    try:
        team = TeamRegistry().configure_release_policy(
            _selected_repository(),
            approver=approver,
            fallback=fallback,
            fallback_after_seconds=fallback_after,
        )
    except (TeamRegistryError, ValidationError, ValueError) as error:
        _fail(str(error))
    typer.echo(f"ReleasePolicy approver: {team.release_policy.approver}")


@role_app.command("create")
def create_role(
    role_id: Annotated[str, typer.Argument(help="Versioned custom RoleTemplate id.")],
    description: Annotated[str, typer.Option("--description", help="Role purpose.")],
    instructions_file: Annotated[
        Path,
        typer.Option("--instructions-file", help="UTF-8 instructions to embed in Team YAML."),
    ],
    task_type: Annotated[
        list[str] | None,
        typer.Option("--task-type", help="Supported task type; repeatable."),
    ] = None,
    allowed_tool: Annotated[
        list[str] | None,
        typer.Option("--allowed-tool", help="Allowed tool; repeatable."),
    ] = None,
) -> None:
    """Create a declarative custom RoleTemplate for the Selected Project."""
    try:
        instructions = instructions_file.read_text(encoding="utf-8").strip()
        role = RoleTemplate(
            id=role_id,
            description=description,
            instructions=instructions,
            task_types=task_type or [],
            allowed_tools=allowed_tool or [],
        )
        TeamRegistry().create_role(_selected_repository(), role)
    except (OSError, TeamRegistryError, ValidationError, ValueError) as error:
        _fail(str(error))
    typer.echo(f"Created RoleTemplate {role_id}.")


@agent_app.command("add")
def add_agent(
    profile_id: Annotated[str, typer.Argument(help="New AgentProfile id.")],
    role_template: Annotated[str, typer.Argument(help="Referenced RoleTemplate id.")],
    provider: Annotated[
        str | None,
        typer.Option("--provider", help="Reusable ProviderProfile id."),
    ] = None,
    model: Annotated[str | None, typer.Option("--model", help="Provider model id.")] = None,
) -> None:
    """Add an AgentProfile to the Selected Project's Team."""
    try:
        provider, model = _resolve_provider_assignment(_provider_registry(), provider, model)
        profile = AgentProfile(
            id=profile_id,
            role_template=role_template,
            provider_profile=provider,
            model=model,
        )
        TeamRegistry().add_agent(_selected_repository(), profile)
    except (ProviderRegistryError, TeamRegistryError, ValidationError, ValueError) as error:
        _fail(str(error))
    typer.echo(f"Added AgentProfile {profile_id}.")


@agent_app.command("configure")
def configure_agent(
    profile_id: Annotated[str, typer.Argument(help="AgentProfile id to configure.")],
    provider: Annotated[
        str | None,
        typer.Option("--provider", help="Reusable ProviderProfile id."),
    ] = None,
    model: Annotated[str | None, typer.Option("--model", help="Provider model id.")] = None,
    clear_provider: Annotated[
        bool,
        typer.Option("--clear-provider", help="Remove provider and model assignment."),
    ] = False,
    lead: Annotated[
        bool,
        typer.Option("--lead", help="Select this profile as the sole Lead Agent."),
    ] = False,
    release_approver: Annotated[
        bool,
        typer.Option("--release-approver", help="Select this profile as approver."),
    ] = False,
) -> None:
    """Configure provider duties for one AgentProfile as one safe update."""
    try:
        if clear_provider and (provider is not None or model is not None):
            raise ValueError("--clear-provider cannot be combined with --provider or --model")
        current_team = TeamRegistry().resolve(_selected_repository())
        current = next(
            (profile for profile in current_team.agent_profiles if profile.id == profile_id),
            None,
        )
        if current is None:
            raise TeamRegistryError(f"AgentProfile is not configured: {profile_id}")
        if clear_provider:
            provider, model = None, None
        elif provider is None and model is None:
            provider, model = current.provider_profile, current.model
        else:
            provider, model = _resolve_provider_assignment(_provider_registry(), provider, model)
        team = TeamRegistry().configure_agent(
            _selected_repository(),
            profile_id,
            provider_profile=provider,
            model=model,
            make_lead=lead,
            make_approver=release_approver,
        )
    except (ProviderRegistryError, TeamRegistryError, ValidationError, ValueError) as error:
        _fail(str(error))
    typer.echo(f"Configured AgentProfile {profile_id}.")
    typer.echo(f"Lead Agent: {team.lead_agent}")
    typer.echo(f"ReleasePolicy approver: {team.release_policy.approver}")


@provider_app.command("add")
def add_provider(
    profile_id: Annotated[str, typer.Argument(help="Reusable ProviderProfile id.")],
    base_url: Annotated[str, typer.Option("--base-url", help="OpenAI-compatible API root.")],
    api_key_env: Annotated[
        str,
        typer.Option("--api-key-env", help="Environment variable containing the API key."),
    ],
    model: Annotated[
        list[str],
        typer.Option("--model", help="Supported model id; repeatable."),
    ],
    protocol: Annotated[
        str,
        typer.Option("--protocol", help="openai-chat-completions or openai-responses."),
    ] = "openai-responses",
) -> None:
    """Add a non-secret user-level ProviderProfile."""
    try:
        profile = ProviderProfile(
            id=profile_id,
            protocol=protocol,  # type: ignore[arg-type]
            base_url=base_url,
            api_key_env=api_key_env,
            models=model,
        )
        _provider_registry().add(profile)
    except (ProviderRegistryError, ValidationError, ValueError) as error:
        _fail(str(error))
    typer.echo(f"Added ProviderProfile {profile_id}; credential remains in {api_key_env}.")


@provider_app.command("list")
def list_providers() -> None:
    """List reusable ProviderProfiles without reading credentials."""
    try:
        profiles = _provider_registry().list()
    except ProviderRegistryError as error:
        _fail(str(error))
    for profile in profiles:
        typer.echo(
            f"{profile.id} {profile.protocol} {profile.base_url} "
            f"models={','.join(profile.models)} key={profile.api_key_env}"
        )


@config_app.command("migrate")
def migrate_configuration(
    repository: Annotated[
        Path | None,
        typer.Argument(help="Repository; defaults to the Selected Project."),
    ] = None,
) -> None:
    """Explicitly migrate known repository-owned configuration schemas."""
    target = repository if repository is not None else _selected_repository()
    try:
        report = ConfigurationMigrator().migrate(target)
    except ConfigurationMigrationError as error:
        _fail(str(error))
    if report.changed:
        typer.echo(
            f"Migrated Project configuration schema {report.project_from} -> {report.project_to}."
        )
    else:
        typer.echo(f"Project configuration schema {report.project_to} is current.")


@app.command("doctor")
def doctor() -> None:
    """Check local prerequisites and Selected Project configuration."""
    selected = _project_registry().selected()
    repository = selected.repository_root if selected else None
    report = Onboarding(_provider_registry()).doctor(repository)
    for check in report.checks:
        marker = "ok" if check.passed else "error"
        typer.echo(f"[{marker}] {check.name}: {check.detail}")
    if not report.ready:
        raise typer.Exit(code=1)
    typer.echo("Argus is ready.")


@app.command("demo")
def demo() -> None:
    """Run a local smoke demo of the controlled default Team flow."""
    team = default_team()
    flow = " -> ".join(profile.id.title() for profile in team.agent_profiles)
    typer.echo(f"Default Team: {flow}")
    typer.echo(f"Lead Agent: {team.lead_agent}")
    typer.echo(f"ReleasePolicy approver: {team.release_policy.approver}")
    typer.echo("Demo completed successfully; no provider or Repository was modified.")


def _interactive_setup(
    repository: Path,
    registry: ProviderRegistry,
    provider: str | None,
    model: str | None,
    lead_agent: str,
    approver: str,
) -> tuple[str, str | None, str | None, str, str]:
    root = repository_root(repository)
    name = typer.prompt("Project name", default=root.name)
    profiles = registry.list()
    if (
        provider is None
        and profiles
        and typer.confirm("Reuse an existing ProviderProfile?", default=True)
    ):
        provider = typer.prompt("ProviderProfile", default=profiles[0].id)
    if provider is None and typer.confirm("Configure a ProviderProfile now?", default=False):
        profile_id = typer.prompt("ProviderProfile id", default="openai")
        base_url = typer.prompt("Base URL", default="https://api.openai.com/v1")
        api_key_env = typer.prompt("API key environment variable", default="OPENAI_API_KEY")
        provider_model = typer.prompt("Model id")
        registry.add(
            ProviderProfile(
                id=profile_id,
                protocol="openai-responses",
                base_url=base_url,
                api_key_env=api_key_env,
                models=[provider_model],
            )
        )
        provider, model = profile_id, provider_model
    provider, model = _resolve_provider_assignment(registry, provider, model)
    lead_agent = typer.prompt("Lead Agent", default=lead_agent)
    approver = typer.prompt("ReleasePolicy approver", default=approver)
    return name, provider, model, lead_agent, approver


def _resolve_provider_assignment(
    registry: ProviderRegistry,
    provider: str | None,
    model: str | None,
) -> tuple[str | None, str | None]:
    if provider is None:
        if model is not None:
            raise ValueError("--model requires --provider")
        return None, None
    profile = registry.resolve(provider)
    selected_model = model or profile.models[0]
    if selected_model not in profile.models:
        raise ValueError(f"Model {selected_model!r} is not declared by ProviderProfile {provider}")
    return provider, selected_model


def _project_registry() -> ProjectRegistry:
    configured = os.environ.get("ARGUS_STATE_DIR")
    if configured:
        state_directory = Path(configured).expanduser()
    else:
        xdg_state_home = os.environ.get("XDG_STATE_HOME")
        state_directory = (
            Path(xdg_state_home).expanduser() / "argus"
            if xdg_state_home
            else Path.home() / ".local" / "state" / "argus"
        )
    return ProjectRegistry(state_directory / "argus.db")


def _provider_registry() -> ProviderRegistry:
    configured = os.environ.get("ARGUS_CONFIG_DIR")
    if configured:
        config_directory = Path(configured).expanduser()
    else:
        xdg_config_home = os.environ.get("XDG_CONFIG_HOME")
        config_directory = (
            Path(xdg_config_home).expanduser() / "argus"
            if xdg_config_home
            else Path.home() / ".config" / "argus"
        )
    return ProviderRegistry(config_directory / "providers.yaml")


def _selected_repository() -> Path:
    selected = _project_registry().selected()
    if selected is None:
        typer.echo("No Selected Project.")
        raise typer.Exit(code=1)
    return selected.repository_root


def _fail(message: str) -> None:
    typer.echo(f"Error: {message}", err=True)
    raise typer.Exit(code=1)


def main() -> None:
    """Start the command-line application."""
    app()
