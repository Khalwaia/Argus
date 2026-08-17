"""Persistent Project registration and Selected Project management."""

import sqlite3
import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import cast
from uuid import UUID

from argus.onboarding import Onboarding


class ProjectRegistryError(RuntimeError):
    """Raised when a ProjectRegistry operation cannot preserve its invariants."""


class ProjectNotFoundError(ProjectRegistryError):
    """Raised when a requested Project is not registered."""


class ProjectStatus(StrEnum):
    """Lifecycle status of a registered Project."""

    ACTIVE = "active"
    PAUSED = "paused"
    ARCHIVED = "archived"


@dataclass(frozen=True, slots=True)
class Project:
    """A registered Project as exposed by ProjectRegistry."""

    project_id: UUID
    name: str
    repository_root: Path
    repository_identity: str
    status: ProjectStatus


class ProjectRegistry:
    """Persist Project identity and selection behind a small SQLite interface."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path.expanduser().resolve()
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def register(self, repository: Path) -> Project:
        """Register configured Repository idempotently by canonical identity."""
        setup = Onboarding().inspect(repository)
        root = Path(setup.repository_root)
        identity = _repository_identity(root)
        project_id = setup.project.project_id
        with self._connect() as database:
            existing_identity = database.execute(
                "SELECT project_id, name, repository_root, repository_identity, status "
                "FROM projects WHERE repository_identity = ?",
                (identity,),
            ).fetchone()
            if existing_identity is not None:
                project = _project_from_row(existing_identity)
                if project.project_id != project_id:
                    raise ProjectRegistryError(
                        "Repository is already registered with a different project_id"
                    )
                return project

            existing_id = database.execute(
                "SELECT repository_identity FROM projects WHERE project_id = ?",
                (str(project_id),),
            ).fetchone()
            if existing_id is not None:
                raise ProjectRegistryError(
                    "project_id is already registered for a different Repository"
                )
            database.execute(
                "INSERT INTO projects "
                "(project_id, name, repository_root, repository_identity, status) "
                "VALUES (?, ?, ?, ?, ?)",
                (str(project_id), setup.project.name, str(root), identity, ProjectStatus.ACTIVE),
            )
        return Project(
            project_id=project_id,
            name=setup.project.name,
            repository_root=root,
            repository_identity=identity,
            status=ProjectStatus.ACTIVE,
        )

    def list(self) -> list[Project]:
        """List all registered Projects in registration order."""
        with self._connect() as database:
            rows = database.execute(
                "SELECT project_id, name, repository_root, repository_identity, status "
                "FROM projects ORDER BY rowid"
            ).fetchall()
        return [_project_from_row(row) for row in rows]

    def select(self, project_id: UUID) -> Project:
        """Set the Selected Project used by subsequent CLI commands."""
        project = self._get(project_id)
        with self._connect() as database:
            database.execute(
                "INSERT INTO settings (key, value) VALUES ('selected_project_id', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(project_id),),
            )
        return project

    def selected(self) -> Project | None:
        """Return the Selected Project, if the user has selected one."""
        with self._connect() as database:
            row = database.execute(
                "SELECT value FROM settings WHERE key = 'selected_project_id'"
            ).fetchone()
        if row is None:
            return None
        return self._get(UUID(cast(str, row[0])))

    def pause(self, project_id: UUID) -> Project:
        """Pause a Project without removing its registration."""
        return self._set_status(project_id, ProjectStatus.PAUSED)

    def archive(self, project_id: UUID) -> Project:
        """Archive a Project without deleting its Repository."""
        return self._set_status(project_id, ProjectStatus.ARCHIVED)

    def _set_status(self, project_id: UUID, status: ProjectStatus) -> Project:
        self._get(project_id)
        with self._connect() as database:
            database.execute(
                "UPDATE projects SET status = ? WHERE project_id = ?",
                (status, str(project_id)),
            )
        return self._get(project_id)

    def _get(self, project_id: UUID) -> Project:
        with self._connect() as database:
            row = database.execute(
                "SELECT project_id, name, repository_root, repository_identity, status "
                "FROM projects WHERE project_id = ?",
                (str(project_id),),
            ).fetchone()
        if row is None:
            raise ProjectNotFoundError(f"Project is not registered: {project_id}")
        return _project_from_row(row)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._database_path)

    def _initialize(self) -> None:
        with self._connect() as database:
            database.executescript(
                """
                PRAGMA journal_mode = WAL;
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    repository_root TEXT NOT NULL,
                    repository_identity TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL CHECK (status IN ('active', 'paused', 'archived'))
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )


def _repository_identity(repository_root: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(repository_root), "rev-parse", "--git-common-dir"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise ProjectRegistryError(f"Cannot identify Repository: {repository_root}") from error
    common_directory = Path(result.stdout.strip())
    if not common_directory.is_absolute():
        common_directory = repository_root / common_directory
    return str(common_directory.resolve())


def _project_from_row(row: sqlite3.Row | tuple[object, ...]) -> Project:
    project_id, name, root, identity, status = cast(tuple[str, str, str, str, str], row)
    return Project(
        project_id=UUID(project_id),
        name=name,
        repository_root=Path(root),
        repository_identity=identity,
        status=ProjectStatus(status),
    )
