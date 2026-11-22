"""ClusterExportDialog — 数据工具导出数据的代际/目标选择契约."""

from unittest.mock import Mock
from uuid import uuid4

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QDialogButtonBox, QMessageBox

from photo_archiver.application.dtos.cluster_results import (
    ApprovedClusterPhoto,
    ApprovedClusterView,
)
from photo_archiver.domain import FaceClusterRun
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.views.cluster_export_dialog import ClusterExportDialog


def _run(index: int) -> FaceClusterRun:
    return FaceClusterRun(
        recognition_run_id=uuid4(),
        algorithm_version="test",
        status="completed",
        cluster_count=index + 1,
        member_count=(index + 1) * 2,
    )


def _cluster(photo_count: int) -> ApprovedClusterView:
    return ApprovedClusterView(
        cluster_id=uuid4(),
        ordinal=0,
        person_id=uuid4(),
        person_name="1曹敬文",
        photos=tuple(
            ApprovedClusterPhoto(photo_id=uuid4(), path=f"D:/lib/IMG_{row}.jpg")
            for row in range(photo_count)
        ),
    )


def _dialog(qtbot, runs, loader, default_root=None) -> ClusterExportDialog:
    dialog = ClusterExportDialog(runs, loader, default_output_root=default_root)
    qtbot.addWidget(dialog)
    return dialog


def _ok_button(dialog: ClusterExportDialog):
    return dialog._buttons.button(QDialogButtonBox.StandardButton.Ok)


def test_dialog_prefers_latest_generation_and_summarizes_clusters(qtbot) -> None:
    loader = Mock(return_value=[_cluster(2), _cluster(1)])
    dialog = _dialog(qtbot, [_run(1), _run(0)], loader)

    assert dialog._generation_combo.count() == 2
    assert dialog._generation_combo.currentData() == dialog._generation_combo.itemData(0)
    assert loader.call_args.args[0] == dialog._generation_combo.currentData()
    assert dialog._summary_label.text() == text.CLUSTER_EXPORT_SUMMARY.format(
        clusters=2, photos=3,
    )
    assert _ok_button(dialog).isEnabled()


def test_empty_generation_disables_export(qtbot) -> None:
    loader = Mock(return_value=[])
    dialog = _dialog(qtbot, [_run(0)], loader)

    assert dialog._summary_label.text() == text.CLUSTER_EXPORT_EMPTY
    assert not _ok_button(dialog).isEnabled()


def test_zero_photo_generation_disables_export(qtbot) -> None:
    loader = Mock(return_value=[_cluster(0)])
    dialog = _dialog(qtbot, [_run(0)], loader)

    assert dialog._summary_label.text() == text.CLUSTER_EXPORT_EMPTY
    assert not _ok_button(dialog).isEnabled()


def test_no_runs_shows_guidance_and_disables_export(qtbot) -> None:
    dialog = _dialog(qtbot, [], Mock())

    assert dialog._summary_label.text() == text.CLUSTER_EXPORT_NO_RUNS
    assert not _ok_button(dialog).isEnabled()


def test_loader_failure_is_visible_and_disables_export(qtbot) -> None:
    loader = Mock(side_effect=RuntimeError("database offline"))
    dialog = _dialog(qtbot, [_run(0)], loader)

    assert "database offline" in dialog._summary_label.text()
    assert not _ok_button(dialog).isEnabled()


def test_accept_without_target_warns_and_keeps_dialog_open(qtbot, monkeypatch) -> None:
    loader = Mock(return_value=[_cluster(1)])
    dialog = _dialog(qtbot, [_run(0)], loader)
    warning = Mock()
    monkeypatch.setattr(QMessageBox, "warning", warning)

    dialog._on_accept()

    warning.assert_called_once_with(
        dialog,
        text.CLUSTER_EXPORT_NO_PATH_TITLE,
        text.CLUSTER_EXPORT_NO_PATH_MESSAGE,
    )
    assert dialog.result() != 1


def test_accept_exposes_selected_generation_clusters_and_target(qtbot, tmp_path) -> None:
    clusters = [_cluster(3)]
    loader = Mock(return_value=clusters)
    dialog = _dialog(qtbot, [_run(0)], loader, default_root=tmp_path)
    dialog._target_edit.setText(str(tmp_path / "approved"))
    dialog._on_accept()

    assert dialog.result() == 1
    assert dialog.selected_run_id == dialog._generation_combo.currentData()
    assert dialog.clusters == clusters
    assert dialog.destination == tmp_path / "approved"
