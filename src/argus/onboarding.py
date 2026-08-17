"""Project onboarding behind a small, filesystem-backed interface."""

import os
import subprocess
import tempfile
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import yaml
from pydantic import ValidationError

from argus.config import (
    PROJECT_SCHEMA_VERSION,
    ProjectConfig,
    ProjectSetup,
    TeamConfig,
    default_team,
)
from argus.providers import ProviderRegistry, ProviderRegistryError
from argus.teams import TeamRegistry, TeamRegistryError


class OnboardingError(RuntimeError):
    """Raised when a Repository cannot be initialized or inspected safely."""


@dataclass(frozen=True, slots=True)
class DoctorCheck:
    """One environment or configuration check reported by doctor."""

    name: str
    passed: bool
    detail: str


@dataclass(frozen=True, slots=True)
class DoctorReport:
    """Complete readiness report for local onboarding."""

    checks: tuple[DoctorCheck, ...]

    @property
    def ready(self) -> bool:
        """Whether every required onboarding check passed."""
        return all(check.passed for check in self.checks)


class Onboarding:
    """Initialize and inspect repository-owned Argus configuration."""

    def __init__(self, provider_registry: ProviderRegistry | None = None) -> None:
        self._provider_registry = provider_registry

    def initialize(
        self,
        repository: Path,
        *,
        name: str | None = None,
        provider_profile: str | None = None,
        model: str | None = None,
        lead_agent: str = "architect",
        approver: str = "reviewer",
    ) -> ProjectSetup:
        """Create a versioned Project and configured default Team."""
        root = repository_root(repository)
        config_directory = root / ".argus"
        project_path = config_directory / "project.yaml"
        team_path = config_directory / "team.yaml"
        if project_path.exists() or team_path.exists():
            raise OnboardingError(f"Argus configuration already exists in {root}")
        if (provider_profile is None) != (model is None):
            raise OnboardingError("ProviderProfile and model must be configured together")
        if provider_profile is not None and self._provider_registry is not None:
            try:
                provider = self._provider_registry.resolve(provider_profile)
            except ProviderRegistryError as error:
                raise OnboardingError(str(error)) from error
            if model not in provider.models:
                raise OnboardingError(
                    f"Model {model!r} is not declared by ProviderProfile {provider_profile}"
                )

        language, checks = detect_project(root)
        project = ProjectConfig(
            schema_version=PROJECT_SCHEMA_VERSION,
            project_id=uuid4(),
            name=name or root.name,
            language=language,
            checks=checks,
        )
        team = default_team(provider_profile=provider_profile, model=model).model_copy(
            update={"lead_agent": lead_agent}
        )
        fallback = lead_agent if lead_agent != approver else None
        release_policy = team.release_policy.model_copy(
            update={
                "approver": approver,
                "fallback": fallback,
                "fallback_after_seconds": 1800 if fallback is not None else None,
            }
        )
        team = TeamConfig.model_validate(team.model_copy(update={"release_policy": release_policy}))

        config_directory.mkdir(exist_ok=True)
        try:
            _write_config(project_path, project)
            _write_config(team_path, team)
            return self.inspect(root)
        except BaseException:
            project_path.unlink(missing_ok=True)
            team_path.unlink(missing_ok=True)
            with suppress(OSError):
                config_directory.rmdir()
            raise

    def inspect(self, repository: Path) -> ProjectSetup:
        """Load and validate a Repository's Project and Team configuration."""
        root = repository_root(repository)
        project_path = root / ".argus" / "project.yaml"
        try:
            project = ProjectConfig.model_validate(
                yaml.safe_load(project_path.read_text(encoding="utf-8"))
            )
        except (OSError, ValueError, ValidationError, yaml.YAMLError) as error:
            raise OnboardingError(f"Invalid Argus configuration in {root}: {error}") from error
        try:
            team = TeamRegistry().resolve(root)
        except TeamRegistryError as error:
            raise OnboardingError(f"Invalid Argus configuration in {root}: {error}") from error
        return ProjectSetup(repository_root=str(root), project=project, team=team)

    def doctor(self, selected_repository: Path | None) -> DoctorReport:
        """Check local prerequisites and the Selected Project configuration."""
        checks: list[DoctorCheck] = []
        try:
            result = subprocess.run(
                ["git", "--version"],
                check=True,
                capture_output=True,
                text=True,
            )
            checks.append(DoctorCheck("Git", True, result.stdout.strip()))
        except (OSError, subprocess.CalledProcessError) as error:
            checks.append(DoctorCheck("Git", False, str(error)))

        if selected_repository is None:
            checks.append(DoctorCheck("Selected Project configuration", False, "not selected"))
            return DoctorReport(tuple(checks))

        try:
            setup = self.inspect(selected_repository)
            detail = f"{setup.project.name} ({setup.project.project_id})"
            checks.append(DoctorCheck("Selected Project configuration", True, detail))
        except OnboardingError as error:
            checks.append(DoctorCheck("Selected Project configuration", False, str(error)))
            return DoctorReport(tuple(checks))

        assignments = [
            (profile.provider_profile, profile.model)
            for profile in setup.team.agent_profiles
            if profile.provider_profile is not None
        ]
        provider_ids = {profile_id for profile_id, _ in assignments}
        if not provider_ids:
            checks.append(DoctorCheck("ProviderProfiles", True, "not required for demo"))
        elif self._provider_registry is None:
            checks.append(DoctorCheck("ProviderProfiles", False, "registry unavailable"))
        else:
            try:
                for profile_id, model in assignments:
                    provider = self._provider_registry.resolve(profile_id)
                    if model not in provider.models:
                        raise ProviderRegistryError(
                            f"Model {model!r} is not declared by ProviderProfile {profile_id}"
                        )
                checks.append(
                    DoctorCheck("ProviderProfiles", True, ", ".join(sorted(provider_ids)))
                )
            except ProviderRegistryError as error:
                checks.append(DoctorCheck("ProviderProfiles", False, str(error)))
        return DoctorReport(tuple(checks))


def repository_root(repository: Path) -> Path:
    """Resolve the canonical root of a Git Repository."""
    candidate = repository.expanduser().resolve()
    try:
        result = subprocess.run(
            ["git", "-C", str(candidate), "rev-parse", "--show-toplevel"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise OnboardingError(f"Not a Git Repository: {candidate}") from error
    return Path(result.stdout.strip()).resolve()


def detect_project(repository: Path) -> tuple[str, list[str]]:
    """Detect a conservative language label and reproducible default checks."""
    candidates = (
        ("pyproject.toml", "python", ["uv run pytest"]),
        ("Cargo.toml", "rust", ["cargo test"]),
        ("go.mod", "go", ["go test ./..."]),
        ("package.json", "javascript", ["npm test"]),
    )
    for marker, language, checks in candidates:
        if (repository / marker).is_file():
            return language, checks
    return "unknown", []


def _write_config(path: Path, config: ProjectConfig | TeamConfig) -> None:
    content = yaml.safe_dump(
        config.model_dump(mode="json"),
        allow_unicode=True,
        sort_keys=False,
    )
    descriptor, temporary_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(content)
        temporary_path.chmod(0o644)
        temporary_path.replace(path)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise
