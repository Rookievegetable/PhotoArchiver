"""DataProcessingPage 测试 — 两级浏览：分组卡 → 组内缩略图墙 → 高清详情.

2.9.16 二轮（Owner 2026-11-04）：进入页面只见分组；点击分组进组内缩略图
墙；点击缩略图开高清详情。导出语义不变（当前代际全部簇）。
"""

from datetime import datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from photo_archiver.application.dtos.cluster_results import (
    ApprovedClusterPhoto,
    ApprovedClusterView,
)
from photo_archiver.application.services.cluster_folder_export_service import (
    FolderExportResult,
)
from photo_archiver.domain import Photo, PhotoPath
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.views.data_processing_page import DataProcessingPage


def _cluster(ordinal, person, photo_count):
    photos = tuple(
        ApprovedClusterPhoto(
            photo_id=uuid4(), path=f"D:/lib/IMG_{ordinal:02d}{i}.jpg",
            captured_at=datetime(2026, 1, i + 1),
        )
        for i in range(photo_count)
    )
    return ApprovedClusterView(
        cluster_id=uuid4(), ordinal=ordinal,
        person_id=uuid4() if person else None,
        person_name=person, photos=photos,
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
    double.list_approved_clusters.return_value = []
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


def test_empty_generation_shows_empty_state_and_disables_export(page, controller):
    controller.list_runs.return_value = []
    page.refresh()

    assert page._views.currentIndex() == 2  # 全局空态
    assert page._group_list.count() == 0
    assert page._wall_model.rowCount() == 0  # 不展示照片
    assert not page._export_button.isEnabled()
    assert page._export_button.text() == text.DATA_CENTER_EXPORT_BUTTON
    assert page._empty_state.action_button is not None


def test_empty_state_action_requests_people_page(page):
    requested = []
    page.people_requested.connect(lambda: requested.append(True))

    page._empty_state.action_button.click()

    assert requested == [True]


def test_initial_view_shows_groups_only_without_any_photos(page, controller):
    """进入页面只展示分组卡（Owner 二轮裁决），墙面零照片。"""
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_approved_clusters.return_value = [
        _cluster(3, "张三", 2), _cluster(5, None, 1),
    ]
    page.refresh()

    assert page._views.currentIndex() == 0  # 分组视图
    assert page._group_list.count() == 2
    assert page._wall_model.rowCount() == 0
    card = page._group_list.item(0)
    assert "簇03" in card.text() and "张三" in card.text() and "2 张照片" in card.text()
    assert page._export_button.isEnabled()
    assert page._export_button.text() == text.DATA_CENTER_EXPORT_BUTTON_COUNTED.format(count=3)


def test_click_group_opens_thumbnail_wall(page, controller, photo_services):
    """点分组卡 → 组内缩略图墙：逐张取实体/角标/缩略图，标题带组名。"""
    run_id = uuid4()
    controller.list_runs.return_value = [Mock(id=run_id)]
    cluster = _cluster(3, "张三", 2)
    controller.list_approved_clusters.return_value = [cluster]
    entities = [_entity(p.photo_id, f"IMG_{i}.jpg") for i, p in enumerate(cluster.photos)]
    controller.photo_for.side_effect = lambda photo_id: next(
        (e for e in entities if e.id == photo_id), None,
    )
    page.refresh()

    page._group_list.item(0).setSelected(True)
    assert page._group_list.focusPolicy() == Qt.FocusPolicy.StrongFocus
    page._group_list.itemActivated.emit(page._group_list.item(0))

    assert page._views.currentIndex() == 1  # 照片视图
    assert page._wall_model.rowCount() == 2
    assert "簇03" in page._cluster_title.text() and "2 张照片" in page._cluster_title.text()
    assert photo_services.status_badges.call_count == 1
    assert photo_services.load_thumbnail.call_count == 2
    assert controller.photos_for.call_count == 1  # 组内实体批量解析，不逐张查库


def test_group_double_activation_does_not_reload_after_click(page, controller, photo_services):
    controller.list_runs.return_value = [Mock(id=uuid4())]
    cluster = _cluster(3, "张三", 1)
    controller.list_approved_clusters.return_value = [cluster]
    controller.photo_for.side_effect = lambda photo_id: _entity(photo_id, "one.jpg")
    page.refresh()
    item = page._group_list.item(0)

    page._group_list.itemClicked.emit(item)
    page._group_list.itemActivated.emit(item)

    assert page._views.currentIndex() == 1
    assert photo_services.status_badges.call_count == 1


def test_click_group_with_unresolvable_photos_falls_back_to_empty(page, controller):
    """实体全部缺失（登记被删）→ 该簇空态，绝不空墙崩溃。"""
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_approved_clusters.return_value = [_cluster(0, "李四", 2)]
    page.refresh()

    page._on_group_clicked(page._group_list.item(0))

    assert page._views.currentIndex() == 1
    assert page._wall_stack.currentIndex() == 1  # 该簇空态卡


def test_back_button_returns_to_groups(page, controller):
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_approved_clusters.return_value = [_cluster(0, "李四", 1)]
    page.refresh()
    page._on_group_clicked(page._group_list.item(0))
    assert page._views.currentIndex() == 1

    page._back_button.click()

    assert page._views.currentIndex() == 0


def test_photo_double_click_opens_detail_dialog(page, controller, monkeypatch):
    """点缩略图 → PhotoDetailDialog（badge/缩略图路径透传）。"""
    controller.list_runs.return_value = [Mock(id=uuid4())]
    cluster = _cluster(0, "王五", 1)
    controller.list_approved_clusters.return_value = [cluster]
    entity = _entity(cluster.photos[0].photo_id, "IMG_00.jpg")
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


def test_export_gating_and_summary(page, controller, monkeypatch):
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_approved_clusters.return_value = [_cluster(0, "赵六", 1)]
    page.refresh()

    page.set_busy(True)
    assert not page._export_button.isEnabled()
    page.set_busy(False)
    assert page._export_button.isEnabled()

    box = Mock()
    monkeypatch.setattr(QMessageBox, "warning", box)
    page.show_export_summary(FolderExportResult(exported=5, skipped=2, failed=1))
    assert "成功 5 张" in box.call_args[0][2]


def test_run_combo_requery_defaults_to_newest(page, controller):
    newest, older = Mock(id=uuid4()), Mock(id=uuid4())
    controller.list_runs.return_value = [newest, older]  # newest first
    controller.list_approved_clusters.return_value = [_cluster(0, "甲", 1)]
    page.refresh()

    assert page._run_combo.count() == 2
    assert page._run_combo.currentData() == newest.id
    controller.list_approved_clusters.assert_called_with(newest.id)
    page._run_combo.setCurrentIndex(1)
    controller.list_approved_clusters.assert_called_with(older.id)


def test_refresh_reloads_generations_after_initial_empty_placeholder(page, controller):
    run = Mock(id=uuid4())
    page.refresh()
    assert page._run_combo.currentData() is None

    controller.list_runs.return_value = [run]
    controller.list_approved_clusters.return_value = [_cluster(1, "甲", 1)]
    page.refresh()

    assert page._run_combo.count() == 1
    assert page._run_combo.currentData() == run.id
    assert page._views.currentIndex() == 0
    assert controller.list_runs.call_count == 2


def test_refresh_preserves_existing_generation_selection(page, controller):
    newest, older = Mock(id=uuid4()), Mock(id=uuid4())
    controller.list_runs.return_value = [newest, older]
    controller.list_approved_clusters.return_value = [_cluster(1, "甲", 1)]
    page.refresh()
    page._run_combo.setCurrentIndex(1)

    page.refresh()

    assert page._run_combo.currentData() == older.id
    controller.list_approved_clusters.assert_called_with(older.id)


def test_zero_photo_cluster_cannot_be_exported_after_busy_release(page, controller):
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_approved_clusters.return_value = [_cluster(1, "甲", 0)]
    page.refresh()
    assert not page._export_button.isEnabled()

    page.set_busy(True)
    page.set_busy(False)
    page._on_export_clicked()

    assert not page._export_button.isEnabled()


def test_read_failure_has_inline_retry_and_recovers(page, controller):
    controller.list_runs.side_effect = RuntimeError("database offline")

    page.refresh()

    assert page._views.currentIndex() == 3
    assert "database offline" in page._error_state._detail_label.text()
    assert not page._export_button.isEnabled()
    page.set_busy(True)
    assert not page._error_state.action_button.isEnabled()
    page.set_busy(False)
    assert page._error_state.action_button.isEnabled()

    run = Mock(id=uuid4())
    controller.list_runs.side_effect = None
    controller.list_runs.return_value = [run]
    controller.list_approved_clusters.return_value = [_cluster(1, "甲", 1)]
    page._error_state.action_button.click()

    assert page._views.currentIndex() == 0
    assert page._run_combo.currentData() == run.id


def test_group_title_counts_resolved_photos_when_entities_are_missing(page, controller):
    controller.list_runs.return_value = [Mock(id=uuid4())]
    cluster = _cluster(2, "甲", 2)
    controller.list_approved_clusters.return_value = [cluster]
    entity = _entity(cluster.photos[0].photo_id, "only.jpg")
    controller.photo_for.side_effect = lambda photo_id: (
        entity if photo_id == entity.id else None
    )
    page.refresh()

    page._on_group_clicked(page._group_list.item(0))

    assert page._wall_model.rowCount() == 1
    assert "1 张照片" in page._cluster_title.text()
    assert "2 张照片" not in page._cluster_title.text()
