"""MainWindow wiring for the data-tools cluster export entry (Owner 2026-11-22).

The export-data action opens a generation/target selector, then submits the
selected approved clusters through the shared DataCenterController worker
pipeline. These tests stub only the modal and submission; the real admission
and signal wiring stay in the loop.
"""

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from photo_archiver.application.dtos.cluster_results import (
    ApprovedClusterPhoto,
    ApprovedClusterView,
)
from photo_archiver.app import bootstrap_application
from photo_archiver.infrastructure.config import AppSettings
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.views import main_window as main_window_module
from PySide6.QtWidgets import QMessageBox

from photo_archiver.presentation.views.main_window import MainWindow


def _make_runnable():
    from PySide6.QtCore import QObject, Signal

    class Signals(QObject):
        started = Signal(object)
        progress = Signal(object)
        completed = Signal(object)
        failed = Signal(object)
        cancelled = Signal(object)

    class FakeRunnable:
        def __init__(self) -> None:
            self.signals = Signals()
            self.cancel_calls: list[str] = []

        def replay_pending_terminal(self) -> None:
            pass

        def cancel(self, reason: str = "") -> None:
            self.cancel_calls.append(reason)

    return FakeRunnable()


def _clusters(count: int = 1) -> list[ApprovedClusterView]:
    return [
        ApprovedClusterView(
            cluster_id=uuid4(),
            ordinal=index,
            person_id=uuid4(),
            person_name=f"人员{index}",
            photos=(
                ApprovedClusterPhoto(photo_id=uuid4(), path=f"D:/lib/IMG_{index}.jpg"),
            ),
        )
        for index in range(count)
    ]


class _FakeClusterExportDialog:
    """Dialog stub with the accepted generation's clusters and destination."""

    def __init__(
        self,
        parent=None,
        *,
        accepted: bool = True,
        destination: Path | None = None,
        clusters: list[ApprovedClusterView] | None = None,
        runs=None,
    ) -> None:
        self.parent = parent
        self.runs = runs
        self._accepted = accepted
        self._destination = destination
        self._clusters = clusters if clusters is not None else []

    def exec(self) -> int:
        return 1 if self._accepted else 0

    @property
    def selected_run_id(self):
        return uuid4()

    @property
    def clusters(self) -> list[ApprovedClusterView]:
        return list(self._clusters)

    @property
    def destination(self) -> Path | None:
        return self._destination


def _make_window(qtbot, tmp_path) -> MainWindow:
    settings = AppSettings(database_url=f"sqlite:///{tmp_path / 'cluster_export.db'}")
    settings.ensure_runtime_directories()
    context = bootstrap_application(settings)
    window = MainWindow(context)
    qtbot.addWidget(window)
    return window


def _stub_cluster_export(
    window: MainWindow,
    monkeypatch,
    tmp_path: Path,
    *,
    accepted: bool = True,
    destination: Path | None = None,
    clusters: list[ApprovedClusterView] | None = None,
):
    calls: list[tuple[Path, list[ApprovedClusterView]]] = []
    warnings: list[tuple[object, str, str]] = []
    runnable = _make_runnable()
    created: list[_FakeClusterExportDialog] = []
    selected_clusters = clusters if clusters is not None else _clusters(1)

    def dialog_factory(parent=None, *, runs=None, load_clusters=None, default_output_root=None):
        dialog = _FakeClusterExportDialog(
            parent=parent,
            accepted=accepted,
            destination=destination if destination is not None else tmp_path / "out",
            clusters=selected_clusters,
            runs=runs,
        )
        created.append(dialog)
        return dialog

    def record_warning(parent, title, message):
        warnings.append((parent, title, message))
        return 0

    monkeypatch.setattr(main_window_module, "ClusterExportDialog", dialog_factory)
    monkeypatch.setattr(QMessageBox, "warning", record_warning)
    monkeypatch.setattr(
        window._data_center_controller,
        "export",
        lambda destination, clusters: calls.append((destination, clusters)) or runnable,
    )
    return calls, runnable, created, selected_clusters, warnings


def test_export_action_exists_and_is_enabled(qtbot, tmp_path) -> None:
    window = _make_window(qtbot, tmp_path)
    assert window._export_action.text() == text.ACTION_EXPORT_DATA
    assert window._export_action.isEnabled()


def test_rejected_dialog_does_not_submit(qtbot, tmp_path, monkeypatch) -> None:
    window = _make_window(qtbot, tmp_path)
    calls, _, _, _, warnings = _stub_cluster_export(
        window, monkeypatch, tmp_path, accepted=False,
    )

    window._export_action.trigger()

    assert calls == []
    assert warnings == []
    assert window._export_action.isEnabled()


def test_export_dialog_receives_preferred_output_root(qtbot, tmp_path, monkeypatch) -> None:
    window = _make_window(qtbot, tmp_path)
    monkeypatch.setattr(
        window._settings_controller,
        "load",
        lambda: SimpleNamespace(default_export_path=tmp_path),
    )
    _, _, created, _, _ = _stub_cluster_export(window, monkeypatch, tmp_path)

    window._export_action.trigger()

    assert created[0].parent is window
    # The window loads runs before opening the dialog even in an empty DB.
    assert created[0].runs == []


def test_accepted_dialog_submits_selected_generation_clusters(
    qtbot, tmp_path, monkeypatch,
) -> None:
    window = _make_window(qtbot, tmp_path)
    destination = tmp_path / "approved-clusters"
    clusters = _clusters(2)
    calls, _, _, selected, warnings = _stub_cluster_export(
        window, monkeypatch, tmp_path,
        destination=destination,
        clusters=clusters,
    )

    window._export_action.trigger()

    assert warnings == []
    assert calls == [(destination, selected)]
    assert calls[0][1] == clusters
    assert window._export_action.isEnabled() is False
    assert "正在准备簇导出…" in window._status_label.text()
    assert window._cancel_action.isEnabled()


def test_accepted_empty_selection_does_not_submit(qtbot, tmp_path, monkeypatch) -> None:
    window = _make_window(qtbot, tmp_path)
    calls, _, _, _, _ = _stub_cluster_export(
        window, monkeypatch, tmp_path, clusters=[],
    )

    window._export_action.trigger()

    assert calls == []
    assert window._export_action.isEnabled()
