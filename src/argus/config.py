"""Versioned, declarative configuration models for Argus Projects and Teams."""

from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

SchemaVersion = Literal[1]


class ConfigurationError(ValueError):
    """Raised when declarative Argus configuration violates a domain invariant."""


class ConfigModel(BaseModel):
    """Base for strict configuration that must reject unknown fields."""

    model_config = ConfigDict(extra="forbid")


class ProjectConfig(ConfigModel):
    """Repository-owned configuration for one Project."""

    schema_version: SchemaVersion = 1
    project_id: UUID
    name: str = Field(min_length=1)
    team: str = "team.yaml"


class RoleTemplate(ConfigModel):
    """Versioned limits and instructions shared by AgentProfiles."""

    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    instructions: str = Field(min_length=1)
    task_types: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)


class AgentLimits(ConfigModel):
    """Resource limits applied to one AgentProfile."""

    max_attempts: int = Field(default=3, ge=1)
    max_concurrency: int = Field(default=1, ge=1)
    timeout_seconds: int = Field(default=900, ge=1)


class AgentProfile(ConfigModel):
    """Project Team participant configured from a RoleTemplate."""

    id: str = Field(min_length=1)
    role_template: str = Field(min_length=1)
    provider_profile: str | None = None
    model: str | None = None
    system_instructions: str = ""
    tools: list[str] = Field(default_factory=list)
    limits: AgentLimits = Field(default_factory=AgentLimits)


class ReleasePolicy(ConfigModel):
    """Identifies who may issue a ReleaseDecision for a Team."""

    approver: str = Field(min_length=1)
    require: Literal["approved_and_integrated"] = "approved_and_integrated"
    fallback: str | None = None
    fallback_after_seconds: int | None = Field(default=None, ge=1)


class TeamConfig(ConfigModel):
    """Versioned Team configuration with one mandatory Lead Agent."""

    schema_version: SchemaVersion = 1
    role_templates: list[RoleTemplate] = Field(min_length=1)
    agent_profiles: list[AgentProfile] = Field(min_length=1)
    lead_agent: str = Field(min_length=1)
    release_policy: ReleasePolicy

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        role_ids = [role.id for role in self.role_templates]
        profile_ids = [profile.id for profile in self.agent_profiles]
        if len(role_ids) != len(set(role_ids)):
            raise ConfigurationError("RoleTemplate ids must be unique")
        if len(profile_ids) != len(set(profile_ids)):
            raise ConfigurationError("AgentProfile ids must be unique")

        unknown_roles = {profile.role_template for profile in self.agent_profiles} - set(role_ids)
        if unknown_roles:
            unknown = ", ".join(sorted(unknown_roles))
            raise ConfigurationError(f"AgentProfiles reference unknown RoleTemplates: {unknown}")
        if self.lead_agent not in profile_ids:
            raise ConfigurationError("Lead Agent must reference one AgentProfile")
        if self.release_policy.approver not in profile_ids:
            raise ConfigurationError("ReleasePolicy approver must reference one AgentProfile")
        if self.release_policy.fallback not in {None, *profile_ids}:
            raise ConfigurationError("ReleasePolicy fallback must reference one AgentProfile")
        return self


class ProjectSetup(ConfigModel):
    """Validated Project and Team configuration loaded from one Repository."""

    repository_root: str
    project: ProjectConfig
    team: TeamConfig


def default_team() -> TeamConfig:
    """Create the built-in four-profile Team for a new Project."""
    role_specs = (
        (
            "architect",
            "Plans, decomposes, delegates, and replans work.",
            "Produce typed Plans and TaskProposals within Argus policies.",
        ),
        (
            "coder",
            "Implements an explicitly scoped ChangeSet.",
            "Change only paths covered by the Task ResourceClaims.",
        ),
        (
            "tester",
            "Creates checks and evaluates their results.",
            "Verify ChangeSets through reproducible project checks.",
        ),
        (
            "reviewer",
            "Reviews a ChangeSet and issues typed decisions.",
            "Evaluate the ChangeSet and issue a ReleaseDecision.",
        ),
    )
    roles = [
        RoleTemplate(
            id=f"builtin:{name}@1",
            description=description,
            instructions=instructions,
        )
        for name, description, instructions in role_specs
    ]
    profiles = [
        AgentProfile(id=name, role_template=f"builtin:{name}@1") for name, _, _ in role_specs
    ]
    return TeamConfig(
        role_templates=roles,
        agent_profiles=profiles,
        lead_agent="architect",
        release_policy=ReleasePolicy(approver="reviewer", fallback="architect"),
    )
