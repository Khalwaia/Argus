"""Invariant tests for versioned declarative configuration."""

import pytest
from pydantic import ValidationError

from argus.config import AgentProfile, ReleasePolicy, RoleTemplate, TeamConfig, default_team


def test_agent_provider_and_model_are_configured_together() -> None:
    with pytest.raises(ValidationError, match="configured together"):
        AgentProfile(
            id="coder",
            role_template="builtin:coder@1",
            provider_profile="shared",
        )


def test_release_policy_requires_safe_distinct_fallback() -> None:
    with pytest.raises(ValidationError, match="configured together"):
        ReleasePolicy(approver="reviewer", fallback="architect")
    with pytest.raises(ValidationError, match="must differ"):
        ReleasePolicy(
            approver="reviewer",
            fallback="reviewer",
            fallback_after_seconds=30,
        )


def test_team_rejects_duplicate_and_unknown_references() -> None:
    team = default_team()
    duplicate_roles = team.model_copy(
        update={"role_templates": [team.role_templates[0], team.role_templates[0]]}
    )
    with pytest.raises(ValidationError, match="RoleTemplate ids must be unique"):
        TeamConfig.model_validate(duplicate_roles)

    duplicate_profiles = team.model_copy(
        update={"agent_profiles": [team.agent_profiles[0], team.agent_profiles[0]]}
    )
    with pytest.raises(ValidationError, match="AgentProfile ids must be unique"):
        TeamConfig.model_validate(duplicate_profiles)

    unknown_role_profile = team.agent_profiles[0].model_copy(
        update={"role_template": "custom:missing@1"}
    )
    unknown_role = team.model_copy(update={"agent_profiles": [unknown_role_profile]})
    with pytest.raises(ValidationError, match="unknown RoleTemplates"):
        TeamConfig.model_validate(unknown_role)


def test_team_rejects_unknown_release_policy_references() -> None:
    team = default_team()
    unknown_approver = team.model_copy(update={"release_policy": ReleasePolicy(approver="missing")})
    with pytest.raises(ValidationError, match="approver must reference"):
        TeamConfig.model_validate(unknown_approver)

    unknown_fallback = team.model_copy(
        update={
            "release_policy": ReleasePolicy(
                approver="reviewer",
                fallback="missing",
                fallback_after_seconds=10,
            )
        }
    )
    with pytest.raises(ValidationError, match="fallback must reference"):
        TeamConfig.model_validate(unknown_fallback)


def test_agent_tools_cannot_exceed_role_template_permissions() -> None:
    team = default_team()
    coder = team.agent_profiles[1].model_copy(update={"tools": ["shell"]})
    candidate = team.model_copy(
        update={
            "agent_profiles": [
                team.agent_profiles[0],
                coder,
                *team.agent_profiles[2:],
            ]
        }
    )

    with pytest.raises(ValidationError, match="exceeds RoleTemplate tool permissions"):
        TeamConfig.model_validate(candidate)


def test_role_template_id_requires_explicit_version() -> None:
    with pytest.raises(ValidationError, match="positive @version"):
        RoleTemplate(id="custom:security", description="Security", instructions="Review")
