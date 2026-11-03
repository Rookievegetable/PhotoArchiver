"""DataProcessingPage 测试 — 已终审簇树形文件夹 + 导出门（2.9.16）."""

from datetime import datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QMessageBox, QTreeWidget

from photo_archiver.application.dtos.cluster_results import (
    ApprovedClusterPhoto,
    ApprovedClusterView,
)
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


@pytest.fixture
def controller():
    double = Mock()
    double.list_runs.return_value = []
    double.list_approved_clusters.return_value = []
    return double


@pytest.fixture
def page(qtbot, controller):
    widget = DataProcessingPage(controller)
    qtbot.addWidget(widget)
    widget.show()
    return widget


def test_empty_generation_renders_empty_state_and_disables_export(page, controller):
    controller.list_runs.return_value = []
    page.refresh()

    assert page._tree.isHidden()
    assert page._empty.isVisibleTo(page)
    assert not page._export_button.isEnabled()
    assert page._export_button.text() == text.DATA_CENTER_EXPORT_BUTTON


def test_clusters_render_as_folder_tree_with_photo_rows(page, controller, qtbot):
    run = Mock(id=uuid4())
    controller.list_runs.return_value = [run]
    controller.list_approved_clusters.return_value = [
        _cluster(3, "张三", 2), _cluster(5, None, 1),
    ]
    page.refresh()
    qtbot.waitExposed(page)

    tree = page.findChild(QTreeWidget)
    assert tree.topLevelItemCount() == 2
    folder_a = tree.topLevelItem(0)
    assert folder_a.text(0) == text.DATA_CENTER_CLUSTER_NODE.format(
        ordinal=3, person="张三", count=2,
    )
    assert folder_a.childCount() == 2
    assert folder_a.child(0).text(0) == "IMG_030.jpg"
    assert folder_a.child(0).text(1) == "2026-01-01"
    folder_b = tree.topLevelItem(1)
    assert folder_b.text(0) == text.DATA_CENTER_CLUSTER_NODE_UNNAMED.format(
        ordinal=5, count=1,
    )
    assert page._tree.isVisibleTo(page)
    assert page._empty.isHidden()
    # 导出按钮：可用 + 计数标签（3 个簇共 3 张）
    assert page._export_button.isEnabled()
    assert page._export_button.text() == text.DATA_CENTER_EXPORT_BUTTON_COUNTED.format(count=3)
    assert page._subtitle.text() == text.DATA_CENTER_SUBTITLE.format(
        cluster_count=2, photo_count=3,
    )


def test_export_click_emits_request_only_with_clusters(page, controller, qtbot):
    emitted = []
    page.export_requested.connect(lambda: emitted.append(True))
    page._on_export_clicked()  # 空代际：不发信号
    assert emitted == []

    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_approved_clusters.return_value = [_cluster(0, "张三", 1)]
    page.refresh()
    qtbot.waitExposed(page)
    page._export_button.click()
    assert emitted == [True]


def test_set_busy_grays_export_even_with_clusters(page, controller, qtbot):
    controller.list_runs.return_value = [Mock(id=uuid4())]
    controller.list_approved_clusters.return_value = [_cluster(0, "张三", 1)]
    page.refresh()
    qtbot.waitExposed(page)
    assert page._export_button.isEnabled()

    page.set_busy(True)
    assert not page._export_button.isEnabled()
    page.set_busy(False)
    assert page._export_button.isEnabled()


def test_run_combo_requery_keeps_selection_semantics(page, controller, qtbot):
    newest, older = Mock(id=uuid4()), Mock(id=uuid4())
    controller.list_runs.return_value = [newest, older]  # newest first
    controller.list_approved_clusters.return_value = [_cluster(0, "甲", 1)]
    page.refresh()
    qtbot.waitExposed(page)

    assert page._run_combo.count() == 2
    assert page._run_combo.currentData() == newest.id  # 默认最新代际
    controller.list_approved_clusters.assert_called_with(newest.id)

    page._run_combo.setCurrentIndex(1)
    controller.list_approved_clusters.assert_called_with(older.id)


def test_show_export_summary_reports_counts(page, monkeypatch):
    from photo_archiver.application.services.cluster_folder_export_service import (
        FolderExportResult,
    )

    box = Mock()
    monkeypatch.setattr(QMessageBox, "information", box)
    page.show_export_summary(FolderExportResult(
        exported=5, skipped=2, failed=1, errors=("boom",),
    ))
    assert box.call_count == 1
    assert "成功 5 张" in box.call_args[0][2]
    assert "boom" in box.call_args[0][2]
