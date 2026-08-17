"""Behavior tests for explicit configuration migrations."""

import subprocess
from pathlib import Path

import pytest
import yaml

from argus.migrations import ConfigurationMigrationError, ConfigurationMigrator
from argus.onboarding import Onboarding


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


def _downgrade_project_to_v1(repository: Path) -> Path:
    path = repository / ".argus" / "project.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["schema_version"] = 1
    data.pop("language")
    data.pop("checks")
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def test_migrate_project_v1_to_v2_and_report_current_schema(tmp_path: Path) -> None:
    repository = _initialized_repository(tmp_path / "sample")
    project_path = _downgrade_project_to_v1(repository)
    migrator = ConfigurationMigrator()

    migrated = migrator.migrate(repository)
    current = migrator.migrate(repository)

    assert migrated.changed
    assert (migrated.project_from, migrated.project_to) == (1, 2)
    assert not current.changed
    assert Onboarding().inspect(repository).project.language == "unknown"
    assert "schema_version: 2" in project_path.read_text(encoding="utf-8")


@pytest.mark.parametrize("version", [None, 99])
def test_migration_rejects_missing_or_unknown_schema(tmp_path: Path, version: int | None) -> None:
    repository = _initialized_repository(tmp_path / f"invalid-{version}")
    project_path = repository / ".argus" / "project.yaml"
    data = yaml.safe_load(project_path.read_text(encoding="utf-8"))
    if version is None:
        data.pop("schema_version")
    else:
        data["schema_version"] = version
    project_path.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(ConfigurationMigrationError, match="schema"):
        ConfigurationMigrator().migrate(repository)


def test_migration_rejects_team_path_escape_without_writing(tmp_path: Path) -> None:
    repository = _initialized_repository(tmp_path / "escaped")
    project_path = _downgrade_project_to_v1(repository)
    original = yaml.safe_load(project_path.read_text(encoding="utf-8"))
    original["team"] = "../outside.yaml"
    project_path.write_text(yaml.safe_dump(original), encoding="utf-8")

    with pytest.raises(ConfigurationMigrationError, match="must stay inside"):
        ConfigurationMigrator().migrate(repository)

    assert yaml.safe_load(project_path.read_text(encoding="utf-8"))["schema_version"] == 1
