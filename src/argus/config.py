"""Versioned, declarative configuration models for Argus."""

import re
from typing import Literal, Self
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PROJECT_SCHEMA_VERSION: Literal[2] = 2
TEAM_SCHEMA_VERSION: Literal[1] = 1
PROVIDER_SCHEMA_VERSION: Literal[1] = 1

ProjectSchemaVersion = Literal[2]
TeamSchemaVersion = Literal[1]
ProviderSchemaVersion = Literal[1]
ProviderProtocol = Literal["openai-chat-completions", "openai-responses"]

_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:@-]*$")
_ENVIRONMENT_NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_VERSIONED_ROLE_PATTERN = re.compile(r"^.+@[1-9][0-9]*$")


class ConfigurationError(ValueError):
    """Raised when declarative Argus configuration violates a domain invariant."""


class ConfigModel(BaseModel):
    """Base for strict configuration that must reject unknown fields."""

    model_config = ConfigDict(extra="forbid")


class ProjectConfig(ConfigModel):
    """Repository-owned configuration for one Project."""

    schema_version: ProjectSchemaVersion
    project_id: UUID
    name: str = Field(min_length=1)
    team: str = "team.yaml"
    language: str = Field(min_length=1)
    checks: list[str] = Field(default_factory=list)


class RoleTemplate(ConfigModel):
    """Versioned limits and instructions shared by AgentProfiles."""

    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    instructions: str = Field(min_length=1)
    task_types: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        """Keep identifiers stable and safe to use in declarative references."""
        value = _validate_identifier(value, "RoleTemplate id")
        if not _VERSIONED_ROLE_PATTERN.fullmatch(value):
            raise ValueError("RoleTemplate id must end in a positive @version")
        return value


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

    @field_validator("id", "role_template", "provider_profile")
    @classmethod
    def validate_references(cls, value: str | None, info: object) -> str | None:
        """Reject identifiers that cannot be referenced predictably."""
        if value is None:
            return None
        field_name = getattr(info, "field_name", "reference")
        return _validate_identifier(value, field_name)

    @model_validator(mode="after")
    def validate_model_assignment(self) -> Self:
        """A model is meaningful only as part of a complete provider assignment."""
        if (self.provider_profile is None) != (self.model is None):
            raise ConfigurationError(
                "AgentProfile provider_profile and model must be configured together"
            )
        return self


class ReleasePolicy(ConfigModel):
    """Identifies who may issue a ReleaseDecision for a Team."""

    approver: str = Field(min_length=1)
    require: Literal["approved_and_integrated"] = "approved_and_integrated"
    fallback: str | None = None
    fallback_after_seconds: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_fallback(self) -> Self:
        """Fallback delegation needs both a subject and an explicit delay."""
        if (self.fallback is None) != (self.fallback_after_seconds is None):
            raise ConfigurationError(
                "ReleasePolicy fallback and fallback_after_seconds must be configured together"
            )
        if self.fallback == self.approver:
            raise ConfigurationError("ReleasePolicy fallback must differ from approver")
        return self


class TeamConfig(ConfigModel):
    """Versioned Team configuration with one mandatory Lead Agent."""

    schema_version: TeamSchemaVersion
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
        roles_by_id = {role.id: role for role in self.role_templates}
        for profile in self.agent_profiles:
            disallowed_tools = set(profile.tools) - set(
                roles_by_id[profile.role_template].allowed_tools
            )
            if disallowed_tools:
                tools = ", ".join(sorted(disallowed_tools))
                raise ConfigurationError(
                    f"AgentProfile {profile.id} exceeds RoleTemplate tool permissions: {tools}"
                )
        if self.lead_agent not in profile_ids:
            raise ConfigurationError("Lead Agent must reference one AgentProfile")
        if self.release_policy.approver not in profile_ids:
            raise ConfigurationError("ReleasePolicy approver must reference one AgentProfile")
        if self.release_policy.fallback not in {None, *profile_ids}:
            raise ConfigurationError("ReleasePolicy fallback must reference one AgentProfile")
        return self


class ProviderCapabilities(ConfigModel):
    """Capabilities declared for one OpenAI-compatible ProviderProfile."""

    tool_calling: bool = False
    streaming: bool = False
    structured_outputs: bool = False
    vision: bool = False
    reasoning_controls: bool = False
    model_listing: bool = False


class ProviderProfile(ConfigModel):
    """User-owned, non-secret configuration for a model provider."""

    id: str = Field(min_length=1)
    protocol: ProviderProtocol
    base_url: str = Field(min_length=1)
    api_key_env: str = Field(min_length=1)
    models: list[str] = Field(min_length=1)
    timeout_seconds: int = Field(default=60, ge=1)
    max_retries: int = Field(default=2, ge=0)
    capabilities: ProviderCapabilities = Field(default_factory=ProviderCapabilities)

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        return _validate_identifier(value, "ProviderProfile id")

    @field_validator("api_key_env")
    @classmethod
    def validate_api_key_reference(cls, value: str) -> str:
        if not _ENVIRONMENT_NAME_PATTERN.fullmatch(value):
            raise ValueError("api_key_env must be an environment variable name")
        return value

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("base_url must be an absolute HTTP(S) URL")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("base_url must not contain credentials")
        return value.rstrip("/")

    @field_validator("models")
    @classmethod
    def validate_models(cls, values: list[str]) -> list[str]:
        if any(not value.strip() for value in values):
            raise ValueError("models must contain non-empty model ids")
        if len(values) != len(set(values)):
            raise ValueError("models must contain unique model ids")
        return values


class ProviderConfig(ConfigModel):
    """Versioned user-level collection of reusable ProviderProfiles."""

    schema_version: ProviderSchemaVersion
    profiles: list[ProviderProfile] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_profiles(self) -> Self:
        identifiers = [profile.id for profile in self.profiles]
        if len(identifiers) != len(set(identifiers)):
            raise ConfigurationError("ProviderProfile ids must be unique")
        return self


class ProjectSetup(ConfigModel):
    """Validated Project and Team configuration loaded from one Repository."""

    repository_root: str
    project: ProjectConfig
    team: TeamConfig


def default_team(*, provider_profile: str | None = None, model: str | None = None) -> TeamConfig:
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
        AgentProfile(
            id=name,
            role_template=f"builtin:{name}@1",
            provider_profile=provider_profile,
            model=model,
        )
        for name, _, _ in role_specs
    ]
    return TeamConfig(
        schema_version=TEAM_SCHEMA_VERSION,
        role_templates=roles,
        agent_profiles=profiles,
        lead_agent="architect",
        release_policy=ReleasePolicy(
            approver="reviewer",
            fallback="architect",
            fallback_after_seconds=1800,
        ),
    )


def _validate_identifier(value: str, label: str) -> str:
    if not _IDENTIFIER_PATTERN.fullmatch(value):
        raise ValueError(f"{label} contains unsupported characters")
    return value
