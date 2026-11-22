"""Batch 3 navigation, overview CTA and persistent task panel (no workers).

Information-architecture acceptance: six navigation entries (stage B adds
人员与分组; 2.9.16 replaces the review center with the data-processing
center), page stack, settings trigger row, data-tools page hosting the
maintenance actions, and a task panel that stays visible on every page.
"""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QCommandLinkButton,
    QFrame,
    QLabel,
    QPushButton,
    QToolBar,
    QToolButton,
    QMessageBox,
    QStyle,
    QStyleOptionViewItem,
    QStyledItemDelegate,
)

from photo_archiver.application.dtos.workspace import (
    ModelAvailability, WorkspaceStatus,
)
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.visual_style import (
    BANNER_OBJECT_NAME, SEVERITY_PROPERTY,
)
from photo_archiver.presentation.views import main_window as module
from photo_archiver.presentation.views.main_window import (
    MainWindow,
    _NavigationItemDelegate,
)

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
def nav(qtbot, make_sqlite_context, monkeypatch, tmp_path):
    """A shown MainWindow over a mockable readiness snapshot; no workers."""
    context = make_sqlite_context(
        db_name="nav_ui.db", model_path=tmp_path / "missing-models",
    )
    state = SimpleNamespace(value=EMPTY)
    query = Mock(side_effect=lambda root: state.value)
    monkeypatch.setattr(context.services.workspace_readiness, "execute", query)
    monkeypatch.setattr(context.worker_executor, "submit", Mock(
        side_effect=AssertionError("Navigation tests must not launch workers"),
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


def test_main_toolbar_hosts_plugin_actions_only(nav) -> None:
    """Owner 2026-10-30：固定入口栏撤除——四个流程动作不再占顶部工具栏。

    工具栏对象保留为插件挂点（ADR-038 findChild "Main"）；默认零插件时
    工具栏隐藏（界面上完全不出现）。三个固定动作仍存在且可用（入口移入
    各页面：导入→人员与分组页按钮、扫描→照片库页下一步/空态、归档→照片
    库页下一步/批量归档；审核动作已随审核中心退役移除）。
    """
    window = nav.window
    toolbar = window.findChild(QToolBar, "Main")
    assert toolbar is not None
    assert toolbar.actions() == []
    assert toolbar.isHidden()
    # 固定动作仍完整接线：在窗口准入体系内（忙碌置灰集）、可从其入口
    # 触发（各动作的启用态仍随工作区快照/任务态计算，如归档需配置根目录）。
    assert not hasattr(window, "_review_action")  # 2.9.16 审核中心退役
    for action in (
        window._import_action, window._scan_action,
        window._archive_action,
    ):
        assert action in window._conflicting_actions


def test_data_tools_page_holds_maintenance_actions(nav) -> None:
    """维护四入口＝数据工具页操作卡（阶段 2 §4-C：可见标题＋两行描述）。

    卡片点击经 ``action.trigger()`` 走原处理器链——卡片文本必须与 QAction
    文本一致，描述（description）来自 DATA_TOOLS_*_DESC，两组标题均在页
    面上，且主工具栏不出现任何维护入口（D1 裁决保持）。
    """
    window = nav.window
    cards = window.findChildren(QCommandLinkButton, "ActionCard")
    assert len(cards) == 4
    labels = {card.text() for card in cards}
    assert labels == {
        text.ACTION_EXPORT_DATA, text.ACTION_DETECT_DUPLICATES,
        text.ACTION_REANALYZE_ALL, text.ACTION_DELETE_PERSON,
    }
    descriptions = {card.description() for card in cards}
    assert descriptions == {
        text.DATA_TOOLS_EXPORT_DESC, text.DATA_TOOLS_DUPLICATES_DESC,
        text.DATA_TOOLS_REANALYZE_DESC, text.DATA_TOOLS_DELETE_PERSON_DESC,
    }
    page = window._pages.widget(4)
    page_texts = {label.text() for label in page.findChildren(QLabel)}
    assert {
        text.DATA_TOOLS_GENERAL_GROUP, text.DATA_TOOLS_MAINTENANCE_GROUP,
    } <= page_texts
    main = window.findChild(QToolBar, "Main")
    assert main is not None
    assert not labels & {action.text() for action in main.actions()}


def test_data_tools_card_triggers_its_action(nav, monkeypatch) -> None:
    """卡片点击＝对应 QAction.trigger（处理器链/准入语义不变）。

    导出卡点击走真实 `_on_export_clicked` → ClusterExportDialog（模态）——
    基类 QDialog.exec 打桩成立即返回，点击链路完整但不阻塞。
    """
    from PySide6.QtWidgets import QDialog

    window = nav.window
    cards = {card.text(): card for card in window.findChildren(QPushButton, "ActionCard")}
    export_card = cards[text.ACTION_EXPORT_DATA]
    assert export_card.toolTip()  # 描述进 tooltip（卡片面＝图标＋动作名）
    monkeypatch.setattr(
        QDialog, "exec", lambda self: QDialog.DialogCode.Rejected,
    )
    export_card.click()  # 不抛出不阻塞即通过（exec 被桩化）


def test_data_tools_groups_layout_and_danger_banner(nav) -> None:
    """阶段 2 §4-C 分组几何：每组两卡同排等宽；维护组上方 danger Banner。"""
    window = nav.window
    window._nav_list.setCurrentRow(4)  # 隐藏页布局不激活——先切页再量几何
    page = window._pages.widget(4)
    assert page.isVisible()
    cards = {
        card.description(): card
        for card in page.findChildren(QCommandLinkButton, "ActionCard")
    }
    assert len(cards) == 4
    general = (
        cards[text.DATA_TOOLS_EXPORT_DESC],
        cards[text.DATA_TOOLS_DUPLICATES_DESC],
    )
    maintenance = (
        cards[text.DATA_TOOLS_REANALYZE_DESC],
        cards[text.DATA_TOOLS_DELETE_PERSON_DESC],
    )
    # 同组同排、组内等宽；两组不同排。
    for group in (general, maintenance):
        assert group[0].y() == group[1].y()
        assert abs(group[0].width() - group[1].width()) <= 2
    assert general[0].y() != maintenance[0].y()
    # 维护组上方 danger Banner：severity=danger、文本＝维护提示。
    banners = page.findChildren(QFrame, BANNER_OBJECT_NAME)
    assert len(banners) == 1
    banner = banners[0]
    assert banner.property(SEVERITY_PROPERTY) == "danger"
    assert general[0].y() < banner.y() < maintenance[0].y()
    assert any(
        label.text() == text.DATA_TOOLS_MAINTENANCE_WARNING
        for label in banner.findChildren(QLabel)
    )


def test_data_tool_cards_sync_enabled_and_tooltip_with_action(nav) -> None:
    """阶段 2 §4-C：卡片 enabled/tooltip 随 QAction.changed 同步。

    初始化即同步（描述即 tooltip 兜底）；动作置灰 → 卡片置灰；动作获得
    tooltip → 卡片 tooltip 变为「描述＋原因」组合。
    """
    window = nav.window
    cards = {
        card.description(): card
        for card in window.findChildren(QCommandLinkButton, "ActionCard")
    }
    card = cards[text.DATA_TOOLS_EXPORT_DESC]
    assert card.isEnabled()  # 初始化同步
    # 初始化同步：tooltip＝描述（无动作 tooltip 时回落为动作文本）。
    assert card.toolTip() == text.DATA_TOOLS_CARD_TOOLTIP.format(
        description=text.DATA_TOOLS_EXPORT_DESC,
        tooltip=window._export_action.toolTip(),
    )
    window._export_action.setToolTip("测试原因")
    assert card.toolTip() == text.DATA_TOOLS_CARD_TOOLTIP.format(
        description=text.DATA_TOOLS_EXPORT_DESC, tooltip="测试原因",
    )
    window._export_action.setEnabled(False)
    assert not card.isEnabled()
    window._export_action.setEnabled(True)
    assert card.isEnabled()


# 任务书 §3：扫描（登记+特征）不再要求名单——空库主 CTA 指向扫描；
# 无缺特征、无待审、无归档根时走归档链（设置）。
@pytest.mark.parametrize("status, expected_label, expected_primary", [
    (EMPTY, text.OVERVIEW_PRIMARY_SCAN, "scan"),
    (replace(EMPTY, has_persons=True), text.OVERVIEW_PRIMARY_SCAN, "scan"),
    (replace(EMPTY, has_photos=True), text.OVERVIEW_PRIMARY_SETTINGS, "settings"),
    (replace(READY, pending_match_count=0), text.OVERVIEW_PRIMARY_REVIEW, "review"),
    (replace(READY, pending_match_count=0, pending_review_count=0),
     text.OVERVIEW_PRIMARY_ARCHIVE, "archive"),
])
def test_overview_primary_cta_tracks_the_five_states(
    nav, status, expected_label, expected_primary,
) -> None:
    nav.state.value = status
    nav.window._refresh_workspace_state()
    button = nav.window._overview_page._primary_button
    # Owner 2026-10-30：概览页 CTA 不再显示（按钮对象保留承载引导态数据）；
    # 文本/模型/启用语义仍逐态跟踪。
    assert not button.isVisible()
    assert button.text() == expected_label
    assert nav.window._overview_page._model.primary == expected_primary
    assert button.isEnabled()


def test_overview_cta_routes_through_the_real_scan_picker(nav, monkeypatch) -> None:
    # 空库主 CTA = 扫描（任务书 §3）——文件夹选择器入口。
    picker = Mock(return_value="")
    monkeypatch.setattr(module.QFileDialog, "getExistingDirectory", picker)
    nav.window._overview_page._primary_button.click()
    picker.assert_called_once()
    assert not nav.window._task_coordinator.is_busy


def test_people_page_import_button_routes_through_the_real_file_picker(
    nav, monkeypatch,
) -> None:
    """Owner 2026-10-30：导入人员入口移入人员与分组页——按钮经
    import_requested → _import_action → 既有文件选择链（准入语义不变）。"""
    picker = Mock(return_value=("", ""))
    monkeypatch.setattr(module.QFileDialog, "getOpenFileName", picker)
    page = nav.window._people_admin_page
    assert page._import_button.text() == text.ACTION_IMPORT_PEOPLE
    page._import_button.click()
    picker.assert_called_once()
    assert not nav.window._task_coordinator.is_busy


def test_navigation_switches_between_the_five_pages(nav) -> None:
    """导航调序（Owner 2026-10-30）：行 1＝人员与分组、行 2＝照片库；
    页面栈索引不变（人员页仍在栈位 2、照片库在栈位 1）。"""
    window = nav.window
    assert window._pages.currentIndex() == 0  # 概览是首页
    window._nav_list.setCurrentRow(1)
    assert window._pages.currentIndex() == 2  # 人员与分组（阶段 B 新页）
    window._nav_list.setCurrentRow(2)
    assert window._pages.currentIndex() == 1  # 照片库
    window._nav_list.setCurrentRow(3)
    assert window._pages.currentIndex() == 3  # 数据处理中心（2.9.16 替代审核中心）
    window._nav_list.setCurrentRow(4)
    assert window._pages.currentIndex() == 4  # 数据工具
    window._nav_list.setCurrentRow(0)
    assert window._pages.currentIndex() == 0


def test_navigation_delegate_clears_only_native_item_focus(monkeypatch) -> None:
    delegate = _NavigationItemDelegate()
    option = QStyleOptionViewItem()
    option.state = (
        QStyle.StateFlag.State_Enabled
        | QStyle.StateFlag.State_Selected
        | QStyle.StateFlag.State_HasFocus
    )
    parent_paint = Mock()
    monkeypatch.setattr(QStyledItemDelegate, "paint", parent_paint)

    delegate.paint(None, option, Mock())

    forwarded = parent_paint.call_args.args[1]
    assert not forwarded.state & QStyle.StateFlag.State_HasFocus
    assert forwarded.state & QStyle.StateFlag.State_Selected
    assert option.state & QStyle.StateFlag.State_HasFocus  # caller copy untouched


def test_navigation_supports_keyboard_focus_and_arrow_selection(nav, qtbot) -> None:
    window = nav.window
    assert window._nav_list.focusPolicy() == Qt.FocusPolicy.StrongFocus
    window._nav_list.setFocus()

    qtbot.keyClick(window._nav_list, Qt.Key.Key_Down)

    assert window._nav_list.currentRow() == 1
    assert window._pages.currentIndex() == 2


def test_longest_navigation_label_fits_rail_content_width(nav) -> None:
    window = nav.window
    metrics = QFontMetrics(window._nav_list.font())
    required = (
        metrics.horizontalAdvance(text.NAV_DATA_PROCESSING)
        + window._nav_list.iconSize().width()
        + 48  # 图标间距、QSS padding/margin 与选中左缘
    )
    assert required <= window._nav_list.width()


def test_review_next_step_routes_to_data_processing_center(nav) -> None:
    """Owner 2026-11-22（迁移主线·阶段 2）：「review」下一步直达数据处理
    中心（聚类与终审所在页，导航行 3）。"""
    window = nav.window

    window._show_data_processing()

    assert window._nav_list.currentRow() == 3
    assert window._pages.currentIndex() == 3


def test_main_window_keeps_requested_1200px_width(nav, qtbot) -> None:
    window = nav.window
    window.resize(1200, 800)
    qtbot.wait(50)

    assert window.width() == 1200
    assert window.height() == 800


def test_data_processing_nav_switches_to_persistent_page(nav) -> None:
    """2.9.16：数据处理中心是常驻页面，高亮驻留、进入即刷新簇树。"""
    window = nav.window
    refresh = Mock(wraps=window._data_processing_page.refresh)
    window._data_processing_page.refresh = refresh  # type: ignore[method-assign]
    window._nav_list.setCurrentRow(3)
    assert window._pages.currentIndex() == 3
    assert window._nav_list.currentRow() == 3  # 页面行高亮驻留（不再回弹）
    assert window._data_processing_page.isVisible()
    refresh.assert_called_once()


def _seed_confirmed_generation(context) -> None:
    """Seed one clustering generation with one human-confirmed cluster."""
    from datetime import datetime

    from photo_archiver.domain import (
        FaceBox, FaceCluster, FaceClusterMember, FaceClusterRun,
        FaceEmbedding, FaceObservation, Photo, PhotoPath, RecognitionRun,
        RunPhotoSnapshot,
    )
    from photo_archiver.domain.entities import Person
    from photo_archiver.domain.entities.cluster_assignment import (
        ASSIGNMENT_SOURCE_MANUAL, ClusterPersonAssignment,
    )

    repositories = context.repositories
    run = RecognitionRun(parameters={})
    repositories.recognition_runs.add_run(run)
    person = Person(name="张三", roster_order=1)
    repositories.people.add(person)
    photo_id = uuid4()
    # run_photos.photo_id 有 photos 外键——先落照片实体（SQLite 真库约束）。
    photo = Photo(path=PhotoPath("photos/a.jpg"), folder_id=None,
                  original_name="a.jpg")
    photo.id = photo_id
    repositories.photos.add(photo)
    repositories.recognition_runs.add_run_photos(run.id, [
        RunPhotoSnapshot(run.id, photo_id, "photos/a.jpg", datetime(2026, 1, 1)),
    ])
    observation = FaceObservation(
        run_id=run.id, photo_id=photo_id, face_index=0, photo_face_count=1,
        det_score=0.9, box=FaceBox(0, 0, 10, 10),
        embedding=FaceEmbedding((1.0, 0.0)), scope_verdict="in_selected_scope",
    )
    repositories.face_observations.add_many([observation])
    cluster_run = FaceClusterRun(recognition_run_id=run.id, algorithm_version="v1")
    repositories.face_clusters.add_cluster_run(cluster_run)
    cluster = FaceCluster(
        cluster_run_id=cluster_run.id, run_id=run.id, ordinal=3,
        member_count=1, sort_key="k3", first_captured_at=datetime(2026, 1, 1),
    )
    repositories.face_clusters.add_clusters([cluster])
    repositories.face_clusters.add_members([
        FaceClusterMember(cluster_id=cluster.id, observation_id=observation.id,
                          confidence=0.9),
    ])
    repositories.cluster_assignments.add_assignments([
        ClusterPersonAssignment(
            cluster_id=cluster.id, person_id=person.id,
            status="confirmed", source=ASSIGNMENT_SOURCE_MANUAL,
        ),
    ])


def test_data_processing_nav_renders_confirmed_cluster_over_real_controller(nav):
    """回归（2.9.16 实机"无法正常打开"）：导航切换不得被页面刷新异常阻断。

    根因＝_run_label 误用 RecognitionRun 的 face_count（FaceClusterRun 是
    member_count）——进入页面即 AttributeError，setCurrentIndex 被拦，导航
    高亮与可见页面失配。本测试用真实控制器 + 真实仓储播种一条已终审代际，
    断言两级浏览全链：默认分组卡视图（1 张卡）→ 点卡进组内缩略图墙
    （1 张照片）→ 返回分组。
    """
    window = nav.window
    _seed_confirmed_generation(window._context)
    window._nav_list.setCurrentRow(3)
    assert window._pages.currentIndex() == 3  # 切页不被刷新失败拦截
    assert window._nav_list.currentRow() == 3
    page = window._data_processing_page
    assert page._views.currentIndex() == 0  # 默认分组视图（不展示照片）
    assert page._group_list.count() == 1
    assert page._wall_model.rowCount() == 0

    page._on_group_clicked(page._group_list.item(0))
    assert page._views.currentIndex() == 1  # 组内缩略图墙
    assert page._wall_model.rowCount() == 1

    page._back_button.click()
    assert page._views.currentIndex() == 0


def test_settings_nav_opens_dialog_and_snaps_back(nav, monkeypatch) -> None:
    exec_mock = Mock(return_value=1)
    monkeypatch.setattr(
        module, "SettingsDialog", lambda *args: SimpleNamespace(exec=exec_mock),
    )
    window = nav.window
    window._nav_list.setCurrentRow(5)
    exec_mock.assert_called_once()
    assert window._pages.currentIndex() == 0
    assert window._nav_list.currentRow() == 0
    nav.query.assert_called_with(nav.root)  # 对话框返回后刷新快照


def test_task_panel_is_quiet_when_idle_and_expands_for_work(nav) -> None:
    window = nav.window
    cancel_button = window.findChild(QToolButton, "CancelTask")
    assert cancel_button is not None
    for row in (0, 1, 2, 3, 4, 0):  # 设置行是触发式导航项
        window._nav_list.setCurrentRow(row)
        assert window._status.isVisible()
        assert not window._progress.isVisible()
        assert not cancel_button.isVisible()
        assert cancel_button.defaultAction() is window._cancel_action

    reservation = window._task_coordinator.reserve("扫描")
    assert window._progress.isVisible()
    assert cancel_button.isVisible()
    window._task_coordinator.release(reservation)
    assert not window._progress.isVisible()
    assert not cancel_button.isVisible()


def test_busy_disables_data_tools_and_overview_cta_then_restores(nav) -> None:
    window = nav.window
    reservation = window._task_coordinator.reserve("扫描")
    window._on_task_state_changed()
    assert all(not action.isEnabled() for action in window._conflicting_actions)
    assert not window._export_action.isEnabled()
    assert window._export_action.toolTip() == text.STATUS_TASK_BUSY.format(label="扫描")
    assert not window._overview_page._primary_button.isEnabled()
    window._task_coordinator.release(reservation)
    window._on_task_state_changed()
    assert window._export_action.isEnabled()
    assert window._overview_page._primary_button.isEnabled()


def test_nav_entries_carry_the_six_labels(nav) -> None:
    window = nav.window
    labels = [window._nav_list.item(row).text() for row in range(window._nav_list.count())]
    # Owner 2026-10-30：照片库/人员与分组位置调换；2.9.16 行 3＝数据处理中心。
    assert labels == [
        text.NAV_OVERVIEW, text.NAV_PEOPLE, text.NAV_PHOTO_LIBRARY,
        text.NAV_DATA_PROCESSING, text.NAV_DATA_TOOLS, text.NAV_SETTINGS,
    ]

