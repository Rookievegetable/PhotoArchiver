"""Port for persisting user preferences independent of system configuration."""

from typing import Protocol

from photo_archiver.application.dtos.settings import UserPreferences


class UserSettingsStore(Protocol):
    """Load and save :class:`UserPreferences` without exposing storage technology."""

    def load(self) -> UserPreferences:
        """Return the persisted user preferences, using defaults for missing keys."""
        ...

    def save(self, preferences: UserPreferences) -> None:
        """Persist the given user preferences."""
        ...

    def is_explicitly_set(self, field_name: str) -> bool:
        """Return whether the user ever persisted an explicit value for ``field_name``.

        This is the fact source for distinguishing "user never set" (system-level
        fallback applies) from "user explicitly set to the dataclass default"
        (persisted value must be honored verbatim). Stores that track this fact
        natively (e.g. the QSettings adapter's ``__set`` sibling keys) override
        this method; the default implementation falls back to the legacy
        value-vs-default heuristic so existing test doubles, the InMemory store,
        and CLI contexts keep their previous semantics unchanged: a value equal
        to the dataclass default is treated as "not explicitly set".
        """
        persisted = self.load()
        return getattr(persisted, field_name) != getattr(UserPreferences(), field_name)
