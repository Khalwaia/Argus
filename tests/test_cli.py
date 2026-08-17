"""Tests for the Argus command-line interface."""

import subprocess
from pathlib import Path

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
        ["init", str(repository)],
        env={"ARGUS_STATE_DIR": str(tmp_path / "state")},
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
    state = {"ARGUS_STATE_DIR": str(tmp_path / "state")}
    assert runner.invoke(app, ["init", str(first)], env=state).exit_code == 0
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
    state = {"ARGUS_STATE_DIR": str(tmp_path / "state")}
    assert runner.invoke(app, ["init", str(repository)], env=state).exit_code == 0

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
    state = {"ARGUS_STATE_DIR": str(tmp_path / "state")}
    assert runner.invoke(app, ["init", str(repository)], env=state).exit_code == 0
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
    state = {"ARGUS_STATE_DIR": str(tmp_path / "state")}
    assert runner.invoke(app, ["init", str(repository)], env=state).exit_code == 0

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
    state = {"ARGUS_STATE_DIR": str(tmp_path / "state")}
    assert runner.invoke(app, ["init", str(repository)], env=state).exit_code == 0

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
    state = {"ARGUS_STATE_DIR": str(tmp_path / "state")}
    assert runner.invoke(app, ["init", str(repository)], env=state).exit_code == 0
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
