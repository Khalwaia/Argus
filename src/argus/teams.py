"""Resolve, validate, and safely update declarative Team configuration."""

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from argus.config import AgentProfile, ProjectConfig, ReleasePolicy, RoleTemplate, TeamConfig


class TeamRegistryError(RuntimeError):
    """Raised when a Team cannot be resolved or safely updated."""


@dataclass(frozen=True, slots=True)
class TeamValidationReport:
    """Structured result of validating one Project's Team."""

    valid: bool
    team: TeamConfig | None
    errors: tuple[str, ...]


class TeamRegistry:
    """Hide repository-owned Team configuration and atomic updates."""

    def resolve(self, repository: Path) -> TeamConfig:
        """Load the Team referenced by a Project configuration."""
        root = repository.expanduser().resolve()
        try:
            team_path = _team_path(root)
            return TeamConfig.model_validate(yaml.safe_load(team_path.read_text(encoding="utf-8")))
        except TeamRegistryError:
            raise
        except (OSError, ValueError, ValidationError, yaml.YAMLError) as error:
            raise TeamRegistryError(f"Invalid Team configuration in {root}: {error}") from error

    def validate(self, repository: Path) -> TeamValidationReport:
        """Validate a Team without raising for configuration errors."""
        try:
            team = self.resolve(repository)
        except TeamRegistryError as error:
            return TeamValidationReport(valid=False, team=None, errors=(str(error),))
        return TeamValidationReport(valid=True, team=team, errors=())

    def create_role(self, repository: Path, role: RoleTemplate) -> TeamConfig:
        """Append a declarative custom RoleTemplate to a Team."""
        team = self.resolve(repository)
        if role.id.startswith("builtin:"):
            raise TeamRegistryError("Custom RoleTemplate id must not use the builtin: namespace")
        if any(existing.id == role.id for existing in team.role_templates):
            raise TeamRegistryError(f"RoleTemplate already exists: {role.id}")
        return self._save(
            repository,
            team.model_copy(update={"role_templates": [*team.role_templates, role]}),
        )

    def add_agent(self, repository: Path, profile: AgentProfile) -> TeamConfig:
        """Append an AgentProfile after validating all Team references."""
        team = self.resolve(repository)
        if any(existing.id == profile.id for existing in team.agent_profiles):
            raise TeamRegistryError(f"AgentProfile already exists: {profile.id}")
        return self._save(
            repository,
            team.model_copy(update={"agent_profiles": [*team.agent_profiles, profile]}),
        )

    def configure_agent(
        self,
        repository: Path,
        profile_id: str,
        *,
        provider_profile: str | None,
        model: str | None,
        make_lead: bool = False,
        make_approver: bool = False,
    ) -> TeamConfig:
        """Configure an AgentProfile and optionally select its protected Team duties."""
        team = self.resolve(repository)
        matching = [profile for profile in team.agent_profiles if profile.id == profile_id]
        if not matching:
            raise TeamRegistryError(f"AgentProfile is not configured: {profile_id}")
        updated_profile = matching[0].model_copy(
            update={"provider_profile": provider_profile, "model": model}
        )
        profiles = [
            updated_profile if profile.id == profile_id else profile
            for profile in team.agent_profiles
        ]
        policy = team.release_policy
        if make_approver:
            fallback = policy.fallback
            fallback_after = policy.fallback_after_seconds
            if fallback == profile_id:
                fallback = team.lead_agent if team.lead_agent != profile_id else None
                fallback_after = 1800 if fallback is not None else None
            policy = policy.model_copy(
                update={
                    "approver": profile_id,
                    "fallback": fallback,
                    "fallback_after_seconds": fallback_after,
                }
            )
        updated = team.model_copy(
            update={
                "agent_profiles": profiles,
                "lead_agent": profile_id if make_lead else team.lead_agent,
                "release_policy": policy,
            }
        )
        return self._save(repository, updated)

    def configure_release_policy(
        self,
        repository: Path,
        *,
        approver: str,
        fallback: str | None,
        fallback_after_seconds: int | None,
    ) -> TeamConfig:
        """Replace ReleasePolicy as one validated operation."""
        team = self.resolve(repository)
        policy = ReleasePolicy(
            approver=approver,
            fallback=fallback,
            fallback_after_seconds=fallback_after_seconds,
        )
        return self._save(repository, team.model_copy(update={"release_policy": policy}))

    def _save(self, repository: Path, candidate: TeamConfig) -> TeamConfig:
        root = repository.expanduser().resolve()
        try:
            validated = TeamConfig.model_validate(candidate)
            path = _team_path(root)
            content = yaml.safe_dump(
                validated.model_dump(mode="json"),
                allow_unicode=True,
                sort_keys=False,
            )
            descriptor, temporary_name = tempfile.mkstemp(
                dir=path.parent,
                prefix=f".{path.name}.",
            )
            temporary_path = Path(temporary_name)
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                    stream.write(content)
                temporary_path.chmod(0o644)
                temporary_path.replace(path)
            except BaseException:
                temporary_path.unlink(missing_ok=True)
                raise
            return validated
        except TeamRegistryError:
            raise
        except (OSError, ValueError, ValidationError, yaml.YAMLError) as error:
            raise TeamRegistryError(
                f"Cannot update Team configuration in {root}: {error}"
            ) from error


def _team_path(root: Path) -> Path:
    config_directory = (root / ".argus").resolve()
    project_path = config_directory / "project.yaml"
    try:
        project = ProjectConfig.model_validate(
            yaml.safe_load(project_path.read_text(encoding="utf-8"))
        )
    except (OSError, ValueError, ValidationError, yaml.YAMLError) as error:
        raise TeamRegistryError(f"Invalid Team configuration in {root}: {error}") from error
    team_path = (config_directory / project.team).resolve()
    if not team_path.is_relative_to(config_directory):
        raise TeamRegistryError("Team configuration must stay inside .argus")
    return team_path
