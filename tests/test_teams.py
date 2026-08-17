"""Behavior tests for the TeamRegistry interface."""

import subprocess
from pathlib import Path

import pytest

from argus.config import AgentProfile, RoleTemplate
from argus.onboarding import Onboarding
from argus.teams import TeamRegistry, TeamRegistryError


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


def test_create_role_add_agent_and_configure_protected_duties(tmp_path: Path) -> None:
    repository = _initialized_repository(tmp_path / "custom")
    registry = TeamRegistry()
    role = RoleTemplate(
        id="custom:security@1",
        description="Review security-sensitive changes.",
        instructions="Report concrete vulnerabilities.",
        task_types=["security_review"],
        allowed_tools=["read", "test"],
    )

    registry.create_role(repository, role)
    registry.add_agent(
        repository,
        AgentProfile(
            id="security",
            role_template=role.id,
            provider_profile="shared",
            model="model-a",
        ),
    )
    configured = registry.configure_agent(
        repository,
        "security",
        provider_profile="shared",
        model="model-b",
        make_lead=True,
        make_approver=True,
    )

    assert configured.lead_agent == "security"
    assert configured.release_policy.approver == "security"
    assert configured.release_policy.fallback == "architect"
    security = next(profile for profile in configured.agent_profiles if profile.id == "security")
    assert security.model == "model-b"
    assert TeamRegistry().resolve(repository) == configured


def test_configure_release_policy_is_validated_before_write(tmp_path: Path) -> None:
    repository = _initialized_repository(tmp_path / "policy")
    registry = TeamRegistry()
    original = registry.resolve(repository)

    configured = registry.configure_release_policy(
        repository,
        approver="tester",
        fallback="architect",
        fallback_after_seconds=60,
    )
    assert configured.release_policy.approver == "tester"

    with pytest.raises(ValueError, match="configured together"):
        registry.configure_release_policy(
            repository,
            approver="tester",
            fallback="architect",
            fallback_after_seconds=None,
        )
    assert registry.resolve(repository) == configured
    assert registry.resolve(repository) != original


def test_team_updates_reject_duplicates_builtin_namespace_and_missing_profiles(
    tmp_path: Path,
) -> None:
    repository = _initialized_repository(tmp_path / "invalid-updates")
    registry = TeamRegistry()
    existing_role = registry.resolve(repository).role_templates[0]
    custom_role = RoleTemplate(
        id="custom:new@1",
        description="A custom role.",
        instructions="Do bounded work.",
    )

    with pytest.raises(TeamRegistryError, match="builtin"):
        registry.create_role(repository, existing_role)
    registry.create_role(repository, custom_role)
    with pytest.raises(TeamRegistryError, match="already exists"):
        registry.create_role(repository, custom_role)
    with pytest.raises(TeamRegistryError, match="already exists"):
        registry.add_agent(
            repository,
            AgentProfile(id="coder", role_template="builtin:coder@1"),
        )
    with pytest.raises(TeamRegistryError, match="not configured"):
        registry.configure_agent(
            repository,
            "missing",
            provider_profile=None,
            model=None,
        )
