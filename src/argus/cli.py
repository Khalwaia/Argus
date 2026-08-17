"""Command-line interface for Argus."""

import os
from pathlib import Path
from typing import Annotated
from uuid import UUID

import typer

from argus import __version__
from argus.config import default_team
from argus.onboarding import Onboarding
from argus.projects import ProjectRegistry
from argus.teams import TeamRegistry, TeamRegistryError

app = typer.Typer(
    name="argus",
    help="Local-first orchestration for safe, parallel AI agent teams.",
    no_args_is_help=True,
    rich_markup_mode="markdown",
)

project_app = typer.Typer(help="Register, inspect, and select Projects.")
app.add_typer(project_app, name="project")
team_app = typer.Typer(help="Inspect and validate the Selected Project's Team.")
app.add_typer(team_app, name="team")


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
) -> None:
    """Initialize, register, and select a Project."""
    setup = Onboarding().initialize(repository)
    registry = _project_registry()
    project = registry.register(Path(setup.repository_root))
    registry.select(project.project_id)
    typer.echo(f"Initialized Project {project.name} ({project.project_id})")
    typer.echo("Selected Project for subsequent commands.")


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
        typer.echo(f"Cannot show Team: {error}")
        raise typer.Exit(code=1) from error
    typer.echo(f"Lead Agent: {team.lead_agent}")
    typer.echo(f"ReleasePolicy approver: {team.release_policy.approver}")
    for profile in team.agent_profiles:
        typer.echo(f"{profile.id} {profile.role_template}")


@team_app.command("validate")
def validate_team() -> None:
    """Validate the Selected Project's Team configuration."""
    report = TeamRegistry().validate(_selected_repository())
    if not report.valid:
        for error in report.errors:
            typer.echo(f"Team is invalid: {error}")
        raise typer.Exit(code=1)
    typer.echo("Team is valid.")


@app.command("doctor")
def doctor() -> None:
    """Check local prerequisites and Selected Project configuration."""
    selected = _project_registry().selected()
    repository = selected.repository_root if selected else None
    report = Onboarding().doctor(repository)
    for check in report.checks:
        marker = "ok" if check.passed else "error"
        typer.echo(f"[{marker}] {check.name}: {check.detail}")
    if not report.ready:
        raise typer.Exit(code=1)
    typer.echo("Argus is ready.")


@app.command("demo")
def demo() -> None:
    """Preview Argus's default Team and controlled review flow."""
    team = default_team()
    flow = " -> ".join(profile.id.title() for profile in team.agent_profiles)
    typer.echo(f"Default Team: {flow}")
    typer.echo(f"Lead Agent: {team.lead_agent}")
    typer.echo(f"ReleasePolicy approver: {team.release_policy.approver}")
    typer.echo("Demo completed successfully; no provider or Repository was modified.")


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


def _selected_repository() -> Path:
    selected = _project_registry().selected()
    if selected is None:
        typer.echo("No Selected Project.")
        raise typer.Exit(code=1)
    return selected.repository_root


def main() -> None:
    """Start the command-line application."""
    app()
