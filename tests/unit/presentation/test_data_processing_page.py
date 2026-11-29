"""DataProcessingPage 测试 — 聚类与终审工作台 + 两级浏览.

Owner 2026-11-22（聚类与终审迁移主线·阶段 2）：聚类卡自人员页迁入本页——
特征数据下拉 + 人员名单口径下拉 + 运行/查看结果/记录清理；簇导出职责并入
数据工具（本页无导出按钮）。两级浏览语义不变（分组卡 → 组内缩略图墙 →
高清详情）。阶段 3：浏览口径升级为当前代际**全部簇**+指派状态标注，墙面
数据源改为簇成员明细。
"""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from photo_archiver.application.dtos.cluster_results import (
    ClusterCardView,
    ClusterDetailView,
    ClusterMemberDetail,
)
from photo_archiver.domain import FaceClusterRun, Photo, PhotoPath
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.views.data_processing_page import DataProcessingPage


def _card(ordinal, person, photo_count, *, cluster_status="pending", assignment_status="confirmed"):
    return ClusterCardView(
        cluster_id=uuid4(), ordinal=ordinal,
        cluster_status=cluster_status, assignment_status=assignment_status,
        person_id=uuid4() if person else None,
        photo_count=photo_count, person_name=person,
    )


def _detail(card: ClusterCardView, photo_count: int) -> ClusterDetailView:
    """成员明细替身：N 张照片（每张一脸），路径+脸序确定性排序。"""
    members = tuple(
        ClusterMemberDetail(
            observation_id=uuid4(), cluster_id=card.cluster_id,
            photo_id=photo_id, photo_path=f"D:/lib/IMG_{ordinal:02d}_{i}.jpg",
            face_index=0, det_score=0.9, confidence=0.9,
        )
        for i, (ordinal, photo_id) in enumerate(
            [(card.ordinal, uuid4()) for _ in range(photo_count)],
        )
    )
    return ClusterDetailView(
        cluster_id=card.cluster_id, ordinal=card.ordinal,
        status=card.cluster_status, member_count=photo_count,
        first_captured_at=None, members=members, photo_count=photo_count,
    )


def _entity(photo_id, name):
    """A real Photo entity so the wall gets display names + thumbnail paths."""
    photo = Photo(path=PhotoPath(f"photos/{name}"), folder_id=None, original_name=name)
    photo.id = photo_id
    return photo


@pytest.fixture
def controller():
    double = Mock()
    double.list_runs.return_value = []
    double.list_cluster_cards.return_value = []
    double.cluster_members.return_value = None
    double.list_recognition_runs.return_value = []
    double.list_roster_batches.return_value = []
    double.has_cluster_generations.return_value = False
    double.photo_for.side_effect = lambda photo_id: None
    double.photos_for.side_effect = lambda photo_ids: [
        photo
        for photo_id in photo_ids
        if (photo := double.photo_for(photo_id)) is not None
    ]
    return double


@pytest.fixture
def photo_services():
    double = Mock()
    double.status_badges.return_value = {}
    return double


@pytest.fixture
def page(qtbot, controller, photo_services):
    widget = DataProcessingPage(controller, photo_services)
    qtbot.addWidget(widget)
    widget.show()
    return widget


def _run_stub(created_at, face_count=10):
    return Mock(id=uuid4(), created_at=created_at, status="completed",
                face_count=face_count)


# ---- 两级浏览（语义不变） ----

def test_empty_generation_shows_in_page_guidance_without_jump(page, controller):
    """空代际 → 页内空态引导（无外跳按钮——聚类卡就在本页）。"""
    controller.list_runs.return_value = []
    page.refresh()

    assert page._views.currentIndex() == 2  # 全局空态
    assert page._group_list.count() == 0
    assert page._wall_model.rowCount() == 0  # 不展示照片
    assert page._empty_state.action_button is None


def test_initial_view_shows_groups_only_without_any_photos(page, controller):
    """进入页面只展示分组卡（Owner 二轮裁决），墙面零照片。"""
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_cluster_cards.return_value = [
        _card(3, "张三", 2), _card(5, None, 1),
    ]
    page.refresh()

    assert page._views.currentIndex() == 0  # 分组视图
    assert page._group_list.count() == 2
    assert page._wall_model.rowCount() == 0
    card = page._group_list.item(0)
    assert "簇04" in card.text() and "张三" in card.text() and "2 张照片" in card.text()  # ordinal 3 → 1 基显示
    assert text.DATA_CENTER_CARD_STATUS_CONFIRMED in card.text()


def test_unapproved_clusters_are_visible_with_status_labels(page, controller):
    """Owner 2026-11-22（阶段 3）：全部簇可见——终审前簇同样入列并携带
    状态标注（机器结论仅展示，不改变终审确认门）。"""
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_cluster_cards.return_value = [
        _card(0, "甲", 1, assignment_status="confirmed"),
        _card(1, "乙", 2, assignment_status="auto_confirmed"),
        _card(2, "丙", 3, assignment_status="suggested"),
        _card(3, None, 1, assignment_status=None),
    ]
    page.refresh()

    texts = [page._group_list.item(i).text() for i in range(4)]
    assert text.DATA_CENTER_CARD_STATUS_CONFIRMED in texts[0]
    assert text.DATA_CENTER_CARD_STATUS_AUTO_CONFIRMED in texts[1]
    assert text.DATA_CENTER_CARD_STATUS_SUGGESTED in texts[2]
    assert text.DATA_CENTER_CARD_STATUS_UNMATCHED in texts[3]


def test_ignored_and_unknown_cluster_status_take_precedence(page, controller):
    """人工簇标记（ignored/unknown）优先于指派状态展示。"""
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_cluster_cards.return_value = [
        _card(0, "甲", 1, cluster_status="ignored", assignment_status="confirmed"),
        _card(1, "乙", 1, cluster_status="unknown", assignment_status="suggested"),
    ]
    page.refresh()

    texts = [page._group_list.item(i).text() for i in range(2)]
    assert text.DATA_CENTER_CARD_STATUS_IGNORED in texts[0]
    assert text.DATA_CENTER_CARD_STATUS_UNKNOWN in texts[1]


def test_click_group_opens_thumbnail_wall(page, controller, photo_services):
    """点分组卡 → 组内缩略图墙：逐张取实体/角标/缩略图，标题带组名。"""
    run_id = uuid4()
    controller.list_runs.return_value = [Mock(id=run_id)]
    cluster = _card(3, "张三", 2)
    controller.list_cluster_cards.return_value = [cluster]
    detail = _detail(cluster, 2)
    controller.cluster_members.return_value = detail
    entities = [_entity(m.photo_id, f"IMG_{i}.jpg") for i, m in enumerate(detail.members)]
    controller.photo_for.side_effect = lambda photo_id: next(
        (e for e in entities if e.id == photo_id), None,
    )
    page.refresh()

    page._group_list.item(0).setSelected(True)
    assert page._group_list.focusPolicy() == Qt.FocusPolicy.StrongFocus
    page._group_list.itemActivated.emit(page._group_list.item(0))

    assert page._views.currentIndex() == 1  # 照片视图
    assert page._wall_model.rowCount() == 2
    assert "簇04" in page._cluster_title.text() and "2 张照片" in page._cluster_title.text()  # ordinal 3 → 1 基显示
    assert photo_services.status_badges.call_count == 1
    assert photo_services.load_thumbnail.call_count == 2
    assert controller.photos_for.call_count == 1  # 组内实体批量解析，不逐张查库
    controller.cluster_members.assert_called_with(run_id, cluster.cluster_id)


def test_group_double_activation_does_not_reload_after_click(page, controller, photo_services):
    controller.list_runs.return_value = [Mock(id=uuid4())]
    cluster = _card(3, "张三", 1)
    controller.list_cluster_cards.return_value = [cluster]
    detail = _detail(cluster, 1)
    controller.cluster_members.return_value = detail
    controller.photo_for.side_effect = lambda photo_id: next(
        (_entity(m.photo_id, "one.jpg") for m in detail.members if m.photo_id == photo_id),
        None,
    )
    page.refresh()
    item = page._group_list.item(0)

    page._group_list.itemClicked.emit(item)
    page._group_list.itemActivated.emit(item)

    assert page._views.currentIndex() == 1
    assert photo_services.status_badges.call_count == 1


def test_click_group_with_unresolvable_photos_falls_back_to_empty(page, controller):
    """实体全部缺失（登记被删）→ 该簇空态，绝不空墙崩溃。"""
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_cluster_cards.return_value = [_card(0, "李四", 2)]
    page.refresh()

    page._on_group_clicked(page._group_list.item(0))

    assert page._views.currentIndex() == 1
    assert page._wall_stack.currentIndex() == 1  # 该簇空态卡


def test_back_button_returns_to_groups(page, controller):
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_cluster_cards.return_value = [_card(0, "李四", 1)]
    page.refresh()
    page._on_group_clicked(page._group_list.item(0))
    assert page._views.currentIndex() == 1

    page._back_button.click()

    assert page._views.currentIndex() == 0


def test_photo_double_click_opens_detail_dialog(page, controller, monkeypatch):
    """点缩略图 → PhotoDetailDialog（badge/缩略图路径透传）。"""
    controller.list_runs.return_value = [Mock(id=uuid4())]
    cluster = _card(0, "王五", 1)
    controller.list_cluster_cards.return_value = [cluster]
    detail = _detail(cluster, 1)
    controller.cluster_members.return_value = detail
    entity = _entity(detail.members[0].photo_id, "IMG_00.jpg")
    controller.photo_for.side_effect = lambda photo_id: entity
    page.refresh()
    page._on_group_clicked(page._group_list.item(0))

    opened = {}
    fake_dialog = Mock()
    monkeypatch.setattr(
        "photo_archiver.presentation.views.photo_detail_dialog.PhotoDetailDialog",
        lambda photo, badge=None, thumbnail_path=None, parent=None: opened.update(
            photo=photo, badge=badge, thumbnail_path=thumbnail_path,
        ) or fake_dialog,
    )
    index = page._wall_model.index(0, 0)
    page._wall.activated.emit(index)

    assert opened["photo"] is entity
    assert fake_dialog.exec.call_count == 1


def test_run_combo_requery_defaults_to_newest(page, controller):
    newest, older = Mock(id=uuid4()), Mock(id=uuid4())
    controller.list_runs.return_value = [newest, older]  # newest first
    controller.list_cluster_cards.return_value = [_card(0, "甲", 1)]
    page.refresh()

    assert page._run_combo.count() == 2
    assert page._run_combo.currentData() == newest.id
    controller.list_cluster_cards.assert_called_with(newest.id)
    page._run_combo.setCurrentIndex(1)
    controller.list_cluster_cards.assert_called_with(older.id)


def test_refresh_reloads_generations_after_initial_empty_placeholder(page, controller):
    run = Mock(id=uuid4())
    page.refresh()
    assert page._run_combo.currentData() is None

    controller.list_runs.return_value = [run]
    controller.list_cluster_cards.return_value = [_card(1, "甲", 1)]
    page.refresh()

    assert page._run_combo.count() == 1
    assert page._run_combo.currentData() == run.id
    assert page._views.currentIndex() == 0
    assert controller.list_runs.call_count == 2


def test_refresh_preserves_existing_generation_selection(page, controller):
    newest, older = Mock(id=uuid4()), Mock(id=uuid4())
    controller.list_runs.return_value = [newest, older]
    controller.list_cluster_cards.return_value = [_card(1, "甲", 1)]
    page.refresh()
    page._run_combo.setCurrentIndex(1)

    page.refresh()

    assert page._run_combo.currentData() == older.id
    controller.list_cluster_cards.assert_called_with(older.id)


def test_read_failure_has_inline_retry_and_recovers(page, controller):
    controller.list_runs.side_effect = RuntimeError("database offline")

    page.refresh()

    assert page._views.currentIndex() == 3
    assert "database offline" in page._error_state._detail_label.text()
    page.set_busy(True)
    assert not page._error_state.action_button.isEnabled()
    page.set_busy(False)
    assert page._error_state.action_button.isEnabled()

    run = Mock(id=uuid4())
    controller.list_runs.side_effect = None
    controller.list_runs.return_value = [run]
    controller.list_cluster_cards.return_value = [_card(1, "甲", 1)]
    page._error_state.action_button.click()

    assert page._views.currentIndex() == 0
    assert page._run_combo.currentData() == run.id


def test_group_title_counts_resolved_photos_when_entities_are_missing(page, controller):
    controller.list_runs.return_value = [Mock(id=uuid4())]
    cluster = _card(2, "甲", 2)
    controller.list_cluster_cards.return_value = [cluster]
    detail = _detail(cluster, 2)
    controller.cluster_members.return_value = detail
    entity = _entity(detail.members[0].photo_id, "only.jpg")
    controller.photo_for.side_effect = lambda photo_id: (
        entity if photo_id == entity.id else None
    )
    page.refresh()

    page._on_group_clicked(page._group_list.item(0))

    assert page._wall_model.rowCount() == 1
    assert "1 张照片" in page._cluster_title.text()
    assert "2 张照片" not in page._cluster_title.text()


# ---- 人脸聚类卡（Owner 2026-11-22 迁移主线·阶段 2） ----

def test_feature_run_combo_lists_runs_and_keeps_selection(page, controller):
    """特征数据下拉：最新在前，标签含状态与脸数；刷新按 id 保持选择。"""
    newer = _run_stub(datetime(2026, 1, 2, 10, 0), face_count=20)
    older = _run_stub(datetime(2026, 1, 1, 9, 0), face_count=5)
    controller.list_recognition_runs.return_value = [newer, older]

    page.refresh_clustering()
    assert page._cluster_run_combo.count() == 2
    assert page.selected_recognition_run_id() == newer.id
    assert "已完成" in page._cluster_run_combo.currentText()
    assert "20 张脸" in page._cluster_run_combo.currentText()

    page._cluster_run_combo.setCurrentIndex(1)
    page.refresh_clustering()
    assert page.selected_recognition_run_id() == older.id


def test_roster_combo_lists_all_roster_and_batches(page, controller):
    """人员名单下拉：「全部名单」(None) + 各导入批次（D10 标签口径）。"""
    batch = Mock(id=uuid4(), file_name="名单A.xlsx",
                 created_at=datetime(2026, 1, 1, 8, 0), status="confirmed")
    controller.list_roster_batches.return_value = [
        SimpleNamespace(batch=batch, person_count=7),
    ]

    page.refresh_clustering()
    assert page._roster_combo.count() == 2
    assert page._roster_combo.itemText(0) == text.DATA_CENTER_ROSTER_ALL
    assert page.selected_roster_batch_id() is None  # 默认全部名单
    page._roster_combo.setCurrentIndex(1)
    assert page.selected_roster_batch_id() == batch.id
    assert "名单A.xlsx" in page._roster_combo.itemText(1)
    assert "7 人" in page._roster_combo.itemText(1)

    # 批次消失（删除后重读）→ 回落「全部名单」。
    controller.list_roster_batches.return_value = []
    page.refresh_clustering()
    assert page.selected_roster_batch_id() is None


def test_clustering_card_availability_follows_selection_and_busy(page, controller):
    """运行键＝有特征数据且不忙；终审键＝**浏览区选中代际存在**且不忙
    （2.9.26 门控拆分：复核上下文＝代际选择，与新建聚类区无关——Owner
    2026-11-23 交互审计：对话框内生成建议为写入操作，忙时须门控）；
    删除键＝有运行且服务注入且不忙。"""
    controller.list_recognition_runs.return_value = [_run_stub(datetime(2026, 1, 1))]

    page.refresh_clustering()
    assert page._cluster_run_button.isEnabled()
    assert not page._cluster_results_button.isEnabled()  # 无代际
    assert not page._delete_run_record_button.isEnabled()  # 服务未注入

    generation = _generation_stub()
    controller.list_runs.return_value = [generation]
    page.refresh()
    assert page._cluster_results_button.isEnabled()  # 选中代际存在

    page.set_busy(True)
    assert not page._cluster_run_button.isEnabled()
    assert not page._cluster_results_button.isEnabled()  # 忙时门控
    page.set_busy(False)
    assert page._cluster_run_button.isEnabled()
    assert page._cluster_results_button.isEnabled()


def _generation_stub(parameters=None, created_at=None):
    """聚类代际替身：id/时间/统计齐全，parameters 默认空快照。"""
    stub = Mock(
        id=uuid4(), created_at=created_at or datetime(2026, 1, 1),
        status="completed", member_count=1,
    )
    stub.parameters = parameters if parameters is not None else {}
    return stub


def test_page_title_unified_with_nav_and_two_sections(page):
    """验收 1/2：标题＝识别与复核（与导航一致）；新建聚类/浏览与复核结果
    两分区标题可辨。"""
    assert text.DATA_CENTER_TITLE == "识别与复核"
    section_titles = {label.text() for label in page.findChildren(QLabel)}
    assert text.DATA_CENTER_SECTION_NEW in section_titles
    assert text.DATA_CENTER_SECTION_REVIEW in section_titles
    # 三范围说明在位：特征数据（识别批次）/人员名单范围/聚类代际。
    assert text.CLUSTER_PAGE_RUN_LABEL == "特征数据（识别批次）"
    assert text.DATA_CENTER_ROSTER_LABEL == "人员名单范围"
    assert text.DATA_CENTER_RUN_LABEL == "聚类代际"


def test_selected_generation_returns_full_context_object(page, controller):
    """验收 3 上下文权威：页面可取得选中代际完整 FaceClusterRun（id/识别
    运行锚点/参数快照）。"""
    generation = FaceClusterRun(
        recognition_run_id=uuid4(), algorithm_version="v1",
        parameters={"roster_batch_id": None},
    )
    controller.list_runs.return_value = [generation]
    controller.list_cluster_cards.return_value = [_card(0, "甲", 1)]
    page.refresh()

    selected = page.selected_generation()
    assert selected is generation
    assert selected.recognition_run_id == generation.recognition_run_id
    assert selected.parameters["roster_batch_id"] is None
    assert page._cluster_results_button.isEnabled()


def test_generation_deleted_falls_back_to_latest(page, controller):
    """验收 8：当前代际被删除 → 刷新回退到最新可用代际（不留空选择）。"""
    newest, older = _generation_stub(), _generation_stub()
    controller.list_runs.return_value = [newest, older]
    controller.list_cluster_cards.return_value = [_card(1, "甲", 1)]
    page.refresh()
    page._run_combo.setCurrentIndex(1)  # 选中 older

    controller.list_runs.return_value = [newest]  # older 已删除
    page.refresh()

    assert page._run_combo.currentData() == newest.id  # 回退最新
    assert page.selected_generation() is newest


def test_refresh_prefers_new_generation_after_clustering(page, controller):
    """2.9.26：聚类终态传入新代际 id → 优先选中；手动刷新保留当前选择。"""
    old_gen = _generation_stub()
    controller.list_runs.return_value = [old_gen]
    controller.list_cluster_cards.return_value = [_card(1, "甲", 1)]
    page.refresh()

    new_gen = _generation_stub()
    controller.list_runs.return_value = [new_gen, old_gen]
    page.refresh(preferred_generation_id=new_gen.id)
    assert page._run_combo.currentData() == new_gen.id

    page.refresh()  # 手动刷新：保留当前选择
    assert page._run_combo.currentData() == new_gen.id


def test_generation_roster_snapshot_covers_the_four_states(page, controller):
    """验收 4/5/6 名单快照四态表：None＝全部名单 / 有效批次＝该批次 /
    键缺失与批次已删＝要求显式选择（绝不静默回落全部名单）。"""
    from photo_archiver.presentation.roster_snapshot import RosterSnapshotState

    batch_id = uuid4()
    controller.list_roster_batches.return_value = [
        SimpleNamespace(batch=Mock(
            id=batch_id, file_name="名单A.xlsx",
            created_at=datetime(2026, 1, 1, 8, 0), status="confirmed",
        ), person_count=7),
    ]
    cases = [
        (FaceClusterRun(recognition_run_id=uuid4(), algorithm_version="v1",
                        parameters={"roster_batch_id": None}),
         RosterSnapshotState.ALL, None),
        (FaceClusterRun(recognition_run_id=uuid4(), algorithm_version="v1",
                        parameters={"roster_batch_id": str(batch_id)}),
         RosterSnapshotState.BATCH, batch_id),
        (FaceClusterRun(recognition_run_id=uuid4(), algorithm_version="v1"),
         RosterSnapshotState.REQUIRES_SELECTION, None),
        (FaceClusterRun(recognition_run_id=uuid4(), algorithm_version="v1",
                        parameters={"roster_batch_id": str(uuid4())}),
         RosterSnapshotState.REQUIRES_SELECTION, None),
        (FaceClusterRun(recognition_run_id=uuid4(), algorithm_version="v1",
                        parameters={"roster_batch_id": "not-a-uuid"}),
         RosterSnapshotState.REQUIRES_SELECTION, None),
    ]
    for generation, expected_state, expected_batch in cases:
        controller.list_runs.return_value = [generation]
        controller.list_cluster_cards.return_value = []
        page.refresh()
        snapshot = page.selected_generation_roster_snapshot()
        assert snapshot.state is expected_state, generation.parameters
        assert snapshot.batch_id == expected_batch
        if expected_state is RosterSnapshotState.BATCH:
            assert "名单A.xlsx" in snapshot.batch_label
        if expected_state is RosterSnapshotState.REQUIRES_SELECTION:
            assert snapshot.hint  # 明确提示（缺失/已删/无效）


def test_no_feature_runs_disables_run_button_with_hint(page, controller):
    page.refresh_clustering()

    assert not page._cluster_run_button.isEnabled()
    assert text.CLUSTER_PAGE_NO_RUNS in page._cluster_hint.text()


def test_signals_reach_window(page):
    """页面只发请求信号——窗口槽接线契约（运行/查看结果/记录变更）。"""
    received = {"run": 0, "results": 0, "records": 0}
    page.cluster_run_requested.connect(lambda: received.__setitem__("run", 1))
    page.cluster_results_requested.connect(lambda: received.__setitem__("results", 1))
    page.run_records_changed.connect(lambda: received.__setitem__("records", 1))

    # 禁用按钮不派发 clicked——先置可用再点（信号语义本身由窗口层准入）。
    page._cluster_run_button.setEnabled(True)
    page._cluster_run_button.click()
    page._cluster_results_button.setEnabled(True)
    page._cluster_results_button.click()
    page.run_records_changed.emit()

    assert received == {"run": 1, "results": 1, "records": 1}


def test_delete_run_record_dialog_flow(qtbot, controller, monkeypatch):
    """记录清理：弹窗确认 → 页面重读 + run_records_changed + 摘要可读。"""
    controller.list_recognition_runs.return_value = [_run_stub(datetime(2026, 1, 1))]
    service = Mock()
    widget = DataProcessingPage(controller, None, delete_run_record=service)
    qtbot.addWidget(widget)
    fake_dialog = SimpleNamespace(exec=lambda: 1, last_message=lambda: "已删除运行记录")
    monkeypatch.setattr(
        "photo_archiver.presentation.views.data_processing_page.RunRecordDeletionDialog",
        lambda *a, **k: fake_dialog,
    )
    received = []
    widget.run_records_changed.connect(lambda: received.append(True))

    widget._delete_run_record_button.click()

    assert received == [True]
    assert widget.last_deletion_message() == "已删除运行记录"


def test_delete_run_record_no_service_disabled(page):
    """服务未注入 → 删除键禁用（最小测试上下文不静默无响应）。"""
    assert not page._delete_run_record_button.isEnabled()


def test_constructor_read_failure_degrades_to_error_view(qtbot, controller):
    """Owner 2026-11-23 交互审计 P1：构造期读取失败必须降级到内联错误页，
    绝不逃逸阻断主窗口构建（注释承诺的 _show_error 边界曾缺失）。"""
    controller.list_recognition_runs.side_effect = RuntimeError("startup db offline")
    widget = DataProcessingPage(controller, None)
    qtbot.addWidget(widget)

    assert widget._views.currentIndex() == 3  # 内联错误/重试页
    assert "startup db offline" in widget._error_state._detail_label.text()


# ---- Owner 2026-11-23 交互审计：终审后刷新级联 ----

def test_generation_combo_preserves_selection_with_fresh_uuid_instances(page, controller):
    """代际刷新用值扫描恢复选择——SQLite 每次读取新建 UUID 实例（值相等但非
    同一对象），findData 的 QVariant 比较会失败并重置到最新代际。"""
    from uuid import UUID

    newest_id, older_id = uuid4(), uuid4()
    controller.list_runs.return_value = [
        Mock(id=newest_id, created_at=datetime(2026, 2, 1), status="completed", member_count=3),
        Mock(id=older_id, created_at=datetime(2026, 1, 1), status="completed", member_count=1),
    ]
    page.refresh()
    page._run_combo.setCurrentIndex(1)  # 选旧代际

    # 同一 id 值、全新 UUID 实例（模拟 SQLite 重读的对象重建）。
    controller.list_runs.return_value = [
        Mock(id=UUID(str(newest_id)), created_at=datetime(2026, 2, 1), status="completed", member_count=3),
        Mock(id=UUID(str(older_id)), created_at=datetime(2026, 1, 1), status="completed", member_count=1),
    ]
    page.refresh()

    assert page._run_combo.currentData() == older_id


def test_ignored_photos_get_ignored_badge_on_wall(page, controller, photo_services):
    """该代际被忽略的照片必须在墙面标出（覆盖识别/归档角标，同对话框文案）。"""
    from dataclasses import replace

    run_id = uuid4()
    controller.list_runs.return_value = [Mock(id=run_id)]
    cluster = _card(0, "甲", 1)
    controller.list_cluster_cards.return_value = [cluster]
    detail = _detail(cluster, 1)
    ignored_id = detail.members[0].photo_id
    detail = replace(detail, ignored_photo_ids=(ignored_id,))
    controller.cluster_members.return_value = detail
    controller.photo_for.side_effect = lambda photo_id: _entity(photo_id, "one.jpg")
    photo_services.status_badges.return_value = {ignored_id: "已通过"}
    page.refresh()

    page._on_group_clicked(page._group_list.item(0))

    badges = page._wall_model.data(
        page._wall_model.index(0, 0),
        __import__("photo_archiver.presentation.views.photo_list_model", fromlist=["STATUS_BADGE_ROLE"]).STATUS_BADGE_ROLE,
    )
    assert badges == text.CLUSTER_PAIRING_IGNORED_MARK
