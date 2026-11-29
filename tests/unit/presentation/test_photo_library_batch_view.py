"""照片库批次轴（追加轮 22）——按识别运行查看照片 + 删除入口启停.

与人员名单的批次筛选同构：下拉选具体运行 → 墙面只显示该运行输入快照内
的照片；「删除该批次…」仅在有选中运行时可用。真实 bootstrap + 真实
SQLite（冒烟同构），不弹模态。
"""

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from pathlib import Path

from photo_archiver.app import bootstrap_application
from photo_archiver.domain import (
    Photo,
    PhotoPath,
    PhotoPathBase,
    RecognitionRun,
    RunPhotoSnapshot,
)
from photo_archiver.infrastructure.config import AppSettings
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.views.main_window import MainWindow

_BASE_ISO = "2026-10-28T08:00:00"


def _seed(tmp_path: Path):
    """两张照片：photo_0 挂在 run 快照内，photo_1 不挂（用于验证过滤）。"""
    settings = AppSettings(database_url=f"sqlite:///{tmp_path / 'batch.db'}")
    settings.ensure_runtime_directories()
    context = bootstrap_application(settings)
    repos = context.repositories
    run = RecognitionRun(parameters={})
    repos.recognition_runs.add_run(run)
    photos = []
    for index in range(2):
        photo_file = tmp_path / f"photo_{index}.jpg"
        photo_file.write_bytes(b"x")
        photo = Photo(
            path=PhotoPath(photo_file, PhotoPathBase.ABSOLUTE),
            original_name=photo_file.name,
            captured_at=None,
        )
        repos.photos.add(photo)
        photos.append(photo)
    repos.recognition_runs.add_run_photos(run.id, [RunPhotoSnapshot(
        run_id=run.id, photo_id=photos[0].id,
        raw_path="photo_0.jpg", captured_at=None,
    )])
    return context, run, photos


def test_library_batch_combo_filters_photo_wall(qtbot, tmp_path: Path) -> None:
    """选中运行 → 墙面只剩该运行快照内的照片；全部照片 → 不过滤。"""
    context, run, photos = _seed(tmp_path)
    window = MainWindow(context)
    qtbot.addWidget(window)

    combo = window._library_run_combo
    assert combo.count() == 2  # 全部照片 + 1 个运行
    assert combo.itemData(0) is None
    assert combo.itemData(1) == run.id
    # 2.9.28：批次删除收纳进「批次操作」菜单——全部照片视图＝入口与菜单项
    # 均禁用；菜单项文案写明影响范围（照片及识别记录）。
    assert window._batch_ops_button.isEnabled() is False
    assert not window._library_delete_run_action.isEnabled()
    assert window._batch_menu.actions()[0] is window._library_delete_run_action
    assert window._library_delete_run_action.text() == text.LIBRARY_DELETE_RUN_MENU_ITEM
    assert window._batch_ops_button.text() == text.LIBRARY_BATCH_MENU

    window._refresh_photo_list()
    assert window._photo_list_model.rowCount() == 2

    combo.setCurrentIndex(1)  # 选中运行
    assert window._library_run_filter_id == run.id
    assert window._batch_ops_button.isEnabled() is True
    assert window._library_delete_run_action.isEnabled() is True
    assert window._photo_list_model.rowCount() == 1  # 只有快照内照片
    assert window._filter_bar._status_counts["unmatched"] == 1
    # 过滤后的身份映射只含快照内照片（详情/导出口径一致）
    assert set(window._photos_by_id) == {photos[0].id}

    combo.setCurrentIndex(0)  # 回到全部照片
    assert window._library_run_filter_id is None
    assert window._batch_ops_button.isEnabled() is False
    assert not window._library_delete_run_action.isEnabled()
    assert window._photo_list_model.rowCount() == 2


def test_library_batch_combo_survives_refresh(qtbot, tmp_path: Path) -> None:
    """刷新重填下拉时值扫描保持当前选择（新扫描不丢批次轴状态）。"""
    context, run, _photos = _seed(tmp_path)
    window = MainWindow(context)
    qtbot.addWidget(window)
    window._library_run_combo.setCurrentIndex(1)
    window._refresh_photo_list()  # 模拟任务完成后的刷新链
    assert window._library_run_combo.currentIndex() == 1
    assert window._library_run_filter_id == run.id
    assert window._library_run_combo.count() == 2


def test_deleted_run_resets_invisible_batch_filter(qtbot, tmp_path: Path) -> None:
    """当前批次记录被删除后，下拉回落「全部照片」且内部过滤同步清空。"""
    context, run, _photos = _seed(tmp_path)
    window = MainWindow(context)
    qtbot.addWidget(window)
    window._library_run_combo.setCurrentIndex(1)
    assert window._library_run_filter_id == run.id

    context.repositories.recognition_runs.remove_run(run.id)
    window._refresh_library_runs()

    assert window._library_run_combo.currentData() is None
    assert window._library_run_filter_id is None
    assert not window._batch_ops_button.isEnabled()
    assert not window._library_delete_run_action.isEnabled()
    window._refresh_photo_list()
    assert window._photo_list_model.rowCount() == 2


def test_batch_delete_action_uses_selected_batch_context(
    qtbot, tmp_path: Path, monkeypatch,
) -> None:
    """2.9.28：菜单项触发既有删除入口——命令携带选中批次 ID 与可读名称，
    保留 run 记录删除语义（delete_run_record=True）。"""
    context, run, _photos = _seed(tmp_path)
    window = MainWindow(context)
    qtbot.addWidget(window)
    window._library_run_combo.setCurrentIndex(1)
    assert window._library_run_filter_id == run.id

    import photo_archiver.presentation.views.main_window as main_window_module

    captured: dict = {}
    fake_dialog = type("D", (), {"exec": lambda self: 0})()

    def factory(*args, **kwargs):
        captured.update({"args": args, **kwargs})
        return fake_dialog

    monkeypatch.setattr(main_window_module, "RunPhotosDeletionDialog", factory)
    window._library_delete_run_action.trigger()

    assert captured["args"][1] == run.id  # 删除对象＝选中批次
    label = captured["args"][2] if len(captured["args"]) > 2 else captured.get("run_label")
    assert label and label != text.LIBRARY_RUN_FILTER_ALL  # 可读批次名称（非"全部照片"）
    assert captured.get("delete_run_record") is True  # 识别记录一并删除语义


def test_busy_disables_batch_menu_and_selection_ops(qtbot, tmp_path: Path) -> None:
    """2.9.28 任务门控：忙碌 → 批次操作菜单入口/删除菜单项/选区批量操作/
    全选全部禁用（禁用控件不能触发操作）；任务结束后按当前批次与选区恢复。"""
    context, run, _photos = _seed(tmp_path)
    window = MainWindow(context)
    qtbot.addWidget(window)
    window._library_run_combo.setCurrentIndex(1)  # 选中批次
    window._refresh_photo_list()
    window._photo_list.selectAll()  # 建立选区（当前墙面 1 张）
    assert window._batch_ops_button.isEnabled()

    reservation = window._task_coordinator.reserve("扫描")
    window._on_task_state_changed()
    assert not window._batch_ops_button.isEnabled()
    assert not window._library_delete_run_action.isEnabled()
    assert not window._select_all_button.isEnabled()
    assert not window._bulk_archive_button.isEnabled()
    assert not window._bulk_delete_button.isEnabled()

    window._task_coordinator.release(reservation)
    window._on_task_state_changed()
    assert window._batch_ops_button.isEnabled()  # 仍选中批次 → 恢复
    assert window._library_delete_run_action.isEnabled()
    assert window._select_all_button.isEnabled()
    assert window._bulk_archive_button.isEnabled()  # 选区未被任务清除
    assert window._bulk_delete_button.isEnabled()
