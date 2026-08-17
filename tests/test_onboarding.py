"""Behavior tests for Project onboarding."""

import subprocess
from pathlib import Path

import pytest

from argus.config import ProviderProfile
from argus.onboarding import Onboarding, OnboardingError, detect_project
from argus.providers import ProviderRegistry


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
    assert created.project.schema_version == 2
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


def test_initialize_validates_provider_assignment_against_user_registry(tmp_path: Path) -> None:
    repository = _git_repository(tmp_path / "provider-project")
    registry = ProviderRegistry(tmp_path / "config" / "providers.yaml")
    registry.add(
        ProviderProfile(
            id="shared",
            protocol="openai-responses",
            base_url="https://models.example.test/v1",
            api_key_env="SHARED_API_KEY",
            models=["model-a"],
        )
    )
    onboarding = Onboarding(registry)

    with pytest.raises(OnboardingError, match="configured together"):
        onboarding.initialize(repository, provider_profile="shared")
    with pytest.raises(OnboardingError, match="not declared"):
        onboarding.initialize(repository, provider_profile="shared", model="missing")
    with pytest.raises(OnboardingError, match="not configured"):
        onboarding.initialize(repository, provider_profile="missing", model="model-a")


def test_doctor_reports_missing_selection_and_provider_registry(tmp_path: Path) -> None:
    repository = _git_repository(tmp_path / "doctor-project")
    registry = ProviderRegistry(tmp_path / "config" / "providers.yaml")
    registry.add(
        ProviderProfile(
            id="shared",
            protocol="openai-responses",
            base_url="https://models.example.test/v1",
            api_key_env="SHARED_API_KEY",
            models=["model-a"],
        )
    )
    Onboarding(registry).initialize(repository, provider_profile="shared", model="model-a")

    without_selection = Onboarding(registry).doctor(None)
    without_registry = Onboarding().doctor(repository)

    assert not without_selection.ready
    assert without_selection.checks[-1].detail == "not selected"
    assert not without_registry.ready
    assert without_registry.checks[-1].detail == "registry unavailable"

    providers_path = tmp_path / "config" / "providers.yaml"
    providers_yaml = providers_path.read_text(encoding="utf-8").replace("model-a", "model-b")
    providers_path.write_text(providers_yaml, encoding="utf-8")
    stale_assignment = Onboarding(registry).doctor(repository)
    assert not stale_assignment.ready
    assert "not declared" in stale_assignment.checks[-1].detail


@pytest.mark.parametrize(
    ("marker", "language", "check"),
    [
        ("pyproject.toml", "python", "uv run pytest"),
        ("Cargo.toml", "rust", "cargo test"),
        ("go.mod", "go", "go test ./..."),
        ("package.json", "javascript", "npm test"),
    ],
)
def test_detect_project_language(tmp_path: Path, marker: str, language: str, check: str) -> None:
    repository = tmp_path / language
    repository.mkdir()
    (repository / marker).write_text("", encoding="utf-8")

    assert detect_project(repository) == (language, [check])
