"""Behavior tests for Project onboarding."""

import subprocess
from pathlib import Path

import pytest

from argus.onboarding import Onboarding, OnboardingError


def _git_repository(path: Path) -> Path:
    path.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return path


def test_initialize_creates_versioned_project_and_default_team(tmp_path: Path) -> None:
    repository = _git_repository(tmp_path / "sample-project")
    onboarding = Onboarding()

    created = onboarding.initialize(repository)
    loaded = onboarding.inspect(repository)

    assert loaded == created
    assert created.project.schema_version == 1
    assert created.project.name == "sample-project"
    assert {role.id for role in created.team.role_templates} == {
        "builtin:architect@1",
        "builtin:coder@1",
        "builtin:reviewer@1",
        "builtin:tester@1",
    }
    assert {profile.id for profile in created.team.agent_profiles} == {
        "architect",
        "coder",
        "reviewer",
        "tester",
    }
    assert created.team.lead_agent == "architect"
    assert created.team.release_policy.approver == "reviewer"


def test_inspect_accepts_custom_role_template_and_agent_profile_yaml(tmp_path: Path) -> None:
    repository = _git_repository(tmp_path / "custom-project")
    onboarding = Onboarding()
    onboarding.initialize(repository)
    (repository / ".argus" / "team.yaml").write_text(
        """
schema_version: 1
role_templates:
  - id: custom:security-reviewer@1
    description: Reviews security-sensitive changes.
    instructions: Identify concrete vulnerabilities and issue a typed decision.
    task_types: [security_review]
    allowed_tools: [read, test]
agent_profiles:
  - id: security_lead
    role_template: custom:security-reviewer@1
    provider_profile: shared_provider
    model: secure-model
lead_agent: security_lead
release_policy:
  approver: security_lead
  require: approved_and_integrated
""".lstrip(),
        encoding="utf-8",
    )

    setup = onboarding.inspect(repository)

    assert setup.team.lead_agent == "security_lead"
    assert setup.team.role_templates[0].id == "custom:security-reviewer@1"
    assert setup.team.agent_profiles[0].provider_profile == "shared_provider"


def test_inspect_rejects_team_with_unknown_lead_agent(tmp_path: Path) -> None:
    repository = _git_repository(tmp_path / "invalid-team")
    onboarding = Onboarding()
    onboarding.initialize(repository)
    team_path = repository / ".argus" / "team.yaml"
    team_path.write_text(
        team_path.read_text(encoding="utf-8").replace(
            "lead_agent: architect", "lead_agent: missing"
        ),
        encoding="utf-8",
    )

    with pytest.raises(OnboardingError, match="Lead Agent must reference one AgentProfile"):
        onboarding.inspect(repository)


def test_initialize_does_not_overwrite_existing_configuration(tmp_path: Path) -> None:
    repository = _git_repository(tmp_path / "already-initialized")
    onboarding = Onboarding()
    onboarding.initialize(repository)

    with pytest.raises(OnboardingError, match="already exists"):
        onboarding.initialize(repository)


def test_initialize_requires_git_repository(tmp_path: Path) -> None:
    directory = tmp_path / "not-a-repository"
    directory.mkdir()

    with pytest.raises(OnboardingError, match="Not a Git Repository"):
        Onboarding().initialize(directory)
