"""Tests for the Argus command-line interface."""

import subprocess
from pathlib import Path

import yaml
from pytest import MonkeyPatch
from typer.testing import CliRunner

from argus import __version__
from argus import cli as cli_module
from argus.cli import app
from argus.onboarding import Onboarding

runner = CliRunner()


def test_help_describes_argus() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "Local-first orchestration" in result.stdout


def test_version_reports_package_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.stdout.strip() == f"argus {__version__}"


def test_main_starts_application(monkeypatch: MonkeyPatch) -> None:
    called = False

    def fake_app() -> None:
        nonlocal called
        called = True

    monkeypatch.setattr(cli_module, "app", fake_app)

    cli_module.main()

    assert called


def test_init_creates_registers_and_selects_project(tmp_path: Path) -> None:
    repository = tmp_path / "sample-project"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        check=True,
        capture_output=True,
        text=True,
    )

    result = runner.invoke(
        app,
        ["init", str(repository), "--preset", "default", "--yes"],
        env={
            "ARGUS_STATE_DIR": str(tmp_path / "state"),
            "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
        },
    )

    assert result.exit_code == 0
    assert "Initialized Project sample-project" in result.stdout
    assert "Selected Project" in result.stdout
    assert (repository / ".argus" / "project.yaml").is_file()
    assert (repository / ".argus" / "team.yaml").is_file()


def test_project_add_list_and_select(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    for repository in (first, second):
        repository.mkdir()
        subprocess.run(
            ["git", "init", "--quiet", str(repository)],
            check=True,
            capture_output=True,
            text=True,
        )
    state = {
        "ARGUS_STATE_DIR": str(tmp_path / "state"),
        "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert (
        runner.invoke(
            app, ["init", str(first), "--preset", "default", "--yes"], env=state
        ).exit_code
        == 0
    )
    second_setup = Onboarding().initialize(second)

    added = runner.invoke(app, ["project", "add", str(second)], env=state)
    listed = runner.invoke(app, ["project", "list"], env=state)
    selected = runner.invoke(
        app,
        ["project", "select", str(second_setup.project.project_id)],
        env=state,
    )
    listed_after_selection = runner.invoke(app, ["project", "list"], env=state)

    assert added.exit_code == 0
    assert listed.exit_code == 0
    assert "first" in listed.stdout
    assert "second" in listed.stdout
    assert selected.exit_code == 0
    assert "Selected Project second" in selected.stdout
    selected_line = next(
        line for line in listed_after_selection.stdout.splitlines() if "second" in line
    )
    assert selected_line.startswith("*")


def test_doctor_checks_git_and_selected_project(tmp_path: Path) -> None:
    repository = tmp_path / "sample"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        check=True,
        capture_output=True,
        text=True,
    )
    state = {
        "ARGUS_STATE_DIR": str(tmp_path / "state"),
        "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert (
        runner.invoke(
            app,
            ["init", str(repository), "--preset", "default", "--yes"],
            env=state,
        ).exit_code
        == 0
    )

    result = runner.invoke(app, ["doctor"], env=state)

    assert result.exit_code == 0
    assert "[ok] Git" in result.stdout
    assert "[ok] Selected Project configuration" in result.stdout
    assert "Argus is ready" in result.stdout


def test_demo_previews_default_team_without_setup(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        ["demo"],
        env={"ARGUS_STATE_DIR": str(tmp_path / "empty-state")},
    )

    assert result.exit_code == 0
    assert "Architect -> Coder -> Tester -> Reviewer" in result.stdout
    assert "Lead Agent: architect" in result.stdout
    assert "ReleasePolicy approver: reviewer" in result.stdout
    assert "Demo completed successfully" in result.stdout


def test_project_pause_and_archive(tmp_path: Path) -> None:
    repository = tmp_path / "sample"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        check=True,
        capture_output=True,
        text=True,
    )
    state = {
        "ARGUS_STATE_DIR": str(tmp_path / "state"),
        "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert (
        runner.invoke(
            app,
            ["init", str(repository), "--preset", "default", "--yes"],
            env=state,
        ).exit_code
        == 0
    )
    project_id = Onboarding().inspect(repository).project.project_id

    paused = runner.invoke(app, ["project", "pause", str(project_id)], env=state)
    archived = runner.invoke(app, ["project", "archive", str(project_id)], env=state)

    assert paused.exit_code == 0
    assert "Project sample is paused" in paused.stdout
    assert archived.exit_code == 0
    assert "Project sample is archived" in archived.stdout


def test_team_show_displays_selected_projects_team(tmp_path: Path) -> None:
    repository = tmp_path / "sample"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        check=True,
        capture_output=True,
        text=True,
    )
    state = {
        "ARGUS_STATE_DIR": str(tmp_path / "state"),
        "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert (
        runner.invoke(
            app,
            ["init", str(repository), "--preset", "default", "--yes"],
            env=state,
        ).exit_code
        == 0
    )

    result = runner.invoke(app, ["team", "show"], env=state)

    assert result.exit_code == 0
    assert "Lead Agent: architect" in result.stdout
    assert "ReleasePolicy approver: reviewer" in result.stdout
    assert "architect builtin:architect@1" in result.stdout
    assert "reviewer builtin:reviewer@1" in result.stdout


def test_team_validate_accepts_selected_projects_team(tmp_path: Path) -> None:
    repository = tmp_path / "sample"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        check=True,
        capture_output=True,
        text=True,
    )
    state = {
        "ARGUS_STATE_DIR": str(tmp_path / "state"),
        "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert (
        runner.invoke(
            app,
            ["init", str(repository), "--preset", "default", "--yes"],
            env=state,
        ).exit_code
        == 0
    )

    result = runner.invoke(app, ["team", "validate"], env=state)

    assert result.exit_code == 0
    assert "Team is valid" in result.stdout


def test_team_validate_reports_configuration_error(tmp_path: Path) -> None:
    repository = tmp_path / "sample"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        check=True,
        capture_output=True,
        text=True,
    )
    state = {
        "ARGUS_STATE_DIR": str(tmp_path / "state"),
        "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
    }
    assert (
        runner.invoke(
            app,
            ["init", str(repository), "--preset", "default", "--yes"],
            env=state,
        ).exit_code
        == 0
    )
    team_path = repository / ".argus" / "team.yaml"
    team_path.write_text(
        team_path.read_text(encoding="utf-8").replace(
            "lead_agent: architect", "lead_agent: missing"
        ),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["team", "validate"], env=state)

    assert result.exit_code == 1
    assert "Team is invalid" in result.stdout
    assert "Lead Agent must reference one AgentProfile" in result.stdout


def test_provider_is_reused_by_two_projects_and_custom_team_via_cli(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    for repository in (first, second):
        repository.mkdir()
        subprocess.run(
            ["git", "init", "--quiet", str(repository)],
            check=True,
            capture_output=True,
            text=True,
        )
    env = {
        "ARGUS_STATE_DIR": str(tmp_path / "state"),
        "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
    }

    added_provider = runner.invoke(
        app,
        [
            "provider",
            "add",
            "shared",
            "--base-url",
            "https://models.example.test/v1",
            "--api-key-env",
            "SHARED_API_KEY",
            "--model",
            "model-a",
            "--model",
            "model-b",
        ],
        env=env,
    )
    listed_provider = runner.invoke(app, ["provider", "list"], env=env)
    first_init = runner.invoke(
        app,
        ["init", str(first), "--preset", "default", "--yes", "--provider", "shared"],
        env=env,
    )
    second_init = runner.invoke(
        app,
        [
            "init",
            str(second),
            "--preset",
            "default",
            "--yes",
            "--provider",
            "shared",
            "--model",
            "model-b",
        ],
        env=env,
    )

    instructions = tmp_path / "security.md"
    instructions.write_text("Review concrete security risks.\n", encoding="utf-8")
    created_role = runner.invoke(
        app,
        [
            "role",
            "create",
            "custom:security@1",
            "--description",
            "Reviews security changes.",
            "--instructions-file",
            str(instructions),
            "--task-type",
            "security_review",
            "--allowed-tool",
            "read",
        ],
        env=env,
    )
    added_agent = runner.invoke(
        app,
        [
            "agent",
            "add",
            "security",
            "custom:security@1",
            "--provider",
            "shared",
            "--model",
            "model-a",
        ],
        env=env,
    )
    configured_agent = runner.invoke(
        app,
        [
            "agent",
            "configure",
            "security",
            "--model",
            "model-b",
            "--provider",
            "shared",
            "--lead",
            "--release-approver",
        ],
        env=env,
    )
    configured_release = runner.invoke(
        app,
        [
            "team",
            "configure-release",
            "--approver",
            "security",
            "--fallback",
            "architect",
            "--fallback-after",
            "60",
        ],
        env=env,
    )
    preserved_assignment = runner.invoke(
        app,
        ["agent", "configure", "security"],
        env=env,
    )
    shown = runner.invoke(app, ["team", "show"], env=env)
    doctor_result = runner.invoke(app, ["doctor"], env=env)

    for result in (
        added_provider,
        listed_provider,
        first_init,
        second_init,
        created_role,
        added_agent,
        configured_agent,
        configured_release,
        preserved_assignment,
        shown,
        doctor_result,
    ):
        assert result.exit_code == 0, result.stdout
    assert "SHARED_API_KEY" in listed_provider.stdout
    assert "Onboarding smoke test passed" in first_init.stdout
    assert "Lead Agent: security" in configured_agent.stdout
    assert "security custom:security@1 shared/model-b" in shown.stdout
    assert "[ok] ProviderProfiles: shared" in doctor_result.stdout
    assert Onboarding().inspect(first).team.agent_profiles[0].provider_profile == "shared"
    assert Onboarding().inspect(second).team.agent_profiles[0].model == "model-b"
    assert "SHARED_API_KEY" not in (second / ".argus" / "team.yaml").read_text(encoding="utf-8")

    cleared = runner.invoke(
        app,
        ["agent", "configure", "security", "--clear-provider"],
        env=env,
    )
    invalid_clear = runner.invoke(
        app,
        [
            "agent",
            "configure",
            "security",
            "--clear-provider",
            "--provider",
            "shared",
        ],
        env=env,
    )
    assert cleared.exit_code == 0
    assert invalid_clear.exit_code == 1
    assert "cannot be combined" in invalid_clear.stderr


def test_interactive_init_can_create_user_provider(tmp_path: Path) -> None:
    repository = tmp_path / "interactive"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        check=True,
        capture_output=True,
        text=True,
    )
    env = {
        "ARGUS_STATE_DIR": str(tmp_path / "state"),
        "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
    }

    result = runner.invoke(
        app,
        ["init", str(repository)],
        input="\ny\n\n\n\nmodel-a\n\n\n",
        env=env,
    )

    assert result.exit_code == 0, result.stdout
    assert "Configure a ProviderProfile now?" in result.stdout
    assert Onboarding().inspect(repository).team.agent_profiles[0].provider_profile == "openai"
    provider_yaml = (tmp_path / "config" / "providers.yaml").read_text(encoding="utf-8")
    assert "api_key_env: OPENAI_API_KEY" in provider_yaml


def test_config_migrate_command_upgrades_selected_project(tmp_path: Path) -> None:
    repository = tmp_path / "migration"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        check=True,
        capture_output=True,
        text=True,
    )
    env = {
        "ARGUS_STATE_DIR": str(tmp_path / "state"),
        "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
    }
    initialized = runner.invoke(
        app,
        ["init", str(repository), "--preset", "default", "--yes"],
        env=env,
    )
    assert initialized.exit_code == 0
    project_path = repository / ".argus" / "project.yaml"
    data = yaml.safe_load(project_path.read_text(encoding="utf-8"))
    data["schema_version"] = 1
    data.pop("language")
    data.pop("checks")
    project_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    migrated = runner.invoke(app, ["config", "migrate"], env=env)
    current = runner.invoke(app, ["config", "migrate"], env=env)

    assert migrated.exit_code == 0
    assert "schema 1 -> 2" in migrated.stdout
    assert current.exit_code == 0
    assert "schema 2 is current" in current.stdout


def test_cli_rejects_unknown_preset_and_incomplete_provider_assignment(tmp_path: Path) -> None:
    repository = tmp_path / "invalid"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        check=True,
        capture_output=True,
        text=True,
    )
    env = {
        "ARGUS_STATE_DIR": str(tmp_path / "state"),
        "ARGUS_CONFIG_DIR": str(tmp_path / "config"),
    }

    bad_preset = runner.invoke(
        app,
        ["init", str(repository), "--preset", "unknown", "--yes"],
        env=env,
    )
    bad_model = runner.invoke(
        app,
        ["init", str(repository), "--preset", "default", "--yes", "--model", "x"],
        env=env,
    )

    assert bad_preset.exit_code == 1
    assert "Unknown onboarding preset" in bad_preset.stderr
    assert bad_model.exit_code == 1
    assert "--model requires --provider" in bad_model.stderr
