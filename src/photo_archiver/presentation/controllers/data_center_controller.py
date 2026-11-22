"""Controller coordinating the data-processing center with the UI (2026-11-03).

数据处理中心＝审核中心的替代页（Owner 2026-11-03 裁决：审批队列整体移除，
批量确认已覆盖其职责）。本控制器是薄桥：

- 读侧全部同步（已终审簇查询是纯 SQL 读，<50ms，与旧 ReviewController 同判）；
  人员名称经人员仓储解析（服务层只透 person_id，人员已删回落 None → 页面
  显示「簇NN」）。
- 写侧（按簇导出）走 Worker：``plan()`` 同步（纯内存路径协商），复制本体
  经 ``ClusterFolderExportTask`` 在 QtWorkerExecutor 后台执行——数百张照片
  时秒级，不能挂 UI 线程。
"""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from uuid import UUID

from PySide6.QtCore import QObject, Slot

from photo_archiver.application.dtos.cluster_results import (
    ApprovedClusterView,
    ClusterCardView,
    ClusterDetailView,
)
from photo_archiver.application.services.cluster_folder_export_service import (
    ClusterFolderExportService,
    FolderExportPlan,
)
from photo_archiver.application.services.cluster_results_service import (
    ClusterResultsService,
)
from photo_archiver.domain import (
    FaceClusterRun,
    PersonRepository,
    Photo,
    PhotoRepository,
)
from photo_archiver.workers import (
    ClusterFolderExportTask,
    QtWorkerExecutor,
)


class DataCenterController(QObject):
    """Bridge approved-cluster reads and folder-export writes to the UI."""

    def __init__(
        self,
        cluster_results: ClusterResultsService,
        folder_export: ClusterFolderExportService,
        person_repository: PersonRepository | None = None,
        photo_repository: PhotoRepository | None = None,
        executor: QtWorkerExecutor | None = None,
        list_recognition_runs=None,
        manage_people=None,
        parent: QObject | None = None,
    ) -> None:
        """Initialize with the read service, export service, and worker executor.

        Args:
            cluster_results: read service for clustering generations.
            folder_export: per-cluster folder copy service (ArchiveFileStore-backed).
            person_repository: optional read-side resolving person display names.
            photo_repository: optional read-side resolving photo entities for
                the detail dialog (rows render fine when absent — photo open
                is simply unavailable).
            executor: QtWorkerExecutor for the export task; ``None`` keeps the
                controller read-only (minimal test contexts).
            list_recognition_runs: optional ``ListRecognitionRunsService``——
                Owner 2026-11-22（聚类与终审迁移主线·阶段 2）：特征数据下拉
                迁入本页后由控制器统一供数；``None`` 时下拉为空（最小测试
                上下文）。
            manage_people: optional ``ManagePeopleService``——人员名单下拉的
                批次数据源（``roster().batches``，含人数）；``None`` 时下拉
                仅含「全部名单」。
        """
        super().__init__(parent)
        self._cluster_results = cluster_results
        self._folder_export = folder_export
        self._person_repository = person_repository
        self._photo_repository = photo_repository
        self._executor = executor
        self._list_recognition_runs = list_recognition_runs
        self._manage_people = manage_people

    def list_runs(self) -> list[FaceClusterRun]:
        """Return every clustering generation, newest first."""
        return self._cluster_results.list_all_runs()

    def list_recognition_runs(self) -> list:
        """Return the feature-data runs for the page's run selector.

        Owner 2026-11-22（阶段 2）：聚类卡迁入数据处理中心——特征数据
        （照片批次）下拉由本控制器供数；服务未注入时返回空列表。
        """
        if self._list_recognition_runs is None:
            return []
        return list(self._list_recognition_runs.execute())

    def list_roster_batches(self) -> tuple:
        """Return the import batches (人员名单批次) for the roster selector.

        复用 ``ManagePeopleService.roster()`` 的既有装配（批次 + 人数），
        与人员页批次筛选同源同格式；服务未注入时返回空元组。
        """
        if self._manage_people is None:
            return ()
        return tuple(self._manage_people.roster().batches)

    def has_cluster_generations(self, recognition_run_id: UUID | None) -> bool:
        """Whether the feature run has at least one clustering generation.

        「查看聚类结果」按钮的可用性口径（与迁移前人员页一致）。
        """
        if recognition_run_id is None:
            return False
        return bool(self._cluster_results.list_cluster_runs(recognition_run_id))

    def list_approved_clusters(self, cluster_run_id: UUID) -> list[ApprovedClusterView]:
        """Return the generation's human-confirmed clusters with resolved names.

        服务层口径（最新决策行 ``status=confirmed``）之上补充人名解析：人员
        存在 → ``person_name`` 填充；已删 → 保持 None（页面回落「簇NN」）。
        """
        views = self._cluster_results.approved_clusters(cluster_run_id)
        if self._person_repository is None:
            return views
        resolved: list[ApprovedClusterView] = []
        for view in views:
            name: str | None = None
            if view.person_id is not None:
                person = self._person_repository.find_by_id(view.person_id)
                if person is not None:
                    name = person.name
            resolved.append(replace(view, person_name=name))
        return resolved

    def list_cluster_cards(self, cluster_run_id: UUID) -> list[ClusterCardView]:
        """Return the generation's ALL clusters with resolved person names.

        Owner 2026-11-22（迁移主线·阶段 3）：浏览口径升级为全部簇+指派状
        态（聚类与终审工作台语义）——人名解析与 :meth:`list_approved_clusters`
        同模式：人员存在 → ``person_name`` 填充；已删 → None（回落「簇NN」）。
        """
        cards = self._cluster_results.cluster_cards(cluster_run_id)
        if self._person_repository is None:
            return cards
        resolved: list[ClusterCardView] = []
        for card in cards:
            name: str | None = None
            if card.person_id is not None:
                person = self._person_repository.find_by_id(card.person_id)
                if person is not None:
                    name = person.name
            resolved.append(replace(card, person_name=name))
        return resolved

    def cluster_members(
        self,
        cluster_run_id: UUID,
        cluster_id: UUID,
    ) -> ClusterDetailView | None:
        """Return one cluster's member details（缩略图墙数据源）."""
        return self._cluster_results.cluster_members(cluster_run_id, cluster_id)

    def photo_for(self, photo_id: UUID) -> Photo | None:
        """Return the photo entity behind a tree row (detail dialog input)."""
        if self._photo_repository is None:
            return None
        return self._photo_repository.find_by_id(photo_id)

    def photos_for(self, photo_ids: Sequence[UUID]) -> list[Photo]:
        """Resolve a cluster wall with one chunked query instead of N lookups."""
        if self._photo_repository is None:
            return []
        return self._photo_repository.list_by_ids(photo_ids)

    def plan_export(
        self,
        destination: Path,
        clusters: list[ApprovedClusterView],
    ) -> FolderExportPlan:
        """Synchronously build the folder-copy plan (pure path negotiation)."""
        return self._folder_export.plan(destination, clusters)

    def export(
        self,
        destination: Path,
        clusters: list[ApprovedClusterView],
    ):
        """Plan synchronously then submit the copy task; return the runnable.

        The returned runnable exposes ``signals`` for
        :meth:`connect_signals`. Raises ``RuntimeError`` when no executor was
        injected (read-only contexts must not reach the export button).
        """
        if self._executor is None:
            raise RuntimeError("DataCenterController has no worker executor")
        plan = self.plan_export(destination, clusters)
        task = ClusterFolderExportTask(self._folder_export, plan)
        return self._executor.submit(task)  # type: ignore[arg-type]

    @staticmethod
    def connect_signals(
        runnable, started: Slot, progress: Slot, completed: Slot, failed: Slot,
        cancelled: Slot | None = None,
    ) -> None:
        """Connect the runnable's task signals to the provided UI slots.

        ``cancelled`` 由 TaskCoordinator.bind 以关键字传入（取消链一致接入；
        本控制器无单飞守卫，无需终态释放钩子）。
        """
        signals = runnable.signals
        signals.started.connect(started)
        signals.progress.connect(progress)
        signals.completed.connect(completed)
        signals.failed.connect(failed)
        if cancelled is not None:
            signals.cancelled.connect(cancelled)
