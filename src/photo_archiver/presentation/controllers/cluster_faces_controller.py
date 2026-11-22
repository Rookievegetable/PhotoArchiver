"""Controller coordinating the face-clustering workflow (D-4).

Mirrors :class:`RecognitionRunController`: single-flight guard, worker
submission through :class:`ClusterFacesTask`, guard release on the
runnable's terminal event. The clustering use case is always assembled
(聚类只读既有观测，不依赖模型包) — refusals cover in-flight submissions
and defensive ``None`` use cases.
"""

from uuid import UUID

from PySide6.QtCore import QObject, Slot

from photo_archiver.application import ClusterFacesUseCase
from photo_archiver.application.commands import StartClusteringRunCommand
from photo_archiver.application.commands.cluster_faces import DATASET_SINGLE_RUN
from photo_archiver.domain import FaceCountRange
from photo_archiver.workers import ClusterFacesTask, QtWorkerExecutor, QtWorkerRunnable
from photo_archiver.presentation.ui_text import CLUSTER_UNAVAILABLE, REFUSAL_CLUSTER_IN_FLIGHT


class ClusterFacesController(QObject):
    """Bridge clustering requests to worker execution."""

    def __init__(
        self,
        use_case: ClusterFacesUseCase | None,
        executor: QtWorkerExecutor,
        parent: QObject | None = None,
    ) -> None:
        """Initialize with the clustering use case and worker executor."""
        super().__init__(parent)
        self._use_case = use_case
        self._executor = executor
        self._active_runnable: QtWorkerRunnable | None = None
        self.last_refusal_reason: str | None = None

    @property
    def is_running(self) -> bool:
        """Whether a clustering run is currently in flight."""
        return self._active_runnable is not None

    def start_cluster(
        self,
        recognition_run_id: UUID,
        selected_ranges=None,
        roster_batch_id: UUID | None = None,
    ) -> QtWorkerRunnable | None:
        """Start one clustering execution and return its runnable handle.

        追加轮 28（Owner：每次聚类只匹配选定的照片批次）：聚类使用**选定
        运行自己的特征**（``dataset="single_run"``——特征数据下拉选中的运
        行＝照片批次），不再全库 latest-wins；锚点即该运行（代际挂靠与历
        史查看不变）。``selected_ranges``（D2）为脸数档位，缺省 [1]（单脸
        照片，与名单顺序配对口径一致）。

        Owner 2026-11-22（聚类与终审迁移）：``roster_batch_id``＝聚类界面
        所选人员名单口径（导入批次 id，``None``＝全库名单）——仅随命令进
        ``parameters`` 快照，聚类完成后自动建议按同一名单口径执行。

        Returns ``None`` — with :attr:`last_refusal_reason` recording why —
        when a clustering task is already in flight or the use case is absent.
        Reruns are never blocked by existing cluster runs (Core semantics).
        """
        self.last_refusal_reason = None
        if self._active_runnable is not None:
            self.last_refusal_reason = REFUSAL_CLUSTER_IN_FLIGHT
            return None
        if self._use_case is None:
            self.last_refusal_reason = CLUSTER_UNAVAILABLE
            return None
        if selected_ranges is None:
            selected_ranges = (FaceCountRange(1, 1),)
        task = ClusterFacesTask(self._use_case, StartClusteringRunCommand(
            recognition_run_id,
            dataset=DATASET_SINGLE_RUN,
            selected_ranges=tuple(selected_ranges),
            roster_batch_id=roster_batch_id,
        ))
        runnable = self._executor.submit(task)  # type: ignore[arg-type]  # generics variance
        self._active_runnable = runnable
        return runnable

    def connect_signals(
        self,
        runnable: QtWorkerRunnable,
        started: Slot,
        progress: Slot,
        completed: Slot,
        failed: Slot,
        cancelled: Slot | None = None,
    ) -> None:
        """Connect the runnable's task signals; terminal events release the guard."""
        signals = runnable.signals
        signals.started.connect(started)
        signals.progress.connect(progress)
        signals.completed.connect(completed)
        signals.failed.connect(failed)
        if cancelled is not None:
            signals.cancelled.connect(cancelled)
        releaser = self._make_releaser(runnable)
        signals.completed.connect(releaser)
        signals.failed.connect(releaser)
        signals.cancelled.connect(releaser)
        # macOS CI race: replay a terminal that fired before this wiring.
        runnable.replay_pending_terminal()

    def _make_releaser(self, runnable: QtWorkerRunnable):
        """Build an arity-agnostic slot that clears the guard for ``runnable``."""

        def _release_on_terminal(*_args: object) -> None:
            if self._active_runnable is runnable:
                self._active_runnable = None

        return _release_on_terminal
