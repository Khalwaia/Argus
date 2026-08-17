"""Explicit migrations for repository-owned Argus configuration."""

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID

import yaml
from pydantic import ValidationError

from argus.config import PROJECT_SCHEMA_VERSION, ConfigModel, ProjectConfig, TeamConfig
from argus.onboarding import repository_root


class ConfigurationMigrationError(RuntimeError):
    """Raised when configuration cannot be migrated without guessing intent."""


class ProjectConfigV1(ConfigModel):
    """Previously released Project configuration schema."""

    schema_version: Literal[1]
    project_id: UUID
    name: str
    team: str = "team.yaml"


@dataclass(frozen=True, slots=True)
class MigrationReport:
    """Result of migrating one Repository's configuration."""

    changed: bool
    project_from: int
    project_to: int


class ConfigurationMigrator:
    """Upgrade configuration only when explicitly requested by the user."""

    def migrate(self, repository: Path) -> MigrationReport:
        """Migrate known Project schemas and atomically replace validated YAML."""
        root = repository_root(repository)
        config_directory = (root / ".argus").resolve()
        project_path = config_directory / "project.yaml"
        raw_project = _load_mapping(project_path)
        version = raw_project.get("schema_version")
        if not isinstance(version, int):
            raise ConfigurationMigrationError("Project schema_version is required")
        if version == PROJECT_SCHEMA_VERSION:
            _validate_current_configuration(config_directory, raw_project)
            return MigrationReport(False, version, version)
        if version != 1:
            raise ConfigurationMigrationError(
                f"No Project configuration migration from schema {version} "
                f"to {PROJECT_SCHEMA_VERSION}"
            )

        try:
            previous = ProjectConfigV1.model_validate(raw_project)
            migrated_data = {
                **previous.model_dump(mode="json"),
                "schema_version": PROJECT_SCHEMA_VERSION,
                "language": "unknown",
                "checks": [],
            }
            migrated = ProjectConfig.model_validate(migrated_data)
            _validate_team(config_directory, migrated.team)
        except (ValueError, ValidationError) as error:
            raise ConfigurationMigrationError(f"Invalid configuration: {error}") from error

        _atomic_write_yaml(project_path, migrated.model_dump(mode="json"))
        return MigrationReport(True, version, PROJECT_SCHEMA_VERSION)


def _validate_current_configuration(config_directory: Path, raw_project: dict[str, object]) -> None:
    try:
        project = ProjectConfig.model_validate(raw_project)
        _validate_team(config_directory, project.team)
    except (ValueError, ValidationError) as error:
        raise ConfigurationMigrationError(f"Invalid configuration: {error}") from error


def _validate_team(config_directory: Path, team_reference: str) -> None:
    team_path = (config_directory / team_reference).resolve()
    if not team_path.is_relative_to(config_directory):
        raise ConfigurationMigrationError("Team configuration must stay inside .argus")
    TeamConfig.model_validate(_load_mapping(team_path))


def _load_mapping(path: Path) -> dict[str, object]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ConfigurationMigrationError(f"Cannot load {path}: {error}") from error
    if not isinstance(value, dict):
        raise ConfigurationMigrationError(f"Configuration must be a mapping: {path}")
    return value


def _atomic_write_yaml(path: Path, data: dict[str, object]) -> None:
    content = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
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
