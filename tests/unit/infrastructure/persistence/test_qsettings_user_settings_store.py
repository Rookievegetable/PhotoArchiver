"""QSettingsUserSettingsStore round-trip (G-2 archive_root included)."""

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from pathlib import Path

from PySide6.QtCore import QSettings

from photo_archiver.application.dtos.settings import UserPreferences
from photo_archiver.infrastructure.persistence.qsettings_user_settings_store import (
    QSettingsUserSettingsStore,
)


def _make_store(tmp_path: Path) -> tuple[QSettingsUserSettingsStore, Path]:
    ini_path = tmp_path / "prefs.ini"
    qsettings = QSettings(str(ini_path), QSettings.Format.IniFormat)
    return QSettingsUserSettingsStore(qsettings), ini_path


def test_archive_root_round_trips(tmp_path: Path) -> None:
    store, _ = _make_store(tmp_path)
    original = UserPreferences(archive_root=Path("D:/archive"))
    store.save(original)

    loaded = store.load()
    assert loaded.archive_root == Path("D:/archive")


def test_archive_root_unset_by_default(tmp_path: Path) -> None:
    store, _ = _make_store(tmp_path)
    assert store.load().archive_root is None


def test_archive_root_blank_value_reads_as_none(tmp_path: Path) -> None:
    store, _ = _make_store(tmp_path)
    store.save(UserPreferences(archive_root=Path("X:/goes")))
    # Simulate a user clearing the field: empty string persisted.
    store._settings.setValue("user_preferences/pref_archive_root", "")
    assert store.load().archive_root is None

def test_explicit_default_threshold_and_workers_survive_round_trip(tmp_path: Path) -> None:
    """Saving values equal to the dataclass defaults must still read back verbatim.

    The ``__set`` sibling keys record that the user explicitly persisted these
    scalars, so a later load must not collapse 0.40 / 4 back to "unset".
    """
    store, _ = _make_store(tmp_path)
    explicit_defaults = UserPreferences(match_threshold=0.40, max_workers=4)
    store.save(explicit_defaults)

    loaded = store.load()
    assert loaded.match_threshold == 0.40
    assert loaded.max_workers == 4
    assert store.is_explicitly_set("match_threshold") is True
    assert store.is_explicitly_set("max_workers") is True


def test_is_explicitly_set_false_for_fresh_store(tmp_path: Path) -> None:
    """A store with nothing persisted must report both scalars as not explicitly set."""
    store, _ = _make_store(tmp_path)
    loaded = store.load()
    assert loaded.match_threshold == 0.40
    assert loaded.max_workers == 4
    assert store.is_explicitly_set("match_threshold") is False
    assert store.is_explicitly_set("max_workers") is False


def test_is_explicitly_set_non_scalar_fields_use_default_heuristic(tmp_path: Path) -> None:
    """Fields without a ``__set`` sibling fall back to the port's value heuristic."""
    store, _ = _make_store(tmp_path)
    assert store.is_explicitly_set("theme") is False  # dataclass default
    store.save(UserPreferences(theme="dark"))
    assert store.is_explicitly_set("theme") is True
