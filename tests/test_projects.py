"""Behavior tests for the ProjectRegistry interface."""

import subprocess
from pathlib import Path

from argus.onboarding import Onboarding
from argus.projects import ProjectRegistry, ProjectStatus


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


def test_register_list_and_select_isolated_projects(tmp_path: Path) -> None:
    first_repository = _initialized_repository(tmp_path / "first")
    second_repository = _initialized_repository(tmp_path / "second")
    registry = ProjectRegistry(tmp_path / "state" / "argus.db")

    first = registry.register(first_repository)
    second = registry.register(second_repository)

    assert first.project_id != second.project_id
    assert registry.list() == [first, second]
    assert registry.selected() is None

    registry.select(second.project_id)

    assert registry.selected() == second
    assert registry.register(second_repository) == second


def test_pause_and_archive_change_project_status(tmp_path: Path) -> None:
    repository = _initialized_repository(tmp_path / "sample")
    registry = ProjectRegistry(tmp_path / "state" / "argus.db")
    project = registry.register(repository)

    paused = registry.pause(project.project_id)
    archived = registry.archive(project.project_id)

    assert paused.status is ProjectStatus.PAUSED
    assert archived.status is ProjectStatus.ARCHIVED
    assert registry.list() == [archived]
