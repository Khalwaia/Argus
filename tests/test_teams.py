"""Behavior tests for the TeamRegistry interface."""

import subprocess
from pathlib import Path

from argus.onboarding import Onboarding
from argus.teams import TeamRegistry


def _initialized_repository(path: Path) -> Path:
    path.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    Onboarding().initialize(path)
    return path


def test_resolve_returns_configured_team(tmp_path: Path) -> None:
    repository = _initialized_repository(tmp_path / "sample")

    team = TeamRegistry().resolve(repository)

    assert team.lead_agent == "architect"
    assert team.release_policy.approver == "reviewer"
    assert [profile.id for profile in team.agent_profiles] == [
        "architect",
        "coder",
        "tester",
        "reviewer",
    ]


def test_validate_reports_invalid_team_without_raising(tmp_path: Path) -> None:
    repository = _initialized_repository(tmp_path / "invalid")
    team_path = repository / ".argus" / "team.yaml"
    team_path.write_text(
        team_path.read_text(encoding="utf-8").replace(
            "lead_agent: architect", "lead_agent: missing"
        ),
        encoding="utf-8",
    )

    report = TeamRegistry().validate(repository)

    assert not report.valid
    assert report.team is None
    assert "Lead Agent must reference one AgentProfile" in report.errors[0]


def test_resolve_rejects_team_reference_outside_argus_directory(tmp_path: Path) -> None:
    repository = _initialized_repository(tmp_path / "escaped")
    project_path = repository / ".argus" / "project.yaml"
    project_path.write_text(
        project_path.read_text(encoding="utf-8").replace(
            "team: team.yaml", "team: ../outside.yaml"
        ),
        encoding="utf-8",
    )
    (repository / "outside.yaml").write_text(
        (repository / ".argus" / "team.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    report = TeamRegistry().validate(repository)

    assert not report.valid
    assert "must stay inside .argus" in report.errors[0]
