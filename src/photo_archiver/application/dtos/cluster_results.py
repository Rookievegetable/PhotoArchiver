"""Cluster results read DTOs — D-4 聚类结果展示的只读视图.

全部字段来自持久化的 ``FaceClusterRun → FaceCluster → FaceClusterMember →
FaceObservation``（+ run_photos 快照的照片路径/拍摄时间），不含任何人员
归属信息——Person assignment 属 Stage E，展示层无此数据。
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from photo_archiver.domain import FaceClusterRun


@dataclass(frozen=True, slots=True)
class ClusterMemberDetail:
    """One cluster member rendered from persisted observation + snapshot data."""

    observation_id: UUID
    cluster_id: UUID
    photo_id: UUID | None
    photo_path: str
    face_index: int
    det_score: float
    confidence: float
    quality_score: float | None = None
    captured_at: datetime | None = None
    photo_face_count: int = 1
    # 界面优化 §6.3：照片级处理结果（历史 run 为 None=未知，不伪造 0 脸）。
    photo_outcome: str | None = None


@dataclass(frozen=True, slots=True)
class ClusterDetailView:
    """One cluster of one generation with its ordered member details."""

    cluster_id: UUID
    ordinal: int
    status: str
    member_count: int
    first_captured_at: datetime | None
    members: tuple[ClusterMemberDetail, ...]
    photo_count: int = 0
    # 界面优化 §5.2/§5.3：照片数 = 簇内不同照片数（按 photo_id 去重）。
    ignored_photo_ids: tuple[UUID, ...] = ()


@dataclass(frozen=True, slots=True)
class ClusterRunResults:
    """One generation's full read view: the run row plus its clusters."""

    cluster_run: FaceClusterRun
    clusters: tuple[ClusterDetailView, ...]


@dataclass(frozen=True, slots=True)
class RosterClusterStats:
    """P4 人员页统计面板的只读四数字（锚点 = 最新聚类代际）.

    口径（任务书 §1.1，展示层原样透出）：
    - ``photo_count``：锚点代际成员覆盖的去重照片数（按 observation.photo_id）；
    - ``face_count``：锚点代际的观测成员数（成员行总数）；
    - ``matched_person_count``：该代际 active 决策（suggested / confirmed /
      auto_confirmed）涉及的不同 person 数；
    - ``unmatched_person_count``：名单总数 − 已匹配人物数。
    """

    cluster_run_id: UUID
    anchor_created_at: datetime | None
    photo_count: int
    face_count: int
    matched_person_count: int
    unmatched_person_count: int


@dataclass(frozen=True, slots=True)
class ApprovedClusterPhoto:
    """数据处理中心：已终审簇内的一张成员照片（该簇内按 photo_id 去重）."""

    photo_id: UUID
    path: str
    captured_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ApprovedClusterView:
    """数据处理中心：人工终审通过（最新决策行 status=confirmed）的簇.

    ``person_name`` 由展示层经人员仓储解析后填充（服务层只透出 person_id，
    保持本服务零人员仓储依赖）；人员已删时为 ``None``，展示回落「簇NN」。
    """

    cluster_id: UUID
    ordinal: int
    person_id: UUID | None
    person_name: str | None
    photos: tuple[ApprovedClusterPhoto, ...]

    @property
    def photo_count(self) -> int:
        """Return the number of distinct member photos ready for export."""
        return len(self.photos)


@dataclass(frozen=True, slots=True)
class ClusterCardView:
    """数据处理中心分组卡：全部簇 + 指派状态（Owner 2026-11-22 阶段 3）.

    浏览口径（区别于 :class:`ApprovedClusterView` 的导出口径）：当前代际
    **全部簇**可见，携带簇状态与最新决策行状态供卡片状态标注——终审前的
    簇（suggested/auto_confirmed/未匹配）同样入列，机器结论仅作展示标注，
    不改变 ``PROJECTION_SUPPORT_STATUSES`` 归档门。

    ``photo_count`` = 簇内不同照片数（展示口径，不做导出路径过滤——缺失
    快照的成员在墙面降级为占位，计数不虚高也不剔除）。
    """

    cluster_id: UUID
    ordinal: int
    cluster_status: str
    assignment_status: str | None
    person_id: UUID | None
    photo_count: int
    person_name: str | None = None
