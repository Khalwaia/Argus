"""Resolve and validate declarative Team configuration."""

from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from argus.config import ProjectConfig, TeamConfig


class TeamRegistryError(RuntimeError):
    """Raised when a Team cannot be resolved from Project configuration."""


@dataclass(frozen=True, slots=True)
class TeamValidationReport:
    """Structured result of validating one Project's Team."""

    valid: bool
    team: TeamConfig | None
    errors: tuple[str, ...]


class TeamRegistry:
    """Resolve repository-owned Team configuration behind a small interface."""

    def resolve(self, repository: Path) -> TeamConfig:
        """Load the Team referenced by a Project configuration."""
        root = repository.expanduser().resolve()
        try:
            config_directory = (root / ".argus").resolve()
            project_path = config_directory / "project.yaml"
            project = ProjectConfig.model_validate(
                yaml.safe_load(project_path.read_text(encoding="utf-8"))
            )
            team_path = (config_directory / project.team).resolve()
            if not team_path.is_relative_to(config_directory):
                raise TeamRegistryError("Team configuration must stay inside .argus")
            return TeamConfig.model_validate(yaml.safe_load(team_path.read_text(encoding="utf-8")))
        except (OSError, ValueError, ValidationError, yaml.YAMLError) as error:
            raise TeamRegistryError(f"Invalid Team configuration in {root}: {error}") from error

    def validate(self, repository: Path) -> TeamValidationReport:
        """Validate a Team without raising for configuration errors."""
        try:
            team = self.resolve(repository)
        except TeamRegistryError as error:
            return TeamValidationReport(valid=False, team=None, errors=(str(error),))
        return TeamValidationReport(valid=True, team=team, errors=())
