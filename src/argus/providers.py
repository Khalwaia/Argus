"""Persistent user-level ProviderProfile configuration."""

import os
import tempfile
from pathlib import Path

import yaml
from pydantic import ValidationError

from argus.config import PROVIDER_SCHEMA_VERSION, ProviderConfig, ProviderProfile


class ProviderRegistryError(RuntimeError):
    """Raised when ProviderProfile configuration cannot be safely resolved."""


class ProviderNotFoundError(ProviderRegistryError):
    """Raised when a requested ProviderProfile is not configured."""


class ProviderRegistry:
    """Store reusable ProviderProfiles outside Project repositories."""

    def __init__(self, config_path: Path) -> None:
        self._config_path = config_path.expanduser().resolve()

    def add(self, profile: ProviderProfile) -> ProviderProfile:
        """Add a new ProviderProfile without storing its credential value."""
        config = self._load()
        if any(existing.id == profile.id for existing in config.profiles):
            raise ProviderRegistryError(f"ProviderProfile already exists: {profile.id}")
        updated = config.model_copy(update={"profiles": [*config.profiles, profile]})
        self._save(ProviderConfig.model_validate(updated))
        return profile

    def list(self) -> list[ProviderProfile]:
        """List configured ProviderProfiles in creation order."""
        return list(self._load().profiles)

    def resolve(self, profile_id: str) -> ProviderProfile:
        """Resolve one ProviderProfile by stable identifier."""
        for profile in self._load().profiles:
            if profile.id == profile_id:
                return profile
        raise ProviderNotFoundError(f"ProviderProfile is not configured: {profile_id}")

    def _load(self) -> ProviderConfig:
        if not self._config_path.exists():
            return ProviderConfig(schema_version=PROVIDER_SCHEMA_VERSION)
        try:
            data = yaml.safe_load(self._config_path.read_text(encoding="utf-8"))
            return ProviderConfig.model_validate(data)
        except (OSError, ValueError, ValidationError, yaml.YAMLError) as error:
            raise ProviderRegistryError(
                f"Invalid ProviderProfile configuration: {self._config_path}: {error}"
            ) from error

    def _save(self, config: ProviderConfig) -> None:
        self._config_path.parent.mkdir(parents=True, exist_ok=True)
        content = yaml.safe_dump(
            config.model_dump(mode="json"),
            allow_unicode=True,
            sort_keys=False,
        )
        descriptor, temporary_name = tempfile.mkstemp(
            dir=self._config_path.parent,
            prefix=f".{self._config_path.name}.",
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                stream.write(content)
            temporary_path.replace(self._config_path)
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise
