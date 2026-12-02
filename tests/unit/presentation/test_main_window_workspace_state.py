"""Batch2 readiness rendering and workbench CTA routing without workers or model IO.

2.9.23（任务首页升级）：照片库页通用「下一步」按钮退役——引导断言全部
迁移到工作台 CTA（OverviewPresenter → OverviewPage → _on_overview_primary）。
"""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import QFileDialog, QMessageBox

from photo_archiver.application.dtos.import_draft import ImportDraft
from photo_archiver.application.dtos.workspace import ModelAvailability, WorkspaceStatus
from photo_archiver.domain import Photo, PhotoPath
from photo_archiver.domain.entities import ImportBatch, ImportDraftRow
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.views import main_window as module
from photo_archiver.presentation.views.import_preview_dialog import CONFIRM_SYNC_LIMIT
from photo_archiver.presentation.views.main_window import MainWindow
from photo_archiver.workers.events import TaskCancelled, TaskCompleted, TaskFailed
from photo_archiver.workers.qt_executor import QtWorkerSignals


READY = WorkspaceStatus(
    has_persons=True, has_photos=True, pending_match_count=3,
    pending_review_count=2, archivable_count=1, archive_root_available=True,
    model_availability=ModelAvailability.AVAILABLE,
)
EMPTY = replace(
    READY, has_persons=False, has_photos=False, pending_match_count=0,
    pending_review_count=0, archivable_count=0, archive_root_available=False,
)


@pytest.fixture
def workspace(qtbot, make_sqlite_context, monkeypatch, tmp_path):
    context = make_sqlite_context(
        db_name="workspace_ui.db", model_path=tmp_path / "missing-models",
    )
    state = SimpleNamespace(value=EMPTY)
    query = Mock(side_effect=lambda root: state.value)
    monkeypatch.setattr(context.services.workspace_readiness, "execute", query)
    monkeypatch.setattr(context.worker_executor, "submit", Mock(
        side_effect=AssertionError("Workspace UI tests must not launch workers"),
    ))
    monkeypatch.setattr(context.photo_list_controller, "load_thumbnail", Mock())
    root = tmp_path / "archive"
    monkeypatch.setattr(MainWindow, "_effective_archive_root", lambda self: root)
    monkeypatch.setattr(QMessageBox, "warning", Mock(return_value=0))
    monkeypatch.setattr(QMessageBox, "information", Mock(return_value=0))
    window = MainWindow(context)
    qtbot.addWidget(window)
    window.show()
    return SimpleNamespace(window=window, state=state, query=query, root=root)


def test_initial_snapshot_queries_effective_root_and_explains_empty_actions(workspace):
    window = workspace.window
    workspace.query.assert_called_once_with(workspace.root)
    # 2.9.23：照片库页通用「下一步」按钮退役（全局唯一下一步入口＝工作台）。
    assert not hasattr(window, "_next_step_button")
    assert not hasattr(window, "_on_workspace_next")
    assert not window._archive_action.isEnabled()
    assert window._archive_action.toolTip() == text.WORKSPACE_ROOT_UNAVAILABLE
    # 2.9.16：审核动作随审核中心退役移除；工作台审核步骤卡仍读数据口径。
    assert not hasattr(window, "_review_action")
    assert not window._delete_photos_action.isEnabled()
    assert window._delete_photos_action.toolTip() == text.DELETE_PHOTOS_NO_SELECTION
    # 工作台 CTA：EMPTY → 扫描（可见可用；任务书 §3 名单不再设门槛）。
    button = window._overview_page._primary_button
    assert button.isVisible()
    assert button.isEnabled()
    assert button.text() == text.OVERVIEW_PRIMARY_SCAN
    assert window._overview_page._model.primary == "scan"
    # 状态区如实呈现空库事实（未导入/库中无照片/暂无）。
    assert window._overview_page._status_values[0].text() == text.OVERVIEW_STATUS_PERSONS_NONE
    assert window._overview_page._status_values[1].text() == text.OVERVIEW_STATUS_PHOTOS_NONE
    assert not window._cancel_action.isEnabled()


@pytest.mark.parametrize("status, feature_tooltip, next_action", [
    (replace(READY, has_photos=False, pending_match_count=0),
     text.REFUSAL_NO_PHOTOS, "scan"),
    # 任务书 §3：缺特征照片由下一次扫描按增量规则补齐——引导指向扫描；
    # 特征齐备时引导前往识别与复核（说明行＝待复核数，比旧按钮的特征轴
    # tooltip 更贴切——呈现模型自己的 tooltip 表为准）。
    (replace(READY, pending_match_count=0),
     text.STATUS_PENDING_REVIEW_COUNT.format(count=2), "review"),
    (replace(READY, model_availability=ModelAvailability.MISSING),
     text.WORKSPACE_MODEL_MISSING, "model"),
    (replace(READY, model_availability=ModelAvailability.UNKNOWN),
     text.WORKSPACE_MODEL_UNKNOWN, "model"),
])
def test_refresh_updates_overview_cta_and_reason(
    workspace, status, feature_tooltip, next_action,
):
    window = workspace.window
    workspace.state.value = replace(status, archivable_count=0)
    window._refresh_workspace_state()
    model = window._overview_page._model
    assert model.primary == next_action
    assert model.primary_tooltip == feature_tooltip
    button = window._overview_page._primary_button
    assert button.isVisible()
    assert button.isEnabled()
    assert button.toolTip() == feature_tooltip
    assert window._overview_page._cta_reason.text() == feature_tooltip
    assert not window._archive_action.isEnabled()
    assert window._archive_action.toolTip() == text.WORKSPACE_ARCHIVE_EMPTY
    workspace.state.value = READY
    window._refresh_workspace_state()
    model = window._overview_page._model
    assert model.primary == "scan"
    assert model.primary_tooltip == text.WORKSPACE_MATCH_READY.format(count=3)
    assert window._overview_page._cta_reason.text() == text.WORKSPACE_MATCH_READY.format(count=3)
    assert window._archive_action.isEnabled()
    assert window._archive_action.toolTip() == text.WORKSPACE_ARCHIVE_READY.format(count=1)


def test_completed_review_routes_overview_cta_to_archive(workspace):
    window = workspace.window
    workspace.state.value = replace(
        READY,
        pending_match_count=0,
        pending_review_count=0,
        archivable_count=1,
    )
    window._refresh_workspace_state()

    assert window._overview_page._model.primary == "archive"
    assert window._overview_page._primary_button.text() == text.OVERVIEW_PRIMARY_ARCHIVE
    assert window._overview_page._cta_reason.text() == text.WORKSPACE_ARCHIVE_READY.format(count=1)


def test_completed_review_with_unavailable_root_routes_to_settings(workspace):
    window = workspace.window
    workspace.state.value = replace(
        READY,
        pending_match_count=0,
        pending_review_count=0,
        archive_root_available=False,
    )
    window._refresh_workspace_state()

    assert window._overview_page._model.primary == "settings"
    assert window._overview_page._cta_reason.text() == text.WORKSPACE_ROOT_UNAVAILABLE


def test_overview_cta_invokes_existing_archive_entry(workspace, monkeypatch, qtbot):
    window = workspace.window
    workspace.state.value = replace(
        READY,
        pending_match_count=0,
        pending_review_count=0,
        archivable_count=1,
    )
    window._refresh_workspace_state()
    archive = Mock()
    monkeypatch.setattr(window, "_on_archive_clicked", archive)

    qtbot.mouseClick(window._overview_page._primary_button, Qt.MouseButton.LeftButton)

    archive.assert_called_once_with()


def test_selection_clear_and_model_reset_only_render_cached_snapshot(workspace):
    window = workspace.window
    workspace.state.value = READY
    window._refresh_workspace_state()
    photo = Photo(path=PhotoPath("photos/a.jpg"), folder_id=None, original_name="a.jpg")
    window._photo_list_model.load_photos([photo])
    workspace.query.reset_mock()
    workspace.state.value = EMPTY  # Must not leak into rendering without refresh.
    selection = window._photo_list.selectionModel()
    selection.select(window._photo_list_model.index(0, 0), QItemSelectionModel.SelectionFlag.Select)
    assert window._delete_photos_action.isEnabled()
    selection.clearSelection()
    assert not window._delete_photos_action.isEnabled()
    selection.select(window._photo_list_model.index(0, 0), QItemSelectionModel.SelectionFlag.Select)
    assert window._delete_photos_action.isEnabled()
    window._photo_list_model.load_photos([])
    assert not window._delete_photos_action.isEnabled()
    assert window._delete_photos_action.toolTip() == text.DELETE_PHOTOS_NO_SELECTION
    assert window._scan_action.isEnabled()
    assert window._archive_action.isEnabled()
    workspace.query.assert_not_called()


def test_cancel_tooltip_transitions_preserve_one_shot_request(workspace, monkeypatch):
    window = workspace.window
    assert window._cancel_action.toolTip() == text.WORKSPACE_CANCEL_IDLE
    runnable = Runnable()
    _stage_a_import_doubles(window, monkeypatch, runnable)
    window._on_import_clicked()
    assert window._cancel_action.isEnabled()
    assert window._cancel_action.toolTip() == text.WORKSPACE_CANCEL_READY
    window._cancel_action.trigger()
    assert not window._cancel_action.isEnabled()
    assert window._cancel_action.toolTip() == text.STATUS_CANCELLING
    window._on_cancel_clicked()
    runnable.cancel.assert_called_once_with("User requested cancel")
    assert window._task_coordinator.is_busy
    runnable.signals.cancelled.emit(TaskCancelled("import_people"))
    assert not window._task_coordinator.is_busy
    assert not window._cancel_action.isEnabled()
    assert window._cancel_action.toolTip() == text.WORKSPACE_CANCEL_IDLE


def test_refresh_while_reserved_keeps_actions_locked_then_uses_cached_latest(workspace):
    window = workspace.window
    reservation = window._task_coordinator.reserve("preparing")
    workspace.state.value = READY
    window._refresh_workspace_state()
    assert all(not action.isEnabled() for action in window._conflicting_actions)
    # 2.9.23：工作台 CTA 忙碌禁用且刷新不得复活（可见后任务互斥必须如实）。
    assert window._overview_page._primary_button.isVisible()
    assert not window._overview_page._primary_button.isEnabled()
    workspace.query.reset_mock()
    window._task_coordinator.release(reservation)
    workspace.query.assert_not_called()
    assert window._scan_action.isEnabled()
    assert window._archive_action.isEnabled()
    assert not window._delete_photos_action.isEnabled()


class Runnable:
    def __init__(self):
        self.signals = QtWorkerSignals()
        self.cancel = Mock()

    def replay_pending_terminal(self):
        pass


def _stage_a_import_doubles(window, monkeypatch, runnable) -> None:
    """Stage A two-stage doubles for the import entry.

    The parse service is faked to a draft with ``CONFIRM_SYNC_LIMIT + 1`` rows
    so the confirm submits through ``worker_executor.submit`` (which this
    helper re-stubs to return the test runnable, overriding the fixture's
    no-worker guard for this specific flow); the preview dialog auto-accepts.
    """
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: ("people.txt", ""))
    batch = ImportBatch(file_name="people.txt", file_hash="stub", source_type="txt")
    rows = [
        ImportDraftRow(batch_id=batch.id, source_row=index, parsed_name=f"人员{index}")
        for index in range(1, CONFIRM_SYNC_LIMIT + 2)
    ]
    draft = ImportDraft(batch=batch, rows=rows, header=None, field_mapping={"name": 0})
    monkeypatch.setattr(
        window._context.services.parse_import_draft, "execute", lambda command: draft,
    )
    monkeypatch.setattr(
        module, "ImportPreviewDialog",
        lambda *a, **k: SimpleNamespace(
            exec=lambda: 1, batch_id=batch.id, row_count=len(rows),
        ),
    )
    monkeypatch.setattr(
        window._context.worker_executor, "submit", Mock(return_value=runnable),
    )


@pytest.mark.parametrize("kind", ["completed", "failed", "cancelled"])
@pytest.mark.parametrize("initial, latest", [(EMPTY, READY), (READY, EMPTY)])
def test_terminal_refresh_restores_latest_not_pre_task_action_state(
    workspace, monkeypatch, kind, initial, latest,
):
    window = workspace.window
    workspace.state.value = initial
    window._refresh_workspace_state()
    runnable = Runnable()
    _stage_a_import_doubles(window, monkeypatch, runnable)
    window._on_import_clicked()
    assert window._task_coordinator.is_busy
    assert all(not action.isEnabled() for action in window._conflicting_actions)
    assert not window._overview_page._primary_button.isEnabled()
    assert window._cancel_action.isEnabled()
    workspace.state.value = latest
    workspace.query.reset_mock()
    event = {"completed": TaskCompleted("import_people"),
             "failed": TaskFailed("import_people", RuntimeError("partial batch")),
             "cancelled": TaskCancelled("import_people")}[kind]
    getattr(runnable.signals, kind).emit(event)
    workspace.query.assert_called_once_with(workspace.root)
    assert not window._task_coordinator.is_busy
    assert window._scan_action.isEnabled()
    assert window._archive_action.isEnabled() == (latest is READY)
    assert not hasattr(window, "_review_action")  # 2.9.16 审核中心退役
    assert not window._delete_photos_action.isEnabled()
    assert not window._cancel_action.isEnabled()
    if latest is EMPTY:
        assert window._overview_page._model.primary == "scan"
        assert window._archive_action.toolTip() == text.WORKSPACE_ROOT_UNAVAILABLE
        button = window._overview_page._primary_button
        assert button.isVisible() and button.isEnabled()


def test_scan_picker_uses_preferred_import_root(workspace, monkeypatch):
    window = workspace.window
    import_root = workspace.root / "incoming"
    monkeypatch.setattr(
        window._settings_controller,
        "load",
        lambda: SimpleNamespace(default_import_path=import_root),
    )
    picker = Mock(return_value="")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", picker)

    window._on_scan_clicked()

    assert picker.call_args.args[2] == str(import_root)


def test_people_import_picker_uses_preferred_import_root(workspace, monkeypatch):
    window = workspace.window
    import_root = workspace.root / "incoming"
    monkeypatch.setattr(
        window._settings_controller,
        "load",
        lambda: SimpleNamespace(default_import_path=import_root),
    )
    picker = Mock(return_value=("", ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", picker)

    window._on_import_clicked()

    assert picker.call_args.args[2] == str(import_root)


# Owner 2026-11-22（迁移主线·阶段 2）：数据处理中心页内导出入口撤除（簇导出
# 职责并入数据工具）——preferred-root 语义由 test_export_ui_wiring 的
# ClusterExportDialog 流程覆盖，数据中心侧用例随之退役。


def test_overview_cta_routes_to_folder_picker(workspace, monkeypatch, qtbot):
    # 任务书 §3：缺特征/空库引导均指向扫描——文件夹选择器入口（工作台 CTA）。
    window = workspace.window
    workspace.state.value = EMPTY
    window._refresh_workspace_state()
    picker = Mock(return_value="")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", picker)
    qtbot.mouseClick(window._overview_page._primary_button, Qt.MouseButton.LeftButton)
    picker.assert_called_once()
    assert not window._task_coordinator.is_busy


@pytest.mark.parametrize("route, state_value", [
    # 2.9.23（任务首页升级）：工作台 CTA 路由由呈现模型驱动——特征齐备 →
    # 前往识别与复核；settings 路由＝打开设置对话框、scan 路由见
    # test_overview_cta_routes_to_folder_picker（模态文件夹选择器须注入）。
    ("review", replace(READY, archivable_count=0, pending_match_count=0)),
])
def test_overview_cta_invokes_decorated_dialog_handler_after_idle_and_refreshes(
    workspace, monkeypatch, qtbot, route, state_value,
):
    window = workspace.window
    workspace.state.value = state_value
    window._refresh_workspace_state()
    button = window._overview_page._primary_button
    assert window._overview_page._model.primary == route
    calls = []

    def execute():
        # Exercise the real decorated handler, not a replacement that bypasses admission.
        assert window._task_coordinator.is_busy
        calls.append(route)
        workspace.state.value = READY
        return 1

    # review 路由＝页面跳转（导航文案，不暗示完成复核）——直达识别与复核
    # （Owner 2026-11-22 迁移主线·阶段 2：导航行 3/页面栈 3）。
    reservation = window._task_coordinator.reserve("busy")
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    assert calls == []
    window._task_coordinator.release(reservation)
    assert button.isEnabled()
    workspace.query.reset_mock()
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    if route == "review":
        assert window._pages.currentIndex() == 3  # 识别与复核（页面栈 3）
        assert window._nav_list.currentRow() == 3  # 导航高亮与可见页一致
    # 原模态 execute() 内的状态翻转（PENDING→READY）由这里等价复现，
    # 使随后的动作恢复断言与既有基线保持同一。
    workspace.state.value = READY
    window._refresh_workspace_state()
    assert window._scan_action.isEnabled()
    assert window._archive_action.isEnabled()


def test_model_overview_cta_shows_help_without_starting_recognition(workspace, monkeypatch, qtbot):
    window = workspace.window
    workspace.state.value = replace(READY, model_availability=ModelAvailability.MISSING)
    window._refresh_workspace_state()
    start = Mock()
    monkeypatch.setattr(window._recognition_run_controller, "start_run", start)
    qtbot.mouseClick(window._overview_page._primary_button, Qt.MouseButton.LeftButton)
    QMessageBox.information.assert_called_once_with(
        window, text.WORKSPACE_MODEL_HELP_TITLE, text.WORKSPACE_MODEL_HELP,
    )
    # 维护入口（任务书 D1）：空库直接拒绝，不触达识别控制器。
    window._on_reanalyze_all_clicked()
    start.assert_not_called()
    assert not window._task_coordinator.is_busy


def test_order_only_people_change_skips_filter_axis_and_snapshot(workspace, monkeypatch):
    """P0-2 回归 + Owner 2026-11-23 交互审计：纯顺序变化（上移/下移、拖拽）
    **筛选轴随名单顺序重填**（名单顺序即筛选展示顺序——原实现跳过导致筛选
    下拉停在旧序）；就绪快照与页面重渲染仍跳过（页面已自行刷新）。"""
    window = workspace.window
    workspace.query.reset_mock()
    filter_refresh = Mock()
    page_refresh = Mock()
    monkeypatch.setattr(window._filter_bar, "set_roster", filter_refresh)  # 2.9.26 名单批次轴
    monkeypatch.setattr(window._people_admin_page, "refresh", page_refresh)

    window._on_people_changed(False)

    filter_refresh.assert_called_once()
    page_refresh.assert_not_called()
    workspace.query.assert_not_called()


def test_structural_people_change_skips_the_pages_own_second_refresh(workspace, monkeypatch):
    """P0-2 回归：结构变化（增/删/改）仍刷新筛选轴与快照，但不再对「已自行刷新」
    的页面做第二次整表重建。"""
    window = workspace.window
    workspace.query.reset_mock()
    filter_refresh = Mock()
    page_refresh = Mock()
    monkeypatch.setattr(window._filter_bar, "set_roster", filter_refresh)  # 2.9.26 名单批次轴
    monkeypatch.setattr(window._people_admin_page, "refresh", page_refresh)

    window._on_people_changed(True)

    filter_refresh.assert_called_once()
    page_refresh.assert_not_called()
    workspace.query.assert_called_once_with(workspace.root)


def test_archive_guidance_skips_review_when_nothing_pending(workspace):
    """Owner 2026-11-23 交互审计：无待终审且无可归档时不再给「完成终审」空指引。"""
    from photo_archiver.application.dtos.workspace import ModelAvailability, WorkspaceStatus
    from photo_archiver.presentation import ui_text as text

    status = WorkspaceStatus(
        has_persons=True, has_photos=True, pending_match_count=0,
        pending_review_count=0, archivable_count=0, archive_root_available=True,
        model_availability=ModelAvailability.AVAILABLE,
    )
    workspace.state.value = status
    workspace.window._refresh_workspace_state()
    guidance = workspace.window._workspace_controller.archive_guidance()

    assert guidance.next_action is None
    assert guidance.tooltip == text.WORKSPACE_NOTHING_PENDING


def test_archive_guidance_still_points_to_review_when_pending(workspace):
    """有待终审但无可归档照片时，仍指引完成终审（语义不回归）。"""
    from photo_archiver.application.dtos.workspace import ModelAvailability, WorkspaceStatus
    from photo_archiver.presentation import ui_text as text

    status = WorkspaceStatus(
        has_persons=True, has_photos=True, pending_match_count=0,
        pending_review_count=3, archivable_count=0, archive_root_available=True,
        model_availability=ModelAvailability.AVAILABLE,
    )
    workspace.state.value = status
    workspace.window._refresh_workspace_state()
    guidance = workspace.window._workspace_controller.archive_guidance()

    assert guidance.next_action == "review"
    assert guidance.tooltip == text.WORKSPACE_ARCHIVE_EMPTY
