"""Smoke tests for SettingsDialog construction + cancel/save flow (Step 13)."""

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from pathlib import Path
from unittest.mock import Mock

from PySide6.QtWidgets import QDialog

from photo_archiver.application.dtos.settings import UserPreferences
from photo_archiver.application.services import SettingsService
from photo_archiver.infrastructure.persistence import InMemoryUserSettingsStore
from photo_archiver.presentation.controllers import SettingsController
from photo_archiver.presentation.views.settings_dialog import SettingsDialog


def test_settings_dialog_constructs_and_loads_fields(qtbot) -> None:
    """SettingsDialog should populate every field after showEvent fires.

    review M-5 fix: load is deferred from construction to first showEvent so
    construction is cheap and QSettings I/O does not block the constructor.
    Tests must therefore call showEvent (via qtbot.waitExposed or manual show)
    before asserting field values.
    """
    persisted = UserPreferences(
        theme="dark",
        language="zh",
        default_import_path=Path("/imports"),
        default_export_path=Path("/exports"),
        match_threshold=0.55,
        max_workers=8,
    )
    store = InMemoryUserSettingsStore(persisted)
    service = SettingsService(store, None)
    controller = SettingsController(service)
    dialog = SettingsDialog(controller)
    qtbot.addWidget(dialog)
    # Show the dialog so showEvent fires and the persisted values load.
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog.windowTitle() == "设置"
    assert dialog._theme_combo.currentData() == "dark"
    assert dialog._language_combo.currentData() == "zh"
    assert dialog._import_path_edit.text() == str(Path("/imports"))
    assert dialog._export_path_edit.text() == str(Path("/exports"))
    assert dialog._match_level_combo.currentData() == "strict"  # 0.55 → 严格档
    assert dialog._workers_spin.value() == 8
    dialog.close()


def test_settings_dialog_groups_fields_by_purpose(qtbot) -> None:
    from photo_archiver.presentation import ui_text as text

    dialog = SettingsDialog(SettingsController(SettingsService(InMemoryUserSettingsStore(), None)))
    qtbot.addWidget(dialog)

    assert dialog._appearance_group.title() == text.SETTINGS_APPEARANCE_GROUP
    assert dialog._paths_group.title() == text.SETTINGS_PATHS_GROUP
    assert dialog._recognition_group.title() == text.SETTINGS_RECOGNITION_GROUP
    assert dialog._theme_combo.parentWidget() is dialog._appearance_group
    assert dialog._language_combo.parentWidget() is dialog._appearance_group
    assert dialog._import_path_edit.parentWidget().parentWidget() is dialog._paths_group
    assert dialog._archive_root_edit.parentWidget().parentWidget() is dialog._paths_group
    assert dialog._match_level_combo.parentWidget() is dialog._recognition_group
    assert dialog._workers_spin.parentWidget() is dialog._recognition_group


def test_settings_dialog_cancel_returns_rejected_without_save(qtbot) -> None:
    """Cancel button must reject the dialog without calling the service save."""
    persisted = UserPreferences()
    store = InMemoryUserSettingsStore(persisted)
    service = SettingsService(store, None)
    controller = SettingsController(service)
    dialog = SettingsDialog(controller)
    qtbot.addWidget(dialog)
    # Reject without interacting — the reject slot is wired to the Cancel button.
    dialog.reject()
    assert dialog.result() == QDialog.Rejected
    # Store snapshot should be unchanged.
    assert store.load() == persisted


def test_settings_dialog_collect_preferences_round_trips_fields(qtbot) -> None:
    """_collect_preferences must read every widget value into a fresh UserPreferences.

    Field values are populated via showEvent (review M-5 deferral); this test
    shows the dialog first so load fires, then collects and asserts round-trip.
    """
    persisted = UserPreferences(
        theme="light",
        language="en",
        default_import_path=None,
        default_export_path=None,
        match_threshold=0.4,
        max_workers=4,
    )
    store = InMemoryUserSettingsStore(persisted)
    service = SettingsService(store, None)
    controller = SettingsController(service)
    dialog = SettingsDialog(controller)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    collected = dialog._collect_preferences()
    assert collected == persisted
    dialog.close()



def test_settings_dialog_shows_language_out_of_scope_hint(qtbot) -> None:
    """ADR-036 D8': the language dropdown stays but is annotated Out-of-Scope."""
    from photo_archiver.presentation.ui_text import SETTINGS_LANGUAGE_HINT

    persisted = UserPreferences()
    service = SettingsService(InMemoryUserSettingsStore(persisted), None)
    dialog = SettingsDialog(SettingsController(service))
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog._language_hint.text() == SETTINGS_LANGUAGE_HINT
    assert not dialog._language_combo.isEnabled()
    dialog.close()


def test_settings_dialog_archive_root_round_trips(qtbot, tmp_path, monkeypatch) -> None:
    """G-2: the archive root field loads, collects, and browses like the path fields."""
    from PySide6.QtWidgets import QFileDialog

    persisted = UserPreferences(archive_root=tmp_path)
    service = SettingsService(InMemoryUserSettingsStore(persisted), None)
    dialog = SettingsDialog(SettingsController(service))
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog._archive_root_edit.text() == str(tmp_path)

    monkeypatch.setattr(
        QFileDialog,
        "getExistingDirectory",
        staticmethod(lambda *args, **kwargs: str(tmp_path / "elsewhere")),
    )
    dialog._on_archive_browse()
    assert dialog._archive_root_edit.text() == str(tmp_path / "elsewhere")

    collected = dialog._collect_preferences()
    assert collected.archive_root == tmp_path / "elsewhere"
    dialog.close()


def test_settings_dialog_archive_root_collects_empty_as_none(qtbot) -> None:
    persisted = UserPreferences()
    service = SettingsService(InMemoryUserSettingsStore(persisted), None)
    dialog = SettingsDialog(SettingsController(service))
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog._archive_root_edit.text() == ""
    assert dialog._collect_preferences().archive_root is None
    dialog.close()


def test_theme_change_save_announces_restart_without_applying_theme(qtbot, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox
    from photo_archiver.presentation import ui_text as text

    store = InMemoryUserSettingsStore(UserPreferences(theme="light"))
    dialog = SettingsDialog(SettingsController(SettingsService(store, None)))
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    dark_index = dialog._theme_combo.findData("dark")
    dialog._theme_combo.setCurrentIndex(dark_index)
    notice = Mock()
    monkeypatch.setattr(QMessageBox, "information", notice)

    dialog._on_save()

    assert store.load().theme == "dark"
    notice.assert_called_once_with(
        dialog,
        text.SETTINGS_THEME_RESTART_TITLE,
        text.SETTINGS_THEME_RESTART_MESSAGE,
    )


def test_match_level_combo_roundtrip(qtbot) -> None:
    """Owner 2026-11-24：匹配强度档位下拉往返——选严格档保存为 match_level='strict'。"""
    from photo_archiver.application.services import SettingsService
    from photo_archiver.infrastructure import InMemoryUserSettingsStore

    dialog = SettingsDialog(SettingsController(SettingsService(InMemoryUserSettingsStore(), None)))
    qtbot.addWidget(dialog)

    dialog._match_level_combo.setCurrentIndex(0)  # 严格
    preferences = dialog._collect_preferences()
    assert preferences.match_level == "strict"
    assert preferences.match_threshold == 0.40  # 数值字段退役为默认遗留值（有效值由档位映射）


def test_no_numeric_threshold_control(qtbot) -> None:
    """数值阈值控件已移除——不再出现 QDoubleSpinBox，提示文案含「匹配强度」。"""
    from PySide6.QtWidgets import QDoubleSpinBox, QLabel
    from photo_archiver.presentation import ui_text as text

    dialog = SettingsDialog(SettingsController(SettingsService(InMemoryUserSettingsStore(), None)))
    qtbot.addWidget(dialog)

    assert dialog.findChildren(QDoubleSpinBox) == []
    hint_labels = [label.text() for label in dialog.findChildren(QLabel)]
    assert any(text.SETTINGS_MATCH_LEVEL_LABEL in label for label in hint_labels)
