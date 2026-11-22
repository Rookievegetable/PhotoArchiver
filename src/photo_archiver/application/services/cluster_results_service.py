"""Cluster results read service — D-4 聚类结果展示的数据入口.

与 ``ListPersonsService``/``SearchPhotosService`` 同模式的薄读用例：把
持久化的 ``FaceClusterRun → FaceCluster → FaceClusterMember →
FaceObservation``（+ run_photos 快照）拼装成展示视图，零业务决策、零
SQL、零 GUI。展示层绝不直接触仓储（DEP-003/004），也绝不重算聚类。
"""

from uuid import UUID

from loguru import logger

from photo_archiver.application.dtos.cluster_results import (
    ApprovedClusterPhoto,
    ApprovedClusterView,
    ClusterCardView,
    ClusterDetailView,
    ClusterMemberDetail,
    ClusterRunResults,
)
from photo_archiver.application.services.cluster_dataset import (
    observations_for,
    outcome_summary_for,
    snapshots_for,
)
from photo_archiver.application.services.cluster_folder_export_service import (
    is_exportable_photo_path,
)
# 注意：ASSIGNMENT_STATUS_CONFIRMED 在 domain/__init__ 的 __all__ 里挂名但
# 并未实际导入（历史陷阱）——按项目惯例从实体模块直取。
from photo_archiver.domain.entities.cluster_assignment import (
    ASSIGNMENT_STATUS_CONFIRMED,
)
from photo_archiver.domain import (
    ClusterPersonAssignment,
    ClusterPersonAssignmentRepository,
    FaceClusterMember,
    FaceClusterRepository,
    FaceObservationRepository,
    FaceClusterRun,
    RecognitionRunRepository,
    RunPhotoSnapshot,
)


class ClusterResultsService:
    """Read persisted cluster generations and their member details."""

    def __init__(
        self,
        recognition_run_repository: RecognitionRunRepository,
        face_observation_repository: FaceObservationRepository,
        face_cluster_repository: FaceClusterRepository,
        assignment_repository: ClusterPersonAssignmentRepository | None = None,
        photo_ignore_repository=None,
    ) -> None:
        self._run_repository = recognition_run_repository
        self._observation_repository = face_observation_repository
        self._cluster_repository = face_cluster_repository
        self._assignment_repository = assignment_repository
        # 界面优化 §3.1：注入后可查询每代际的被忽略照片（展示标记用）。
        self._ignore_repository = photo_ignore_repository

    def ignored_photo_ids(self, cluster_run_id: UUID) -> set[UUID]:
        """Return the generation's ignored photo ids (empty when port absent)."""
        if self._ignore_repository is None:
            return set()
        return set(self._ignore_repository.list_photo_ids(cluster_run_id))

    def run_photo_outcome_summary(
        self, cluster_run: FaceClusterRun,
    ) -> dict[str, int]:
        """Per-outcome photo counts of one generation's dataset（界面优化 §5.3）.

        返回键：total/not_processed/faces/no_face/unreadable/error/unknown；
        ``unknown`` 是历史 run 的 NULL 状态计数——展示为"未知"，绝不并入
        no_face。口径随代际数据集（``cluster_dataset``）：single_run=锚点
        运行逐行；library=各照片最新一次尝试。
        """
        return outcome_summary_for(cluster_run, self._run_repository)

    def active_person_ids(self, cluster_run_id: UUID) -> set[UUID]:
        """Distinct persons among the generation's active decisions（§5.3 口径）.

        口径固定为当前有效决策（suggested / auto_confirmed / confirmed）
        涉及的不同 ``person_id``——是"当前有效决策涉及的人物数"，不是视觉
        算法识别出的真实人数。
        """
        if self._assignment_repository is None:
            return set()
        return {
            assignment.person_id
            for assignment in self._assignment_repository.list_active_by_cluster_run(
                cluster_run_id,
            )
            if assignment.person_id is not None
        }

    def list_cluster_runs(self, recognition_run_id: UUID) -> list[FaceClusterRun]:
        """Return the recognition run's clustering generations, newest first."""
        return self._cluster_repository.list_cluster_runs(recognition_run_id)

    def list_all_runs(self) -> list[FaceClusterRun]:
        """Return every clustering generation, newest first（数据处理中心代际轴）.

        仓储契约是创建序**升序**（``ORDER BY created_at, id``，投影重建遍历
        用）——本方法反转后透出：代际下拉最新在前、默认选中最新代际。
        """
        return list(reversed(self._cluster_repository.list_all_cluster_runs()))

    def approved_clusters(self, cluster_run_id: UUID) -> list[ApprovedClusterView]:
        """人工终审通过的簇只读视图（数据处理中心数据源）.

        口径与归档投影支撑一致（``PROJECTION_SUPPORT_STATUSES = {confirmed}``）：
        每簇取最新决策行（``list_by_cluster_run`` 最新在前，逐簇首见即最新，
        与 ``list_latest_decision`` 的 INV-1 读取语义同源），仅
        ``status=confirmed`` 入选——``suggested``/``auto_confirmed`` 是机器
        决策（后者是"待人工终审"），``rejected``/``unassigned``/无决策一律
        不进，机器结论不得伪装人工终审。成员照片只保留可导出成员
        （快照路径非空，:func:`is_exportable_photo_path`）——与
        ``ClusterFolderExportService.plan`` 同一过滤口径，快照缺失的照片
        不入视图，卡片计数/导出按钮不虚高。

        成员照片复用 :meth:`results` 的拼装（簇内按 photo_id 去重、路径+脸序
        确定性排序），并**剔除该代际被忽略的照片**（``results`` 只标记不剔
        除——展示需要标记位，导出口径不要）。``person_name`` 保持 None：
        人员名称解析属展示层职责（人员已删时展示回落「簇NN」），本服务不
        依赖人员仓储。
        """
        if self._assignment_repository is None:
            return []
        results = self.results(cluster_run_id)
        if results is None:
            return []
        ignored_photo_ids = self.ignored_photo_ids(cluster_run_id)
        latest: dict[UUID, ClusterPersonAssignment] = {}
        for decision in self._assignment_repository.list_by_cluster_run(cluster_run_id):
            if decision.cluster_id not in latest:
                latest[decision.cluster_id] = decision
        views: list[ApprovedClusterView] = []
        for cluster in results.clusters:
            latest_decision = latest.get(cluster.cluster_id)
            if latest_decision is None or latest_decision.status != ASSIGNMENT_STATUS_CONFIRMED:
                continue
            photos: dict[UUID, ApprovedClusterPhoto] = {}
            for member in cluster.members:
                if (
                    member.photo_id is None
                    or member.photo_id in photos
                    or member.photo_id in ignored_photo_ids
                    or not is_exportable_photo_path(member.photo_path)
                ):
                    continue  # 快照缺失（空路径）：导出计划会剔除，视图同步剔除
                photos[member.photo_id] = ApprovedClusterPhoto(
                    photo_id=member.photo_id,
                    path=member.photo_path,
                    captured_at=member.captured_at,
                )
            views.append(ApprovedClusterView(
                cluster_id=cluster.cluster_id,
                ordinal=cluster.ordinal,
                person_id=latest_decision.person_id,
                person_name=None,
                photos=tuple(photos.values()),
            ))
        return views

    def cluster_cards(self, cluster_run_id: UUID) -> list[ClusterCardView]:
        """全部簇只读卡片视图（数据处理中心聚类结果浏览·阶段 3 数据源）.

        Owner 2026-11-22（聚类与终审迁移主线·阶段 3）：浏览口径从「仅人工
        终审通过」扩展为**当前代际全部簇**——终审前的簇同样可见并携带状态
        标注（簇状态 + 最新决策行状态），配合聚类与终审工作台语义。机器结
        论（suggested/auto_confirmed）仅作展示标注，不改变归档支撑口径
        （``PROJECTION_SUPPORT_STATUSES = {confirmed}`` 不动）。

        复用 :meth:`results` 的拼装（簇内按 photo_id 去重计数，展示口径不
        做导出路径过滤）；逐簇最新决策行扫描与 :meth:`approved_clusters`
        同源（``list_by_cluster_run`` 最新在前，逐簇首见即最新）。
        """
        results = self.results(cluster_run_id)
        if results is None:
            return []
        latest: dict[UUID, ClusterPersonAssignment] = {}
        if self._assignment_repository is not None:
            for decision in self._assignment_repository.list_by_cluster_run(
                cluster_run_id,
            ):
                if decision.cluster_id not in latest:
                    latest[decision.cluster_id] = decision
        cards: list[ClusterCardView] = []
        for cluster in results.clusters:
            latest_decision = latest.get(cluster.cluster_id)
            cards.append(ClusterCardView(
                cluster_id=cluster.cluster_id,
                ordinal=cluster.ordinal,
                cluster_status=cluster.status,
                assignment_status=(
                    latest_decision.status if latest_decision is not None else None
                ),
                person_id=(
                    latest_decision.person_id if latest_decision is not None else None
                ),
                photo_count=cluster.photo_count,
            ))
        return cards

    def cluster_members(
        self,
        cluster_run_id: UUID,
        cluster_id: UUID,
    ) -> ClusterDetailView | None:
        """单簇成员只读视图（数据中心缩略图墙数据源·阶段 3）.

        展示口径：成员明细含被忽略照片（墙面展示时保留标记能力）；复用
        :meth:`results` 的确定性排序（照片路径 + 脸序）。代际缺失或簇不在
        该代际时返回 ``None``。
        """
        results = self.results(cluster_run_id)
        if results is None:
            return None
        for cluster in results.clusters:
            if cluster.cluster_id == cluster_id:
                return cluster
        return None

    def assignments_active(self, cluster_run_id: UUID) -> list:
        """Return the generation's active (suggested/confirmed) decisions."""
        if self._assignment_repository is None:
            return []
        return self._assignment_repository.list_active_by_cluster_run(cluster_run_id)

    def results(self, cluster_run_id: UUID) -> ClusterRunResults | None:
        """Assemble one generation's clusters and members; ``None`` if absent."""
        cluster_run = self._cluster_repository.get_cluster_run(cluster_run_id)
        if cluster_run is None:
            return None
        observations = observations_for(
            cluster_run, self._run_repository, self._observation_repository,
        )
        photo_meta: dict[UUID, RunPhotoSnapshot] = snapshots_for(
            cluster_run, self._run_repository, self._observation_repository,
        )
        members_by_cluster: dict[UUID, list[FaceClusterMember]] = {}
        for member in self._cluster_repository.list_members(cluster_run_id):
            members_by_cluster.setdefault(member.cluster_id, []).append(member)
        ignored_photo_ids = self.ignored_photo_ids(cluster_run_id)
        clusters: list[ClusterDetailView] = []
        for cluster in self._cluster_repository.list_clusters(cluster_run_id):
            if cluster.id is None:  # pragma: no cover - 实体恒生成 id
                continue
            clusters.append(self._detail(
                cluster, members_by_cluster.get(cluster.id, []), observations, photo_meta,
                ignored_photo_ids,
            ))
        return ClusterRunResults(cluster_run=cluster_run, clusters=tuple(clusters))

    @staticmethod
    def _detail(cluster, members, observations, photo_meta, ignored_photo_ids=frozenset(),
    ) -> ClusterDetailView:
        """Build one cluster's read view; members whose observation vanished
        （正常不会发生——FK 级联会同步删除成员行）被防御性跳过。"""
        members_out: list[ClusterMemberDetail] = []
        for member in members:
            if member.observation_id is None:  # pragma: no cover - 实体恒生成 id
                continue
            observation = observations.get(member.observation_id)
            if observation is None:
                logger.warning(
                    "ClusterResultsService: member {} references missing observation {}",
                    member.id, member.observation_id,
                )
                continue
            snapshot = photo_meta.get(observation.photo_id)
            members_out.append(ClusterMemberDetail(
                observation_id=observation.id,
                cluster_id=cluster.id,
                photo_id=observation.photo_id,
                photo_path=snapshot.raw_path if snapshot is not None else "",
                face_index=observation.face_index,
                det_score=observation.det_score,
                confidence=member.confidence,
                quality_score=observation.quality_score,
                captured_at=snapshot.captured_at if snapshot is not None else None,
                photo_face_count=observation.photo_face_count,
                photo_outcome=(
                    snapshot.photo_outcome if snapshot is not None else None
                ),
            ))
        # 展示顺序按（照片路径, 脸序号）确定性排序——仓储按成员 id 排序，
        # 直接透出会让成员行在两次刷新间随机换位。
        members_out.sort(key=lambda member: (member.photo_path, member.face_index))
        cluster_photo_ids = {
            member.photo_id for member in members_out if member.photo_id is not None
        }
        return ClusterDetailView(
            cluster_id=cluster.id,
            ordinal=cluster.ordinal,
            status=cluster.status,
            member_count=cluster.member_count,
            first_captured_at=cluster.first_captured_at,
            members=tuple(members_out),
            photo_count=len(cluster_photo_ids),
            ignored_photo_ids=tuple(sorted(
                cluster_photo_ids & set(ignored_photo_ids), key=str,
            )),
        )
