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
    from photo_archiver.presentation import ui_text as text

    store = InMemoryUserSettingsStore(UserPreferences(theme="light"))
    dialog = SettingsDialog(SettingsController(SettingsService(store, None)))
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    dark_index = dialog._theme_combo.findData("dark")
    dialog._theme_combo.setCurrentIndex(dark_index)
    # Owner 2026-11-25：主题变更后的提示改为「立即/稍后重启」弹窗——桩化选择
    # 「稍后重启」（不重启进程），断言以「主题」标签触发一次。
    prompt = Mock(return_value=False)
    monkeypatch.setattr(dialog, "_prompt_restart", prompt)

    dialog._on_save()

    assert store.load().theme == "dark"
    prompt.assert_called_once()
    assert prompt.call_args[0][0] == [text.SETTINGS_THEME_LABEL]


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


# ---- Owner 2026-11-25：重启生效设置项的「立即/稍后重启」弹窗 ----

def test_restart_prompt_not_shown_when_no_restart_required_changes(qtbot, monkeypatch) -> None:
    """无重启生效变更时不弹窗（不打扰用户）。"""
    from PySide6.QtWidgets import QDialog
    from unittest.mock import Mock

    dialog = SettingsDialog(SettingsController(SettingsService(InMemoryUserSettingsStore(), None)))
    qtbot.addWidget(dialog)
    prompt = Mock(return_value=False)
    monkeypatch.setattr(dialog, "_prompt_restart", prompt)
    relaunch = Mock()
    monkeypatch.setattr(
        "photo_archiver.presentation.views.settings_dialog.QProcess.startDetached",
        relaunch,
    )

    dialog._on_save()

    prompt.assert_not_called()
    relaunch.assert_not_called()
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_restart_prompt_later_closes_without_relaunch(qtbot, monkeypatch) -> None:
    """主题变更 → 弹窗出现；选「稍后重启」只关闭弹窗，不重启进程。"""
    from PySide6.QtWidgets import QDialog
    from unittest.mock import Mock

    dialog = SettingsDialog(SettingsController(SettingsService(InMemoryUserSettingsStore(), None)))
    qtbot.addWidget(dialog)
    dialog.show()  # 触发懒加载快照（self._preferences 初始化）
    qtbot.waitExposed(dialog)
    dialog._theme_combo.setCurrentIndex(dialog._theme_combo.findData("dark"))
    prompt = Mock(return_value=False)  # 稍后重启
    monkeypatch.setattr(dialog, "_prompt_restart", prompt)
    relaunch = Mock()
    monkeypatch.setattr(
        "photo_archiver.presentation.views.settings_dialog.QProcess.startDetached",
        relaunch,
    )

    dialog._on_save()

    prompt.assert_called_once()
    relaunch.assert_not_called()
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_restart_now_relaunches_application(qtbot, monkeypatch) -> None:
    """选「立即重启」→ 以同一可执行文件与参数重启并退出当前进程。"""
    import sys
    from unittest.mock import Mock

    dialog = SettingsDialog(SettingsController(SettingsService(InMemoryUserSettingsStore(), None)))
    qtbot.addWidget(dialog)
    dialog.show()  # 触发懒加载快照（self._preferences 初始化）
    qtbot.waitExposed(dialog)
    dialog._theme_combo.setCurrentIndex(dialog._theme_combo.findData("dark"))
    prompt = Mock(return_value=True)  # 立即重启
    monkeypatch.setattr(dialog, "_prompt_restart", prompt)
    relaunch = Mock()
    monkeypatch.setattr(
        "photo_archiver.presentation.views.settings_dialog.QProcess.startDetached",
        relaunch,
    )
    exit_mock = Mock()
    monkeypatch.setattr(
        "photo_archiver.presentation.views.settings_dialog.QApplication.exit",
        exit_mock,
    )

    dialog._on_save()

    relaunch.assert_called_once_with(sys.executable, sys.argv)
    exit_mock.assert_called_once_with(0)


def test_match_level_change_triggers_restart_prompt(qtbot, monkeypatch) -> None:
    """匹配强度变更（新设置项）也触发重启弹窗。"""
    from unittest.mock import Mock
    from photo_archiver.presentation import ui_text as text

    dialog = SettingsDialog(SettingsController(SettingsService(InMemoryUserSettingsStore(), None)))
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    dialog._match_level_combo.setCurrentIndex(0)  # 严格（默认标准 → 变更）
    prompt = Mock(return_value=False)
    monkeypatch.setattr(dialog, "_prompt_restart", prompt)

    dialog._on_save()

    prompt.assert_called_once()
    assert text.SETTINGS_MATCH_LEVEL_LABEL in prompt.call_args[0][0]


def test_workers_change_triggers_restart_prompt(qtbot, monkeypatch) -> None:
    """最大工作线程数变更触发重启弹窗。"""
    from unittest.mock import Mock
    from photo_archiver.presentation import ui_text as text

    dialog = SettingsDialog(SettingsController(SettingsService(InMemoryUserSettingsStore(), None)))
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    dialog._workers_spin.setValue(dialog._workers_spin.value() + 1)
    prompt = Mock(return_value=False)
    monkeypatch.setattr(dialog, "_prompt_restart", prompt)

    dialog._on_save()

    prompt.assert_called_once()
    assert text.SETTINGS_MAX_WORKERS_LABEL in prompt.call_args[0][0]


def test_restart_prompt_dialog_buttons_and_default(qtbot) -> None:
    """弹窗含「立即重启/稍后重启」两按钮，默认焦点在非破坏性的「稍后重启」。"""
    from PySide6.QtWidgets import QDialog, QPushButton
    from photo_archiver.presentation import ui_text as text
    from photo_archiver.presentation.views.settings_dialog import _RestartPromptDialog

    dialog = _RestartPromptDialog([text.SETTINGS_THEME_LABEL])
    qtbot.addWidget(dialog)
    buttons = dialog.findChildren(QPushButton)
    texts = {button.text() for button in buttons}
    assert texts == {text.SETTINGS_RESTART_NOW, text.SETTINGS_RESTART_LATER}
    later = next(button for button in buttons if button.text() == text.SETTINGS_RESTART_LATER)
    assert later.isDefault()
    assert dialog.restart_now is False

    now = next(button for button in buttons if button.text() == text.SETTINGS_RESTART_NOW)
    now.click()
    assert dialog.restart_now is True
    assert dialog.result() == QDialog.DialogCode.Accepted
