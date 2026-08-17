"""Behavior tests for user-level ProviderProfile configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from argus.config import ProviderConfig, ProviderProfile
from argus.providers import ProviderNotFoundError, ProviderRegistry, ProviderRegistryError


def _profile(profile_id: str = "shared") -> ProviderProfile:
    return ProviderProfile(
        id=profile_id,
        protocol="openai-responses",
        base_url="https://models.example.test/v1/",
        api_key_env="EXAMPLE_API_KEY",
        models=["model-a", "model-b"],
    )


def test_add_list_and_resolve_provider_profile_without_secret(tmp_path: Path) -> None:
    path = tmp_path / "config" / "providers.yaml"
    registry = ProviderRegistry(path)

    added = registry.add(_profile())

    assert registry.list() == [added]
    assert ProviderRegistry(path).resolve("shared") == added
    content = path.read_text(encoding="utf-8")
    assert "EXAMPLE_API_KEY" in content
    assert "actual-secret" not in content
    assert "https://models.example.test/v1" in content


def test_registry_rejects_duplicates_missing_profiles_and_invalid_yaml(tmp_path: Path) -> None:
    path = tmp_path / "providers.yaml"
    registry = ProviderRegistry(path)
    registry.add(_profile())

    with pytest.raises(ProviderRegistryError, match="already exists"):
        registry.add(_profile())
    with pytest.raises(ProviderNotFoundError, match="not configured"):
        registry.resolve("missing")

    path.write_text("schema_version: invalid\n", encoding="utf-8")
    with pytest.raises(ProviderRegistryError, match="Invalid ProviderProfile"):
        registry.list()


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"base_url": "models.example.test"}, "absolute HTTP"),
        ({"base_url": "https://user:secret@example.test"}, "must not contain credentials"),
        ({"api_key_env": "not valid"}, "environment variable name"),
        ({"id": "invalid profile"}, "unsupported characters"),
    ],
)
def test_provider_profile_rejects_unsafe_configuration(
    changes: dict[str, str], message: str
) -> None:
    data = _profile().model_dump()
    data.update(changes)

    with pytest.raises(ValidationError, match=message):
        ProviderProfile.model_validate(data)


def test_provider_config_requires_unique_ids() -> None:
    with pytest.raises(ValidationError, match="ids must be unique"):
        ProviderConfig(schema_version=1, profiles=[_profile(), _profile()])


@pytest.mark.parametrize("models", [[""], ["same", "same"]])
def test_provider_profile_requires_non_empty_unique_models(models: list[str]) -> None:
    data = _profile().model_dump()
    data["models"] = models

    with pytest.raises(ValidationError, match="models must contain"):
        ProviderProfile.model_validate(data)
