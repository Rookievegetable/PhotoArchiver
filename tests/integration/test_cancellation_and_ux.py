"""Cancellation wiring + empty-state UX — ADR-036 D7 (Phase F F-3).

体检 N-3：import 任务此前未接 cancelled 信号（取消后 UI 停在 "Cancelling …"）、
导出无取消通道。本套件经真实 MainWindow + 真实 Worker 线程验证：

    import:  QFileDialog 桩 → 真实 _on_import_clicked（阶段 A 两段式：真实
             解析草稿 + 真实 ImportPreviewDialog 构造、模态 exec() 替身）→
             阻塞桩 ConfirmImportService（在真实 Worker 线程内阻塞，确定性地
             控制取消时点）→ _on_cancel_clicked（真实处理器）→ 取消语义 → UI 复位
    export:  ExportDialog 桩（同 test_export_ui_closed_loop 边界策略）→
             真实 _on_export_clicked → 阻塞桩 service → 真实取消 →
             UI 复位且无半文件（原子写 + 桩未写盘）

取消粒度为任务边界（LIMIT-002 同型，ADR-036 D7 既定语义）：阻塞桩放行后
WorkerTask 的边界 raise_if_cancelled 才触发 cancelled——这是确定性的，不
依赖竞态时序。
"""

import threading
from pathlib import Path
from uuid import uuid4

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from photo_archiver.application.dtos import ImportConfirmResult
from photo_archiver.presentation.views import main_window as main_window_module
from photo_archiver.presentation.views.import_preview_dialog import CONFIRM_SYNC_LIMIT
from photo_archiver.presentation.views.main_window import MainWindow

_WAIT_TERMINAL_MS = 15000


class _BlockingConfirmImportService:
    """Block inside execute() so the test controls the cancel timing deterministically."""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()

    def execute(self, command):
        self.entered.set()
        self.release.wait(timeout=10)
        return ImportConfirmResult(
            imported_count=0, merged_count=0, skipped_count=0, person_ids=(), errors=(),
        )


def _write_people_txt(path: Path) -> None:
    """>CONFIRM_SYNC_LIMIT 行——确认必须走可取消的 ConfirmImportTask Worker 路径。"""
    rows = ["姓名,工号,部门"]
    rows += [f"人员_{i:04d},T{i:04d},研发部" for i in range(1, CONFIRM_SYNC_LIMIT + 2)]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def test_import_cancel_resets_ui(qtbot, make_sqlite_context, monkeypatch, tmp_path: Path) -> None:
    context = make_sqlite_context("cancel_import.db")
    window = MainWindow(context)
    qtbot.addWidget(window)

    blocking = _BlockingConfirmImportService()
    people_txt = _write_people_txt(tmp_path / "people_501.txt")
    monkeypatch.setattr(
        main_window_module.QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *args, **kwargs: (str(people_txt), "")),
    )

    class _AutoAcceptPreviewDialog(main_window_module.ImportPreviewDialog):
        """The real preview dialog; its modal exec() accepts immediately."""

        def exec(self) -> int:
            return 1

    monkeypatch.setattr(main_window_module, "ImportPreviewDialog", _AutoAcceptPreviewDialog)
    # 阶段 A：>CONFIRM_SYNC_LIMIT 行的确认以 ConfirmImportTask 走真实 Worker，
    # 把确认服务换成阻塞桩，让测试确定性地控制"进入确认"与"放行"两个时点
    #（取消粒度=任务边界：桩放行后 WorkerTask 边界 raise_if_cancelled 触发
    # cancelled——与 ADR-036 D7 既有语义一致，不依赖竞态时序）。
    monkeypatch.setattr(window._context.services.confirm_import, "execute", blocking.execute)

    window._on_import_clicked()
    assert blocking.entered.wait(timeout=5), "worker never reached confirm execute()"

    window._on_cancel_clicked()  # 真实处理器：runnable.cancel + Cancelling 状态
    blocking.release.set()

    qtbot.waitUntil(
        lambda: "已取消" in window._status_label.text(), timeout=_WAIT_TERMINAL_MS
    )
    assert not window._cancel_action.isEnabled()
    assert window._active_runnable is None  # N-9: 终态清零


class _BlockingClusterFolderExportService:
    """Block inside execute() — the real cluster export task then cancels."""

    def __init__(self, destination: Path) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()
        self.destination = destination

    def plan(self, destination, clusters):  # noqa: ANN001
        from photo_archiver.application.services.cluster_folder_export_service import (
            FolderExportPlan,
        )

        return FolderExportPlan(destination=destination, items=())

    def execute(self, plan, progress=None):  # noqa: ANN001
        self.entered.set()
        self.release.wait(timeout=10)
        from photo_archiver.application.services.cluster_folder_export_service import (
            FolderExportResult,
        )

        return FolderExportResult(exported=0, skipped=0, failed=0)


def test_export_cancel_resets_ui_and_writes_no_file(
    qtbot, make_sqlite_context, monkeypatch, tmp_path: Path
) -> None:
    context = make_sqlite_context("cancel_export.db")
    window = MainWindow(context)
    qtbot.addWidget(window)

    destination = tmp_path / "cluster-export"
    blocking = _BlockingClusterFolderExportService(destination)
    monkeypatch.setattr(window._data_center_controller, "_folder_export", blocking)

    from photo_archiver.application.dtos.cluster_results import (
        ApprovedClusterPhoto,
        ApprovedClusterView,
    )

    clusters = [
        ApprovedClusterView(
            cluster_id=uuid4(), ordinal=0, person_id=uuid4(),
            person_name="测试", photos=(
                ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/a.jpg"),
            ),
        ),
    ]

    class _FakeClusterExportDialog:
        def __init__(self, **kwargs) -> None:
            self.destination = destination
            self.clusters = clusters

        def exec(self) -> int:
            return 1  # Accepted

    monkeypatch.setattr(
        main_window_module,
        "ClusterExportDialog",
        lambda **kwargs: _FakeClusterExportDialog(**kwargs),
    )

    window._on_export_clicked()  # 真实处理器：提交 + cancelled 接线 + Cancel 使能
    assert blocking.entered.wait(timeout=5), "worker never reached cluster export execute()"

    window._on_cancel_clicked()
    blocking.release.set()

    qtbot.waitUntil(
        lambda: "已取消" in window._status_label.text(), timeout=_WAIT_TERMINAL_MS
    )
    assert not window._cancel_action.isEnabled()
    assert window._export_action.isEnabled()
    assert window._active_runnable is None
    assert not destination.exists()  # 阻塞桩未写盘，取消无半成品


def test_empty_state_placeholder_toggles_with_photo_rows(
    qtbot, make_sqlite_context
) -> None:
    """ADR-036：空库显示行动指引占位，照片注册后回到照片墙页。"""
    from datetime import datetime

    from photo_archiver.domain import Folder, Photo, PhotoPath

    context = make_sqlite_context("empty_state.db")
    window = MainWindow(context)
    qtbot.addWidget(window)
    assert window._photo_list_stack.currentIndex() == 1  # 空态

    folder = Folder(path=PhotoPath("photos"), total_photos=1)
    context.repositories.folders.add(folder)
    context.repositories.photos.add(
        Photo(
            path=PhotoPath("photos/only.jpg"),
            folder_id=folder.id,
            original_name="only.jpg",
            captured_at=datetime(2024, 1, 1, 8, 0, 0),
        )
    )
    window._refresh_photo_list()
    assert window._photo_list_stack.currentIndex() == 0  # 照片墙

    photo_id = context.repositories.photos.list_all()[0].id
    context.repositories.photos.remove([photo_id])
    window._refresh_photo_list()
    assert window._photo_list_stack.currentIndex() == 1  # 删除后回到空态
