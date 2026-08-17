"""Project onboarding behind a small, filesystem-backed interface."""

import subprocess
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import yaml
from pydantic import ValidationError

from argus.config import ProjectConfig, ProjectSetup, TeamConfig, default_team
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

    def initialize(self, repository: Path) -> ProjectSetup:
        """Create a versioned Project and default Team configuration."""
        root = _repository_root(repository)
        config_directory = root / ".argus"
        project_path = config_directory / "project.yaml"
        team_path = config_directory / "team.yaml"
        if project_path.exists() or team_path.exists():
            raise OnboardingError(f"Argus configuration already exists in {root}")

        project = ProjectConfig(project_id=uuid4(), name=root.name)
        team = default_team()
        config_directory.mkdir(exist_ok=True)
        _write_config(project_path, project)
        _write_config(team_path, team)
        return ProjectSetup(repository_root=str(root), project=project, team=team)

    def inspect(self, repository: Path) -> ProjectSetup:
        """Load and validate a Repository's Project and Team configuration."""
        root = _repository_root(repository)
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
        else:
            try:
                setup = self.inspect(selected_repository)
                detail = f"{setup.project.name} ({setup.project.project_id})"
                checks.append(DoctorCheck("Selected Project configuration", True, detail))
            except OnboardingError as error:
                checks.append(DoctorCheck("Selected Project configuration", False, str(error)))
        return DoctorReport(tuple(checks))


def _repository_root(repository: Path) -> Path:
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


def _write_config(path: Path, config: ProjectConfig | TeamConfig) -> None:
    content = yaml.safe_dump(
        config.model_dump(mode="json"),
        allow_unicode=True,
        sort_keys=False,
    )
    path.write_text(content, encoding="utf-8")
