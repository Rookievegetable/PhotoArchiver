"""Batch 4 photo-library page: three empty states, context bulk bar, detail.

Empty-state discrimination (library-empty vs filtered-empty vs busy), the
selection-count bulk bar that only appears with a selection, and the
read-only detail dialog over already-loaded data. The readiness snapshot is
doubled like in the workspace-state tests; no workers, no repository from
widgets.
"""

import subprocess
import sys
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from photo_archiver.application.dtos.workspace import (
    ModelAvailability, WorkspaceStatus,
)
from photo_archiver.domain import Photo, PhotoPath
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.views import main_window as module
from photo_archiver.presentation.views.main_window import MainWindow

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
def library(qtbot, make_sqlite_context, monkeypatch, tmp_path):
    """A shown MainWindow over a mockable readiness snapshot; no workers."""
    context = make_sqlite_context(
        db_name="library_ui.db", model_path=tmp_path / "missing-models",
    )
    state = SimpleNamespace(value=EMPTY)
    query = Mock(side_effect=lambda root: state.value)
    monkeypatch.setattr(context.services.workspace_readiness, "execute", query)
    monkeypatch.setattr(context.worker_executor, "submit", Mock(
        side_effect=AssertionError("Library tests must not launch workers"),
    ))
    monkeypatch.setattr(context.photo_list_controller, "load_thumbnail", Mock())
    root = tmp_path / "archive"
    monkeypatch.setattr(MainWindow, "_effective_archive_root", lambda self: root)
    monkeypatch.setattr(QMessageBox, "warning", Mock(return_value=0))
    monkeypatch.setattr(QMessageBox, "information", Mock(return_value=0))
    window = MainWindow(context)
    qtbot.addWidget(window)
    window.show()
    window._nav_list.setCurrentRow(1)  # 照片库页（页面栈 1＝导航行 1）
    return SimpleNamespace(window=window, state=state, query=query, root=root)


def test_empty_library_shows_scan_cta(library) -> None:
    window = library.window
    library.state.value = EMPTY
    window._refresh_workspace_state()
    assert window._photo_list_stack.currentIndex() == 1
    assert window._empty_scan_button.text() == text.PHOTO_EMPTY_LIBRARY_ACTION
    assert not window._bulk_archive_button.isVisible()
    assert not window._bulk_delete_button.isVisible()


def test_filtered_empty_shows_clear_cta_not_library_cta(library) -> None:
    """A photo-bearing library with zero results must NOT say "scan"."""
    window = library.window
    library.state.value = READY  # 库中有照片……
    window._refresh_photo_list()  # ……但真实库查询为 0（构造库为空）
    window._refresh_workspace_state()
    # has_photos=True（快照）而结果 0 → 筛选无结果态
    assert window._photo_list_stack.currentIndex() == 2
    assert window._empty_clear_button.text() == text.PHOTO_EMPTY_FILTERED_ACTION


def test_clear_filters_cta_resets_summary(library) -> None:
    window = library.window
    # M8 面板化（DEC-06 按图推翻）：状态轴改为复选框；单选待审核。
    for key, check in window._filter_bar._status_checks.items():
        check.setChecked(key == "pending")
    window._empty_clear_button.click()
    assert window._filter_bar._summary_label.text() == text.FILTER_SUMMARY_NONE


def test_busy_shows_progress_explanation_state(library) -> None:
    window = library.window
    reservation = window._task_coordinator.reserve("扫描")
    window._on_task_state_changed()
    assert window._photo_list_stack.currentIndex() == 3
    window._task_coordinator.release(reservation)
    window._on_task_state_changed()
    assert window._photo_list_stack.currentIndex() == 1  # 回到空库态


def test_bulk_bar_appears_only_with_selection_and_counts(library) -> None:
    window = library.window
    photo = Photo(path=PhotoPath("photos/a.jpg"), folder_id=None, original_name="a.jpg")
    window._photo_list_model.load_photos([photo])
    assert not window._bulk_archive_button.isVisible()
    assert not window._bulk_delete_button.isVisible()
    # 2.9.28：选区数量文案与批量操作同现同隐（0 选区隐藏）。
    assert not window._selection_count_label.isVisible()
    selection = window._photo_list.selectionModel()
    selection.select(window._photo_list_model.index(0, 0), selection.SelectionFlag.Select)
    assert window._bulk_archive_button.isVisible()
    assert window._bulk_archive_button.text() == text.BULK_ARCHIVE_BUTTON.format(count=1)
    assert window._bulk_delete_button.text() == text.BULK_DELETE_BUTTON.format(count=1)
    assert window._selection_count_label.isVisible()
    assert window._selection_count_label.text() == text.LIBRARY_SELECTION_COUNT.format(count=1)
    selection.clearSelection()
    assert not window._bulk_archive_button.isVisible()
    assert not window._bulk_delete_button.isVisible()
    assert not window._selection_count_label.isVisible()


def test_bulk_bar_disables_during_busy(library) -> None:
    window = library.window
    photo = Photo(path=PhotoPath("photos/a.jpg"), folder_id=None, original_name="a.jpg")
    window._photo_list_model.load_photos([photo])
    selection = window._photo_list.selectionModel()
    selection.select(window._photo_list_model.index(0, 0), selection.SelectionFlag.Select)
    reservation = window._task_coordinator.reserve("扫描")
    window._render_workspace_actions()
    assert not window._bulk_archive_button.isEnabled()
    assert not window._bulk_delete_button.isEnabled()
    window._task_coordinator.release(reservation)
    window._render_workspace_actions()
    assert window._bulk_archive_button.isEnabled()
    assert window._bulk_delete_button.isEnabled()


def test_detail_dialog_opens_for_double_clicked_photo(library, monkeypatch) -> None:
    window = library.window
    photo = Photo(
        path=PhotoPath("photos/a.jpg"), folder_id=None, original_name="a.jpg",
    )
    window._photos_by_id[photo.id] = photo
    window._photo_list_model.load_photos([photo])
    index = window._photo_list_model.index(0, 0)
    exec_mock = Mock(return_value=1)
    monkeypatch.setattr(
        module, "PhotoDetailDialog",
        lambda *args, **kwargs: SimpleNamespace(exec=exec_mock),
    )
    window._photo_list.activated.emit(index)
    exec_mock.assert_called_once()


def test_detail_dialog_shows_count_after_query(library) -> None:
    """The filter-bar count reflects the query size after every refresh."""
    window = library.window
    window._refresh_photo_list()
    assert window._filter_bar._count_label.text() == text.FILTER_RESULT_COUNT.format(count=0)


def test_detail_dialog_degrades_without_data(qtbot) -> None:
    """No badge, no captured time, no thumbnail → explicit fallbacks only."""
    from PySide6.QtWidgets import QLabel

    from photo_archiver.presentation.views.photo_detail_dialog import PhotoDetailDialog

    photo = Photo(path=PhotoPath("photos/x.jpg"), folder_id=None, original_name=None)
    dialog = PhotoDetailDialog(photo, badge=None, thumbnail_path=None)
    qtbot.addWidget(dialog)
    assert dialog.windowTitle() == text.PHOTO_DETAIL_TITLE
    texts = [widget.text() for widget in dialog.findChildren(QLabel)]
    assert text.PHOTO_DETAIL_CAPTURED_UNKNOWN in texts
    assert text.PHOTO_DETAIL_THUMB_PENDING in texts
    assert text.PHOTO_DETAIL_STATUS.format(badge=text.FILTER_STATUS_UNMATCHED) in texts
    assert text.PHOTO_DETAIL_PATH.format(path=str(photo.path.raw_path)) in texts


# ---- 2026-09-30 选中态优化：选择操作簇 + 多选交互回归 ----
# QTest 纪律（方案 §15）：所有修饰键/拖拽交互走 QTest 标准接口——手工构造
# QMouseEvent 会静默丢失修饰键（运行时探针实证），禁止用于交互断言。


def _seed_photos(library, count: int):
    window = library.window
    photos = [
        Photo(
            path=PhotoPath(f"photos/p{i}.jpg"),
            folder_id=None,
            original_name=f"p{i}.jpg",
        )
        for i in range(count)
    ]
    window._photo_list_model.load_photos(photos)
    return photos


def _photo_rect(window, row: int) -> QRect:
    model = window._photo_list_model
    return window._photo_list.visualRect(model.index(row, 0))


def _wait_laid_out(qtbot, window) -> None:
    model = window._photo_list_model
    qtbot.waitUntil(
        lambda: model.rowCount() > 0
        and window._photo_list.visualRect(model.index(0, 0)).isValid(),
        timeout=5000,
    )


def test_select_all_button_is_permanent_without_selection(library) -> None:
    """§19：「全选」常驻可见可用；0 选区时批量动作/清除选择全部隐藏。
    2.9.28：tooltip 明示作用范围＝当前照片墙（当前筛选/批次结果）。"""
    window = library.window
    assert window._select_all_button.text() == text.SELECT_ALL_PHOTOS
    assert window._select_all_button.isVisible()
    assert window._select_all_button.isEnabled()
    assert text.LIBRARY_SELECT_ALL_TOOLTIP in window._select_all_button.toolTip()
    assert not window._clear_selection_button.isVisible()
    assert not window._bulk_archive_button.isVisible()
    assert not window._bulk_delete_button.isVisible()


def test_select_all_scopes_to_current_model_rows(library) -> None:
    """§11/§20：selectAll 作用于模型行 = 当前筛选结果，不越过筛选。"""
    window = library.window
    _seed_photos(library, 5)
    window._select_all_button.click()
    assert len(window._photo_list.selectedIndexes()) == 5
    assert window._bulk_archive_button.text() == text.BULK_ARCHIVE_BUTTON.format(count=5)


def test_select_all_on_empty_library_is_noop(library) -> None:
    """§19 补充：0 张照片时点全选——无异常、无选区、批量栏不出现。"""
    window = library.window
    window._select_all_button.click()
    assert window._photo_list.selectedIndexes() == []
    assert not window._bulk_archive_button.isVisible()


def test_clear_selection_hides_bulk_bar(library) -> None:
    """§19：「清除选择」仅在有选区时可见；点击后选区与批量栏一并归零。"""
    window = library.window
    _seed_photos(library, 2)
    selection = window._photo_list.selectionModel()
    selection.select(window._photo_list_model.index(0, 0), selection.SelectionFlag.Select)
    assert window._clear_selection_button.isVisible()
    window._clear_selection_button.click()
    assert window._photo_list.selectedIndexes() == []
    assert not window._clear_selection_button.isVisible()
    assert not window._bulk_archive_button.isVisible()


def test_selection_cluster_disables_during_busy(library) -> None:
    """§19：busy 期间全选/清除选择置灰，disabled 按钮不触发任何槽。"""
    window = library.window
    _seed_photos(library, 1)
    selection = window._photo_list.selectionModel()
    selection.select(window._photo_list_model.index(0, 0), selection.SelectionFlag.Select)
    reservation = window._task_coordinator.reserve("扫描")
    window._render_workspace_actions()
    assert not window._select_all_button.isEnabled()
    assert not window._clear_selection_button.isEnabled()
    window._task_coordinator.release(reservation)
    window._render_workspace_actions()
    assert window._select_all_button.isEnabled()
    assert window._clear_selection_button.isEnabled()


def test_marquee_selection_rect_visibility_is_enabled(library) -> None:
    """§18：框选矩形可见开关已开启（框选能力本身原生存在）。"""
    assert library.window._photo_list.isSelectionRectVisible() is True


def test_model_reload_resets_selection(library) -> None:
    """§20：筛选切换（load_photos → modelReset）清空选区——既有行为钉死；
    新结果集上全选只覆盖新行数。"""
    window = library.window
    _seed_photos(library, 3)
    window._select_all_button.click()
    assert len(window._photo_list.selectedIndexes()) == 3
    _seed_photos(library, 2)
    assert window._photo_list.selectedIndexes() == []
    assert not window._bulk_archive_button.isVisible()
    window._select_all_button.click()
    assert len(window._photo_list.selectedIndexes()) == 2


def test_ctrl_click_multi_select_reaches_bulk_consumers(library, qtbot) -> None:
    """§17/§21：Ctrl 跳选经 QTest 验证；选区消费端拿到完整 id 集合。"""
    window = library.window
    photos = _seed_photos(library, 6)
    _wait_laid_out(qtbot, window)
    viewport = window._photo_list.viewport()
    QTest.mouseClick(
        viewport, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier, _photo_rect(window, 0).center(),
    )
    QTest.mouseClick(
        viewport, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ControlModifier, _photo_rect(window, 3).center(),
    )
    rows = sorted(index.row() for index in window._photo_list.selectedIndexes())
    assert rows == [0, 3]
    assert set(window._collect_selected_photo_ids()) == {
        photos[0].id, photos[3].id,
    }


def test_shift_click_range_select_via_qtest(library, qtbot) -> None:
    """§17：Shift 范围选择经 QTest 验证。"""
    window = library.window
    _seed_photos(library, 6)
    _wait_laid_out(qtbot, window)
    viewport = window._photo_list.viewport()
    QTest.mouseClick(
        viewport, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier, _photo_rect(window, 0).center(),
    )
    QTest.mouseClick(
        viewport, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ShiftModifier, _photo_rect(window, 2).center(),
    )
    rows = sorted(index.row() for index in window._photo_list.selectedIndexes())
    assert rows == [0, 1, 2]


def test_drag_marquee_click_semantics_on_cell(library, qtbot) -> None:
    """§17：从 cell-0 右下方单元间隙按下、密步进拖过 cell-0、在中心释放。

    Windows 原生平台下 QTest 合成的移动不携带按键，框选扫掠不推进（QtTest
    平台限制，真实用户鼠标拖拽不受影响）——本用例因此钉死的是"该手势序列
    在任何语义下（框选扫掠或 press/release 点击）都必须恰好选中 cell-0、
    邻格不受污染"；真正的框选扫掠行为由 offscreen 子进程探针验证（见下）。
    """
    window = library.window
    _seed_photos(library, 6)
    _wait_laid_out(qtbot, window)
    viewport = window._photo_list.viewport()
    cell = _photo_rect(window, 0)
    start = QPoint(cell.right() + 4, cell.bottom() + 6)
    end = QPoint(cell.center().x(), cell.center().y())
    QTest.mousePress(
        viewport, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier, start,
    )
    steps = 24
    for step in range(1, steps + 1):
        QTest.mouseMove(viewport, QPoint(
            int(start.x() + (end.x() - start.x()) * step / steps),
            int(start.y() + (end.y() - start.y()) * step / steps),
        ))
        qtbot.wait(0)
    QTest.mouseRelease(
        viewport, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier, end,
    )
    rows = sorted(index.row() for index in window._photo_list.selectedIndexes())
    assert rows == [0]


_MARQUEE_PROBE = """\"\"\"Offscreen marquee probe: rubber band visibility + swept selection.

Runs in an isolated subprocess because Windows-native QTest moves carry no
mouse buttons (QCursor.setPos path), so the marquee never advances there;
the offscreen platform synthesizes button-held moves. Config replicates the
photo wall exactly. Hand-built QMouseEvent moves are used for BUTTON-HELD
drag only — no keyboard modifiers involved (the QTest discipline in the
plan bans hand-built events for MODIFIER behavior, which stays on QTest).
\"\"\"
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import (
    QAbstractListModel, QEvent, QModelIndex, QPoint, QPointF, QSize, Qt,
)
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QAbstractItemView, QListView

app = QApplication(sys.argv)
assert app.platformName() == "offscreen"


class M(QAbstractListModel):
    def __init__(self, n):
        super().__init__()
        self._n = n

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self._n

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            return f"item{index.row()}"
        return None


view = QListView()
view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
view.setViewMode(QListView.ViewMode.IconMode)
view.setFlow(QListView.Flow.LeftToRight)
view.setWrapping(True)
view.setResizeMode(QListView.ResizeMode.Adjust)
view.setUniformItemSizes(True)
view.setGridSize(QSize(184, 202))
view.setSpacing(8)
view.setSelectionRectVisible(True)
assert view.isSelectionRectVisible() is True
view.setModel(M(6))
view.resize(600, 700)
view.show()
app.processEvents()


def send(vp, etype, pos, button, buttons):
    global_pos = QPointF(vp.mapToGlobal(QPointF(pos)))
    QApplication.sendEvent(
        vp,
        QMouseEvent(etype, QPointF(pos), global_pos, button, buttons,
                    Qt.KeyboardModifier.NoModifier),
    )


viewport = view.viewport()
cell = view.visualRect(view.model().index(0, 0))
last = view.visualRect(view.model().index(5, 0))
strip_top = last.bottom() + 12
before = viewport.grab().toImage()

# 间隙按下 → 下探到最后一行下方的确定空白带 → 横向扫过（框带底缘在此区域内）
start = QPoint(cell.right() + 4, cell.bottom() + 6)
send(viewport, QEvent.Type.MouseButtonPress, start,
     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
app.processEvents()
strip_entry = QPoint(start.x() + 30, strip_top + 2)
for step in range(1, 25):
    x = start.x() + (strip_entry.x() - start.x()) * step / 24
    y = start.y() + (strip_entry.y() - start.y()) * step / 24
    send(viewport, QEvent.Type.MouseMove, QPoint(int(x), int(y)),
         Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
    app.processEvents()
for step in range(1, 13):
    send(viewport, QEvent.Type.MouseMove,
         QPoint(strip_entry.x() + step * 8, strip_entry.y() + step * 2),
         Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
    app.processEvents()
during = viewport.grab().toImage()

changed = sum(
    1
    for x in range(strip_entry.x(), strip_entry.x() + 96)
    for y in range(strip_entry.y(), strip_entry.y() + 26)
    if during.pixelColor(x, y) != before.pixelColor(x, y)
)
print(f"BAND_PIXELS={changed}")

# 框带收回到只覆盖 cell-0 → 释放：真实框选扫掠的选区必须恰好是它
end = QPoint(cell.center().x(), cell.center().y())
for step in range(1, 41):
    x = strip_entry.x() + 96 + (end.x() - (strip_entry.x() + 96)) * step / 40
    y = strip_entry.y() + 24 + (end.y() - (strip_entry.y() + 24)) * step / 40
    send(viewport, QEvent.Type.MouseMove, QPoint(int(x), int(y)),
         Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
    app.processEvents()
send(viewport, QEvent.Type.MouseButtonRelease, end,
     Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
app.processEvents()
rows = sorted(index.row() for index in view.selectedIndexes())
print(f"SWEPT_ROWS={rows}")
"""


def test_marquee_band_paints_and_sweeps_offscreen(tmp_path) -> None:
    """§17/§18：框选矩形拖拽期间可见 + 真实框选扫掠选中目标（offscreen 子进程）。

    生产布线由进程内 test_marquee_selection_rect_visibility_is_enabled 钉死；
    本用例在受控 Qt 平台上证明该布线产生可见的框选矩形，且框带只覆盖
    cell-0 时扫掠选区恰好是 cell-0（清除并选中语义，不残留邻格）。
    """
    script = tmp_path / "marquee_probe.py"
    script.write_text(_MARQUEE_PROBE, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    pixels = int(result.stdout.split("BAND_PIXELS=")[1].splitlines()[0])
    swept = result.stdout.split("SWEPT_ROWS=")[1].splitlines()[0]
    assert pixels >= 8, f"rubber band not painted: {pixels} changed pixels"
    assert swept == "[0]", f"marquee sweep selected {swept}, expected [0]"

# ── 参考图 M2/M8/DEC-06/DEC-07 视觉对齐（2026-10-30 基线裁决）───────────────


def test_library_page_header_shows_title_and_stats(library) -> None:
    """参考图 M2：页头「照片库」标题＋全库统计副标题。"""
    from photo_archiver.presentation import ui_text as text

    window = library.window
    assert window._library_stats_label.text() == text.LIBRARY_PAGE_STATS.format(
        photos=0, persons=0,
    )


def test_filter_card_matches_content_height_and_scrolls_in_short_window(
    library,
    qtbot,
) -> None:
    """筛选卡片与内容区上下对齐；矮窗口仅中间控件区出现滚动。"""
    window = library.window
    panel_card = window._filter_bar.parentWidget()
    content = window._photo_list_stack.parentWidget()
    window.resize(1200, 800)
    qtbot.wait(0)

    assert abs(panel_card.geometry().top() - content.geometry().top()) <= 1
    assert abs(panel_card.geometry().bottom() - content.geometry().bottom()) <= 1
    assert window._filter_bar._scroll_area.height() > 300

    window._filter_bar._time_mode_combo.setCurrentIndex(1)
    window.resize(1000, 400)
    qtbot.wait(20)

    assert abs(panel_card.geometry().top() - content.geometry().top()) <= 1
    assert abs(panel_card.geometry().bottom() - content.geometry().bottom()) <= 1
    assert window._filter_bar._scroll_area.verticalScrollBar().maximum() > 0, (
        f"window={window.height()}, card={panel_card.height()}, "
        f"bar={window._filter_bar.height()}, "
        f"scroll={window._filter_bar._scroll_area.height()}, "
        f"content={window._filter_bar._scroll_area.widget().height()}, "
        f"hint={window._filter_bar._scroll_area.widget().sizeHint().height()}"
    )
    assert window._filter_bar._panel_title.isVisible()
    assert window._filter_bar._count_label.isVisible()
    assert window._filter_bar._summary_label.isVisible()


def test_multi_status_filter_merges_union_results(library, monkeypatch) -> None:
    """自选多状态在一次控制器查询中下推 OR，不再逐状态拼接。"""
    from photo_archiver.domain import MatchStatus
    from photo_archiver.presentation.filter_state import FilterState

    window = library.window
    photo_a = Photo(path=PhotoPath("photos/a.jpg"), folder_id=None, original_name="a.jpg")
    photo_b = Photo(path=PhotoPath("photos/b.jpg"), folder_id=None, original_name="b.jpg")
    calls = []

    def search(criteria, *, statuses=None, recognition_run_id=None):
        calls.append((criteria, statuses, recognition_run_id))
        return [photo_a, photo_b]

    monkeypatch.setattr(window._photo_list_controller, "search_photos", search)
    window._on_filter_changed(FilterState(
        None, None, None, ("pending", "approved"),
    ))

    assert len(calls) == 1
    assert calls[0][1] == (MatchStatus.PENDING, MatchStatus.APPROVED)
    assert window._photo_list_model.rowCount() == 2
    assert window._current_criteria is None  # 多选不落入单条镜像（导出语义诚实）
    assert window._filter_state.zero_status is False


def test_single_status_state_keeps_single_criteria_mirror(library, monkeypatch) -> None:
    """单选状态：_current_criteria 镜像该状态 criteria（导出 hold-point 语义）。"""
    from photo_archiver.presentation.filter_state import FilterState

    window = library.window
    monkeypatch.setattr(window._photo_list_controller, "search_photos", Mock(return_value=[]))
    monkeypatch.setattr(window._photo_list_controller, "list_photos", Mock(return_value=[]))
    state = FilterState(
        None, None, None, ("pending",),
    )
    window._on_filter_changed(state)
    assert window._current_criteria == state.status_criteria("pending")


def test_status_counts_backfilled_from_shared_axes(library, monkeypatch) -> None:
    """四种状态计数由一次聚合调用回填，且不加载匹配照片列表。"""
    expected = {"pending": 3, "approved": 2, "rejected": 1, "unmatched": 4}
    status_counts = Mock(return_value=expected)
    window = library.window
    monkeypatch.setattr(window._photo_list_controller, "status_counts", status_counts)
    search = Mock(side_effect=AssertionError("counts must not run per-state photo searches"))
    monkeypatch.setattr(window._photo_list_controller, "search_photos", search)

    window._update_status_counts()

    status_counts.assert_called_once()
    assert window._filter_bar._status_counts == expected
    search.assert_not_called()


def test_status_count_failure_degrades_labels_without_blocking_wall(
    library,
    monkeypatch,
) -> None:
    """聚合查询异常只撤下计数，照片墙仍使用已返回的筛选结果。"""
    from photo_archiver.presentation.filter_state import FilterState

    window = library.window
    photo = Photo(path=PhotoPath("photos/a.jpg"), original_name="a.jpg")
    monkeypatch.setattr(
        window._photo_list_controller,
        "search_photos",
        Mock(return_value=[photo]),
    )
    monkeypatch.setattr(
        window._photo_list_controller,
        "status_counts",
        Mock(side_effect=OSError("database unavailable")),
    )

    window._on_filter_changed(FilterState(None, None, None, ("pending",)))

    assert window._photo_list_model.rowCount() == 1
    assert window._filter_bar._status_counts == {}
    assert window._filter_bar.result_count == 1


def test_library_stats_use_scalar_counts_not_full_entity_lists(library, monkeypatch) -> None:
    """页头全库统计不得因刷新而读取完整照片/人员列表。"""
    window = library.window
    count_photos = Mock(return_value=1234)
    count_persons = Mock(return_value=56)
    monkeypatch.setattr(window._photo_list_controller, "count_photos", count_photos)
    monkeypatch.setattr(window._context.services.list_persons, "count_all", count_persons)
    monkeypatch.setattr(
        window._photo_list_controller,
        "list_photos",
        Mock(side_effect=AssertionError("stats must not call list_photos")),
    )
    monkeypatch.setattr(
        window._context.services.list_persons,
        "execute",
        Mock(side_effect=AssertionError("stats must not hydrate the roster")),
    )

    window._update_library_stats()

    assert window._library_stats_label.text() == text.LIBRARY_PAGE_STATS.format(
        photos=1234,
        persons=56,
    )
    count_photos.assert_called_once_with()
    count_persons.assert_called_once_with()


def test_filter_refresh_reuses_badges_for_retained_photos(library, monkeypatch) -> None:
    """只有新进入结果的照片查询徽章；数据刷新仍重新读取全部徽章。"""
    from photo_archiver.presentation.filter_state import FilterState
    from photo_archiver.presentation.views.photo_list_model import STATUS_BADGE_ROLE

    window = library.window
    photos = [
        Photo(path=PhotoPath(f"photos/{key}.jpg"), original_name=f"{key}.jpg")
        for key in ("a", "b", "c")
    ]
    badges = Mock(side_effect=lambda ids: {pid: f"徽章-{pid}" for pid in ids})
    monkeypatch.setattr(window._photo_list_controller, "status_badges", badges)
    monkeypatch.setattr(
        window._photo_list_controller,
        "list_photos",
        Mock(return_value=photos[:2]),
    )
    window._refresh_photo_list()
    assert badges.call_args.args[0] == [photos[0].id, photos[1].id]
    cached_b = window._photo_list_model.index(1, 0).data(STATUS_BADGE_ROLE)

    badges.reset_mock()
    monkeypatch.setattr(
        window._photo_list_controller,
        "search_photos",
        Mock(return_value=photos[1:]),
    )
    window._on_filter_changed(FilterState(None, None, None, ("pending",)))

    assert badges.call_args.args[0] == [photos[2].id]
    assert window._photo_list_model.index(0, 0).data(STATUS_BADGE_ROLE) == cached_b
    assert window._photo_list_model.index(1, 0).data(STATUS_BADGE_ROLE) is not None

    badges.reset_mock()
    window._refresh_photo_list()  # 非筛选的数据变更刷新不复用旧状态
    assert badges.call_args.args[0] == [photos[1].id, photos[2].id]


def test_thumbnail_requests_are_limited_to_visible_range_and_follow_scroll(
    library,
    monkeypatch,
    qtbot,
) -> None:
    """大结果集只请求可见区及附近缩略图，滚到底部后加载末尾照片。"""
    window = library.window
    photos = [
        Photo(path=PhotoPath(f"photos/p{row}.jpg"), original_name=f"p{row}.jpg")
        for row in range(200)
    ]
    monkeypatch.setattr(
        window._photo_list_controller,
        "list_photos",
        Mock(return_value=photos),
    )
    loader = window._photo_list_controller.load_thumbnail
    window._refresh_photo_list()
    window._thumbnail_dispatch_timer.stop()
    loader.reset_mock()
    qtbot.wait(0)

    window._load_visible_thumbnails()

    first_requests = {call.args[0] for call in loader.call_args_list}
    assert 0 < len(first_requests) < len(photos)

    loader.reset_mock()
    scrollbar = window._photo_list.verticalScrollBar()
    scrollbar.setValue(scrollbar.maximum())
    qtbot.wait(0)
    window._thumbnail_dispatch_timer.stop()
    window._load_visible_thumbnails()

    last_requests = {call.args[0] for call in loader.call_args_list}
    assert last_requests
    assert photos[-1].id in last_requests


def test_generic_next_step_button_retired_from_photo_library(library) -> None:
    """2.9.23（任务首页升级）：照片库页头通用「下一步」按钮退役——全局
    唯一下一步入口＝工作台 CTA；本页保留照片库特有操作。"""
    window = library.window
    assert not hasattr(window, "_next_step_button")
    assert not hasattr(window, "_match_next_button")
    assert not hasattr(window, "_archive_next_button")
    assert not hasattr(window, "_on_workspace_next")
    # 照片库特有操作仍完整在位：筛选、批次轴、全选/清除、批量归档/删除、
    # 空库扫描 CTA。
    for attr in (
        "_filter_bar", "_library_run_combo", "_select_all_button",
        "_clear_selection_button", "_bulk_archive_button",
        "_bulk_delete_button", "_empty_scan_button",
    ):
        assert getattr(window, attr) is not None


# ── 2.9.24 状态筛选语义重构：三态契约/统一清除/自选零态 ─────────────────────


def _uncheck_all_statuses(window) -> None:
    for check in window._filter_bar._status_checks.values():
        check.setChecked(False)


def _make_person(name: str):
    from photo_archiver.domain import Person

    return Person(name=name)


def _select_run(window, run) -> None:
    """值比较选中批次下拉项（QVariant 按 identity 比较 UUID——findData 会漏）。"""
    combo = window._library_run_combo
    for index in range(combo.count()):
        data = combo.itemData(index)
        if data is not None and str(data) == str(run.id):
            combo.setCurrentIndex(index)
            return
    raise AssertionError("seeded run missing from combo")


def test_zero_status_shows_zero_wall_without_full_library_fallback(
    library, monkeypatch,
) -> None:
    """验收 3：自选零勾选＝照片墙空 + 第 4 空态说明；没有任何路径回退全库。"""
    from photo_archiver.presentation.filter_state import FilterState

    window = library.window
    library.state.value = READY
    window._refresh_workspace_state()
    list_photos = Mock(
        side_effect=AssertionError("zero-status must never fall back to list_photos"),
    )
    monkeypatch.setattr(window._photo_list_controller, "list_photos", list_photos)
    monkeypatch.setattr(
        window._photo_list_controller, "search_photos", Mock(return_value=[]),
    )

    window._on_filter_changed(FilterState(
        None, None, None, (),
    ))

    assert window._photo_list_model.rowCount() == 0
    assert window._photo_list_stack.currentIndex() == 4  # 自选零状态空态
    assert window._filter_bar._count_label.text() == text.FILTER_RESULT_COUNT.format(count=0)


def test_show_all_statuses_action_restores_results_keeps_conditions(
    library, monkeypatch,
) -> None:
    """验收 4：零勾选页「显示全部状态」只切回模式，人员/日期/批次保留。"""


    window = library.window
    library.state.value = READY
    window._refresh_workspace_state()
    photo = Photo(path=PhotoPath("photos/a.jpg"), folder_id=None, original_name="a.jpg")
    seen: list[object] = []
    monkeypatch.setattr(
        window._photo_list_controller, "list_photos", Mock(return_value=[photo]),
    )  # 页头统计共用 list_photos；轴查询路径由 seen 断言

    def search(criteria, *, statuses=None, recognition_run_id=None):
        seen.append(criteria)
        return [photo]

    monkeypatch.setattr(window._photo_list_controller, "search_photos", search)
    bar = window._filter_bar
    bar.set_persons([_make_person("Alice")])
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice（0＝未锁定项）
    bar._time_mode_combo.setCurrentIndex(1)
    _uncheck_all_statuses(window)
    assert window._photo_list_stack.currentIndex() == 4  # 零状态页

    window._empty_show_all_button.click()

    # 锁定语境的「显示全部状态」＝两可见状态恢复全勾（pending/approved）。
    assert window._filter_state.selected_statuses == ("pending", "approved")
    state = window._filter_state
    assert state.zero_status is False
    assert state.person_id is not None  # 人员轴保留
    assert state.captured_from is not None  # 时间轴保留
    assert window._photo_list_model.rowCount() == 1  # 结果恢复
    assert window._photo_list_stack.currentIndex() == 0  # 回照片墙
    assert seen and seen[-1].person_id is not None  # 查询带轴条件


def test_filter_change_clears_stale_selection(library, monkeypatch) -> None:
    """验收 6：切换筛选后旧照片选区不残留（不得作用于新结果集）。"""
    from photo_archiver.presentation.filter_state import ALL_STATUS_KEYS, FilterState

    window = library.window
    library.state.value = READY
    window._refresh_workspace_state()
    photo = Photo(path=PhotoPath("photos/a.jpg"), folder_id=None, original_name="a.jpg")
    monkeypatch.setattr(
        window._photo_list_controller, "search_photos", Mock(return_value=[photo]),
    )
    monkeypatch.setattr(
        window._photo_list_controller, "list_photos", Mock(return_value=[photo]),
    )  # ALL 模式无轴约束走 list_all
    window._on_filter_changed(FilterState(None, None, None, ALL_STATUS_KEYS))
    window._photo_list.selectAll()
    assert window._photo_list.selectedIndexes()  # 建立选区

    window._on_filter_changed(FilterState(
        None, None, None, ("approved",),
    ))

    assert not window._photo_list.selectedIndexes()  # 旧选区已清


def test_unified_clear_resets_person_status_date_and_batch(library, monkeypatch) -> None:
    """统一空态清除逻辑：五类条件一次复位，照片墙/摘要单次刷新。"""
    from photo_archiver.application.dtos.people_admin import ImportBatchSummary
    from photo_archiver.domain import RecognitionRun
    from photo_archiver.domain.entities.import_batch import (
        BATCH_STATUS_CONFIRMED,
        ImportBatch,
    )

    window = library.window
    library.state.value = READY
    window._refresh_workspace_state()
    photo = Photo(path=PhotoPath("photos/a.jpg"), folder_id=None, original_name="a.jpg")
    list_photos = Mock(return_value=[photo])
    monkeypatch.setattr(window._photo_list_controller, "list_photos", list_photos)
    monkeypatch.setattr(
        window._photo_list_controller, "search_photos", Mock(return_value=[photo]),
    )
    refresh_calls: list[int] = []
    original_refresh = window._refresh_photo_list

    def counting_refresh(*, preserve_view_data=False):
        refresh_calls.append(1)
        original_refresh(preserve_view_data=preserve_view_data)

    monkeypatch.setattr(window, "_refresh_photo_list", counting_refresh)
    run = RecognitionRun(parameters={})
    window._context.repositories.recognition_runs.add_run(run)
    monkeypatch.setattr(
        window._context.services.list_recognition_runs,
        "list_run_photo_ids",
        Mock(return_value={photo.id}),
    )
    roster_batch = ImportBatch(
        file_name="名单.xlsx",
        file_hash="roster-hash",
        source_type="excel",
        status=BATCH_STATUS_CONFIRMED,
    )
    person = _make_person("Alice")
    person.source_batch_id = roster_batch.id
    bar = window._filter_bar
    bar.set_roster(
        [person], [ImportBatchSummary(batch=roster_batch, person_count=1)],
    )
    bar._roster_batch_combo.setCurrentIndex(1)  # 名单批次
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice（0＝未锁定项）
    bar._status_checks["approved"].setChecked(False)  # 状态仅选待审核
    bar._time_mode_combo.setCurrentIndex(1)  # 自定义时间
    combo = window._library_run_combo
    window._refresh_photo_list()  # 下拉重建后包含真实运行
    _select_run(window, run)  # 识别批次（触发刷新）
    assert window._photo_list_model.rowCount() == 1  # 清除前结果非空
    assert bar.result_count == 1
    refresh_calls.clear()

    window._clear_all_filters()

    assert len(refresh_calls) == 1  # 单次刷新（批次复位不二次触发查询）
    assert bar._roster_batch_combo.currentIndex() == 0  # 名单批次复位
    assert bar._person_combo.currentIndex() == 0  # 人员复位＝回未锁定项
    assert window._filter_state.status_unrestricted  # 状态恢复全选（不限制）
    assert bar._time_mode_combo.currentIndex() == 0  # 时间回全部时间
    assert not bar._from_label.isVisible() and not bar._from_edit.isVisible()
    assert not bar._to_label.isVisible() and not bar._to_edit.isVisible()
    assert combo.currentIndex() == 0  # 识别批次复位
    assert window._library_run_filter_id is None
    assert window._filter_state.has_axis_constraints is False
    assert window._photo_list_model.rowCount() == 1  # 显示完整照片库
    assert bar.summary_text == text.FILTER_SUMMARY_NONE  # 摘要同步更新（批次段已移除）
    assert bar.result_count == 1  # 结果数同步刷新


def test_summary_distinguishes_modes_and_carries_batch(library, monkeypatch) -> None:
    """摘要区分全选/部分勾选/零勾选；零选表明结果为空；批次段随条件展示。"""
    from photo_archiver.domain import RecognitionRun

    window = library.window
    library.state.value = READY
    window._refresh_workspace_state()
    monkeypatch.setattr(
        window._photo_list_controller, "search_photos", Mock(return_value=[]),
    )
    monkeypatch.setattr(
        window._photo_list_controller, "list_photos", Mock(return_value=[]),
    )
    bar = window._filter_bar
    run = RecognitionRun(parameters={})
    window._context.repositories.recognition_runs.add_run(run)
    combo = window._library_run_combo
    window._refresh_photo_list()  # 下拉重建后包含真实运行
    _select_run(window, run)  # 真实路径选中批次（触发刷新）
    run_part = text.FILTER_SUMMARY_RUN.format(name=combo.currentText())

    assert run_part in bar.summary_text
    assert "状态：" not in bar.summary_text  # 全选（不限制）无状态段

    bar._status_checks["pending"].setChecked(False)  # 部分勾选＝并集
    summary = bar.summary_text
    assert "状态：待审核" not in summary
    assert "已通过" in summary  # 部分勾选列出剩余状态
    assert run_part in summary  # 批次段仍在

    _uncheck_all_statuses(window)
    summary = bar.summary_text
    assert text.FILTER_SUMMARY_STATUS_NONE in summary  # 自选零选表明结果为空
    assert summary != text.FILTER_SUMMARY_NONE
    assert run_part in summary  # 批次段仍在


def test_zero_status_counts_keep_axes(library, monkeypatch) -> None:
    """自选零状态时状态计数仍按人员/日期轴查询（不回退全库计数）。"""


    window = library.window
    library.state.value = READY
    window._refresh_workspace_state()
    seen: list[object] = []

    def count(criteria, *, recognition_run_id=None):
        seen.append((criteria, recognition_run_id))
        return {"pending": 0, "approved": 0, "rejected": 0, "unmatched": 0}

    monkeypatch.setattr(window._photo_list_controller, "status_counts", count)
    bar = window._filter_bar
    person = _make_person("Alice")
    bar.set_persons([person])
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice（0＝未锁定项）
    _uncheck_all_statuses(window)
    seen.clear()  # 排除模式/勾选切换触发的聚合计数，只看直接调用

    window._update_status_counts()

    assert len(seen) == 1
    assert seen[0][0].person_id == person.id  # 零勾选仍保留人员轴
