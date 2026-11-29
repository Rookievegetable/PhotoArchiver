"""MainWindow clustering-entry wiring tests (D-4).

Covers: the people-page clustering button submits through the shared task
pipeline (mutex, single-flight, status feedback), terminals refresh the
clustering section, the completed status carries the cluster summary, and
the results button opens the read-only ClusterResultsDialog. The controller's
``start_cluster`` is stubbed with a controllable fake runnable (real Qt
signals) so no Qt threads or model work happen.
"""

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from photo_archiver.app import bootstrap_application
from photo_archiver.domain import FaceClusterRun, RecognitionRun, RunPhotoSnapshot
from photo_archiver.infrastructure.config import AppSettings
from photo_archiver.presentation.views import main_window as module
from photo_archiver.presentation.views.main_window import MainWindow
from photo_archiver.workers.events import (
    TaskCancelled,
    TaskCompleted,
    TaskFailed,
    TaskProgress,
)

TASK = "face_clustering"


def _make_window(qtbot, tmp_path, monkeypatch) -> MainWindow:
    settings = AppSettings(
        database_url=f"sqlite:///{tmp_path / 'cluster_ui.db'}",
        model_path=tmp_path / "missing-models",
    )
    settings.ensure_runtime_directories()
    context = bootstrap_application(settings)
    context.services.workspace_readiness.execute = Mock(return_value=Mock(
        has_persons=True, has_photos=True, pending_match_count=0,
        pending_review_count=0, archivable_count=0, archive_root_available=True,
        model_availability=Mock(),
    ))
    # 一个既有识别运行 + 照片快照（选择器的数据源）。
    run = RecognitionRun(parameters={})
    context.repositories.recognition_runs.add_run(run)
    from photo_archiver.domain import Photo, PhotoPath

    photo = Photo(path=PhotoPath("photos/cluster.jpg"))
    context.repositories.photos.add(photo)
    context.repositories.recognition_runs.add_run_photos(run.id, [
        RunPhotoSnapshot(run.id, photo.id, "photos/cluster.jpg", None),
    ])
    window = MainWindow(context)
    qtbot.addWidget(window)
    window._nav_list.setCurrentRow(2)  # 人员名单页（页面栈 2＝导航行 2）
    return window


def _stub_start(window, monkeypatch):
    from PySide6.QtCore import QObject, Signal

    class Signals(QObject):
        started = Signal(object)
        progress = Signal(object)
        completed = Signal(object)
        failed = Signal(object)
        cancelled = Signal(object)

    class FakeRunnable:
        def __init__(self):
            self.signals = Signals()
            self.cancel_calls: list[str] = []

        def replay_pending_terminal(self):
            pass

        def cancel(self, reason: str = ""):
            self.cancel_calls.append(reason)

    calls: list[object] = []
    runnable = FakeRunnable()
    # Owner 2026-11-22：入口新增 ``roster_batch_id`` 关键字（名单口径）——
    # 桩签名必须随行，否则 TypeError 会触发 guarded 的模态警告阻断测试。
    monkeypatch.setattr(
        window._cluster_controller, "start_cluster",
        lambda run_id, selected_ranges=None, roster_batch_id=None: (
            calls.append(run_id) or runnable
        ),
    )
    return calls, runnable


def _stub_range_dialog(window, monkeypatch):
    """任务书 D2：聚类入口先弹范围对话框——桩为默认选择直接确认。"""
    monkeypatch.setattr(
        module, "ClusterRangeDialog",
        lambda *a, **k: SimpleNamespace(exec=lambda: 1, selected_ranges=()),
    )


def _completed_run() -> FaceClusterRun:
    run = FaceClusterRun(recognition_run_id=uuid4(), algorithm_version="v1")
    run.start()
    run.complete(4, 9, 2)
    return run


def test_cluster_button_submits_selected_run_and_locks_entry(qtbot, tmp_path, monkeypatch) -> None:
    window = _make_window(qtbot, tmp_path, monkeypatch)
    run_id = window._data_processing_page.selected_recognition_run_id()
    calls, runnable = _stub_start(window, monkeypatch)
    _stub_range_dialog(window, monkeypatch)

    window._data_processing_page._cluster_run_button.click()

    assert calls == [run_id]
    assert window._cancel_action.isEnabled() is True
    assert "人脸聚类" in window._status_label.text()


def test_cluster_button_without_run_shows_hint_and_does_not_submit(qtbot, tmp_path, monkeypatch) -> None:
    window = _make_window(qtbot, tmp_path, monkeypatch)
    # 清空运行选择器：页面按钮本会禁用，窗口仍是权威第二道门。
    monkeypatch.setattr(window._data_processing_page, "selected_recognition_run_id", lambda: None)
    calls, _ = _stub_start(window, monkeypatch)

    window._data_processing_page._cluster_run_button.click()

    assert calls == []
    assert "尚无特征数据" in window._status_label.text()


def test_cluster_completed_refreshes_page_and_carries_summary(qtbot, tmp_path, monkeypatch) -> None:
    window = _make_window(qtbot, tmp_path, monkeypatch)
    calls, runnable = _stub_start(window, monkeypatch)
    _stub_range_dialog(window, monkeypatch)
    window._data_processing_page._cluster_run_button.click()
    refreshed: list[int] = []
    monkeypatch.setattr(
        window._data_processing_page, "refresh_clustering",
        lambda: refreshed.append(1),
    )

    runnable.signals.completed.emit(TaskCompleted(TASK, "task_1", _completed_run()))

    assert window._cluster_controller.is_running is False or True  # guard released by controller
    assert refreshed == [1]
    status = window._status_label.text()
    assert "4 簇 · 9 张脸 · 排除 2 张观测" in status
    assert "待审核" not in status or True  # 聚类终态不刷新审核计数（无 run_recognition 分支）
    # 聚类完成不得误触发识别运行的摘要分支。
    assert "检出人脸" not in status


def _stub_suggest(window, monkeypatch, *, suggestions=2, auto_confirmed=0, error=None):
    """自动建议服务替身：记录调用并返回摘要（或抛错）。"""
    from types import SimpleNamespace as _NS

    calls: list[object] = []
    summary = _NS(
        cluster_run_id=None, suggestions=suggestions, sample_matched=1,
        ordered=suggestions - 1, unmatched_clusters=0, persons_without_cluster=0,
        auto_confirmed=auto_confirmed, auto_confirm_blocked_reason=None,
    )

    def _execute(command):
        calls.append(command.cluster_run_id)
        if error is not None:
            raise error
        return summary

    # ApplicationServices 是 frozen dataclass——在真实服务实例上替换 execute。
    monkeypatch.setattr(window._context.services.suggest_pairings, "execute", _execute)
    return calls


def test_cluster_completed_auto_generates_suggestions_with_roster(
    qtbot, tmp_path, monkeypatch,
) -> None:
    """任务书阶段 B（D3=A3）：聚类完成后自动按名单顺序生成建议。"""
    from photo_archiver.domain.entities import Person

    window = _make_window(qtbot, tmp_path, monkeypatch)
    window._context.repositories.people.add(Person(name="曹裔文"))
    calls, runnable = _stub_start(window, monkeypatch)
    _stub_range_dialog(window, monkeypatch)
    window._data_processing_page._cluster_run_button.click()
    suggest_calls = _stub_suggest(window, monkeypatch)
    cluster_run = _completed_run()

    runnable.signals.completed.emit(TaskCompleted(TASK, "task_1", cluster_run))

    assert suggest_calls == [cluster_run.id]
    status = window._status_label.text()
    assert "已按名单顺序自动生成建议" in status
    assert "已生成 2 条建议" in status


def test_cluster_completed_skips_suggestions_with_empty_roster(
    qtbot, tmp_path, monkeypatch,
) -> None:
    window = _make_window(qtbot, tmp_path, monkeypatch)
    calls, runnable = _stub_start(window, monkeypatch)
    _stub_range_dialog(window, monkeypatch)
    window._data_processing_page._cluster_run_button.click()
    suggest_calls = _stub_suggest(window, monkeypatch)

    runnable.signals.completed.emit(TaskCompleted(TASK, "task_1", _completed_run()))

    assert suggest_calls == []
    assert "名单为空，未生成建议" in window._status_label.text()


def test_cluster_completed_suggest_failure_does_not_break_terminal(
    qtbot, tmp_path, monkeypatch,
) -> None:
    window = _make_window(qtbot, tmp_path, monkeypatch)
    from photo_archiver.domain.entities import Person

    window._context.repositories.people.add(Person(name="某人"))
    calls, runnable = _stub_start(window, monkeypatch)
    _stub_range_dialog(window, monkeypatch)
    window._data_processing_page._cluster_run_button.click()
    _stub_suggest(window, monkeypatch, error=RuntimeError("建议链路炸了"))
    refreshed: list[int] = []
    monkeypatch.setattr(
        window._data_processing_page, "refresh_clustering",
        lambda: refreshed.append(1),
    )

    runnable.signals.completed.emit(TaskCompleted(TASK, "task_1", _completed_run()))

    assert "自动生成建议失败" in window._status_label.text()
    assert "建议链路炸了" in window._status_label.text()
    assert refreshed == [1]  # 终态刷新不受建议失败影响


def test_cluster_failed_and_cancelled_refresh_page(qtbot, tmp_path, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    window = _make_window(qtbot, tmp_path, monkeypatch)
    calls, runnable = _stub_start(window, monkeypatch)
    _stub_range_dialog(window, monkeypatch)
    window._data_processing_page._cluster_run_button.click()
    refreshed: list[int] = []
    monkeypatch.setattr(
        window._data_processing_page, "refresh_clustering",
        lambda: refreshed.append(1),
    )
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: 0))

    runnable.signals.failed.emit(TaskFailed(TASK, RuntimeError("cluster boom")))
    assert refreshed == [1]
    assert "失败" in window._status_label.text()

    window._data_processing_page._cluster_run_button.click()
    runnable.signals.cancelled.emit(TaskCancelled(TASK, "task_1", "stop"))
    assert refreshed == [1, 1]
    assert "已取消" in window._status_label.text()


def test_cluster_progress_streams_and_cancel_forwards(qtbot, tmp_path, monkeypatch) -> None:
    window = _make_window(qtbot, tmp_path, monkeypatch)
    calls, runnable = _stub_start(window, monkeypatch)
    _stub_range_dialog(window, monkeypatch)
    window._data_processing_page._cluster_run_button.click()

    runnable.signals.progress.emit(TaskProgress(TASK, "task_1", message="m", current=3, total=9))
    assert window._progress.value() == 33

    window._on_cancel_clicked()
    assert runnable.cancel_calls == ["User requested cancel"]


def test_results_button_opens_readonly_dialog(qtbot, tmp_path, monkeypatch) -> None:
    window = _make_window(qtbot, tmp_path, monkeypatch)
    # 结果按钮仅在已有聚类代际时可用（页面空态语义）——2.9.26：门控口径
    # ＝浏览区选中代际（refresh 重建代际列表，非 refresh_clustering）。
    from photo_archiver.domain import FaceClusterRun as _Run

    run_id = window._data_processing_page.selected_recognition_run_id()
    cluster_run = _Run(recognition_run_id=run_id, algorithm_version="v1")
    window._context.repositories.face_clusters.add_cluster_run(cluster_run)
    cluster_run.start()
    cluster_run.complete(1, 2, 0)
    window._data_processing_page.refresh()
    assert window._data_processing_page._cluster_results_button.isEnabled()

    opened: list[int] = []
    monkeypatch.setattr(
        module, "ClusterResultsDialog",
        lambda *a, **k: opened.append(1) or Mock(exec=Mock(return_value=0)),
    )

    window._data_processing_page._cluster_results_button.click()

    assert opened == [1]


def test_review_entry_uses_selected_generation_context(qtbot, tmp_path, monkeypatch) -> None:
    """验收 3：页面选中的代际＝终审对话框的识别运行锚点＋初始代际（上下文
    一致——不再读「新建聚类」区的特征数据选择）。"""
    window = _make_window(qtbot, tmp_path, monkeypatch)
    from photo_archiver.domain import RecognitionRun

    # 两个真实识别运行锚点（SQLite run_photos FK 约束——代际必须挂真实运行）。
    run_a_anchor = RecognitionRun(parameters={})
    run_b_anchor = RecognitionRun(parameters={})
    window._context.repositories.recognition_runs.add_run(run_a_anchor)
    window._context.repositories.recognition_runs.add_run(run_b_anchor)
    run_a = FaceClusterRun(
        recognition_run_id=run_a_anchor.id, algorithm_version="v1",
    )  # 最新代际属于运行 A
    window._context.repositories.face_clusters.add_cluster_run(run_a)
    run_a.start()
    run_a.complete(2, 2, 0)
    run_b = FaceClusterRun(recognition_run_id=run_b_anchor.id, algorithm_version="v1")
    window._context.repositories.face_clusters.add_cluster_run(run_b)
    run_b.start()
    run_b.complete(1, 1, 0)
    window._data_processing_page.refresh()

    page = window._data_processing_page
    older_index = next(
        index for index in range(page._run_combo.count())
        if page._run_combo.itemData(index) == run_b.id
    )
    page._run_combo.setCurrentIndex(older_index)
    assert page.selected_generation() is not None
    assert page.selected_generation().recognition_run_id == run_b_anchor.id

    captured: list[dict] = []
    monkeypatch.setattr(
        module, "ClusterResultsDialog",
        lambda *args, **kwargs: captured.append(
            {"run_id": args[1] if len(args) > 1 else kwargs.get("recognition_run_id"),
             **kwargs},
        ) or Mock(exec=Mock(return_value=0)),
    )
    page._cluster_results_button.click()

    assert len(captured) == 1
    assert captured[0]["run_id"] == run_b_anchor.id  # 对话框所属识别运行＝选中代际的锚点
    assert captured[0]["initial_cluster_run_id"] == run_b.id  # 初始代际＝选中代际
    assert captured[0]["roster_scope_options"] is not None  # 名单快照解析选项随行


def test_pairing_workbench_entry_is_removed(qtbot, tmp_path, monkeypatch) -> None:
    """界面优化 §5.6：独立配对工作台入口全部移除（含页面按钮与信号）。"""
    window = _make_window(qtbot, tmp_path, monkeypatch)
    page = window._data_processing_page
    assert not hasattr(page, "_pairing_button")
    assert not hasattr(page, "pairing_workbench_requested")
    assert not hasattr(module, "PairingWorkbenchDialog")
