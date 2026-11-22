"""approved_clusters 查询测试 — 数据处理中心数据口径（2.9.16）.

口径契约：仅最新决策行 ``status=confirmed``（人工终审）入选；
``suggested``/``auto_confirmed``（机器决策）与终态行不进；
成员照片按 photo_id 去重、排除该代际被忽略照片、剔除快照缺失
（空路径）的不可导出成员（与导出计划同一口径）。
"""

from datetime import datetime
from uuid import uuid4

from photo_archiver.application.services import ClusterResultsService
from photo_archiver.domain import (
    FaceBox,
    FaceCluster,
    FaceClusterMember,
    FaceClusterRun,
    FaceEmbedding,
    FaceObservation,
    RecognitionRun,
    RunPhotoSnapshot,
)
from photo_archiver.domain.entities.cluster_assignment import (
    ASSIGNMENT_SOURCE_MANUAL,
    ASSIGNMENT_SOURCE_ORDERED_AUTO_CONFIRM,
    ClusterPersonAssignment,
)
from photo_archiver.domain.entities.photo_ignore_state import PhotoIgnoreState
from photo_archiver.infrastructure import (
    InMemoryClusterPersonAssignmentRepository,
    InMemoryFaceClusterRepository,
    InMemoryFaceObservationRepository,
    InMemoryPhotoIgnoreStateRepository,
    InMemoryRecognitionRunRepository,
)


class _RunRepoWithPhotos(InMemoryRecognitionRunRepository):
    def __init__(self):
        super().__init__()
        self._run_photos: dict = {}

    def add_run_photos(self, run_id, snapshots):
        self._run_photos.setdefault(run_id, []).extend(snapshots)

    def list_run_photos(self, run_id):
        return list(self._run_photos.get(run_id, []))


class _Harness:
    """Seed one generation end-to-end via the real in-memory repositories."""

    def __init__(self):
        self.runs = _RunRepoWithPhotos()
        self.observations = InMemoryFaceObservationRepository()
        self.clusters = InMemoryFaceClusterRepository()
        self.assignments = InMemoryClusterPersonAssignmentRepository(
            cluster_scope=self.clusters.list_clusters,
        )
        self.ignores = InMemoryPhotoIgnoreStateRepository()
        self.service = ClusterResultsService(
            self.runs, self.observations, self.clusters,
            assignment_repository=self.assignments,
            photo_ignore_repository=self.ignores,
        )

    def seed_generation(self):
        """Create run + cluster_run; return (run, cluster_run)."""
        run = RecognitionRun(parameters={})
        self.runs.add_run(run)
        cluster_run = FaceClusterRun(recognition_run_id=run.id, algorithm_version="v1")
        self.clusters.add_cluster_run(cluster_run)
        return run, cluster_run

    def seed_photo(self, run_id, path, captured=datetime(2026, 1, 1)):
        """Register a photo snapshot + one observation; return observation."""
        photo_id = uuid4()
        self.runs.add_run_photos(run_id, [
            RunPhotoSnapshot(run_id, photo_id, path, captured),
        ])
        observation = FaceObservation(
            run_id=run_id,
            photo_id=photo_id,
            face_index=0,
            photo_face_count=1,
            det_score=0.9,
            box=FaceBox(0, 0, 10, 10),
            embedding=FaceEmbedding((1.0, 0.0)),
            scope_verdict="in_selected_scope",
        )
        self.observations.add_many([observation])
        return observation

    def seed_cluster(self, cluster_run, run_id, ordinal, observations):
        """Create a cluster with the given member observations."""
        cluster = FaceCluster(
            cluster_run_id=cluster_run.id, run_id=run_id, ordinal=ordinal,
            member_count=len(observations), sort_key=f"k{ordinal}",
            first_captured_at=datetime(2026, 1, 1),
        )
        self.clusters.add_clusters([cluster])
        self.clusters.add_members([
            FaceClusterMember(
                cluster_id=cluster.id, observation_id=observation.id,
                confidence=0.9,
            )
            for observation in observations
        ])
        return cluster

    @staticmethod
    def confirmed(cluster_id, person_id):
        return ClusterPersonAssignment(
            cluster_id=cluster_id, person_id=person_id,
            status="confirmed", source=ASSIGNMENT_SOURCE_MANUAL,
        )


def test_only_human_confirmed_clusters_are_listed():
    harness = _Harness()
    run, cluster_run = harness.seed_generation()
    obs_a = harness.seed_photo(run.id, "photos/a.jpg")
    obs_b = harness.seed_photo(run.id, "photos/b.jpg")
    obs_c = harness.seed_photo(run.id, "photos/c.jpg")
    obs_d = harness.seed_photo(run.id, "photos/d.jpg")
    confirmed = harness.seed_cluster(cluster_run, run.id, 0, [obs_a])
    suggested = harness.seed_cluster(cluster_run, run.id, 1, [obs_b])
    auto = harness.seed_cluster(cluster_run, run.id, 2, [obs_c])
    unassigned = harness.seed_cluster(cluster_run, run.id, 3, [obs_d])
    person = uuid4()
    harness.assignments.add_assignments([
        harness.confirmed(confirmed.id, person),
        ClusterPersonAssignment(
            cluster_id=suggested.id, person_id=person, status="suggested",
        ),
        # auto_confirmed：机器位置确认＝待人工终审，不得进入导出口径
        ClusterPersonAssignment(
            cluster_id=auto.id, person_id=person, status="auto_confirmed",
            source=ASSIGNMENT_SOURCE_ORDERED_AUTO_CONFIRM,
        ),
        # 终态 unassigned 行（曾经的 confirmed 被解除）
        ClusterPersonAssignment(
            cluster_id=unassigned.id, person_id=person,
            status="unassigned",
        ),
    ])

    views = harness.service.approved_clusters(cluster_run.id)

    assert [view.cluster_id for view in views] == [confirmed.id]
    assert views[0].person_id == person
    assert views[0].person_name is None  # 名称解析属展示层控制器
    assert views[0].photo_count == 1


def test_latest_decision_wins_over_stale_confirmed():
    """confirmed → unassigned 的簇不再可导出（INV-1 读取语义）。"""
    harness = _Harness()
    run, cluster_run = harness.seed_generation()
    obs = harness.seed_photo(run.id, "photos/a.jpg")
    cluster = harness.seed_cluster(cluster_run, run.id, 0, [obs])
    person = uuid4()
    confirmed = ClusterPersonAssignment(
        cluster_id=cluster.id, person_id=person,
        status="confirmed", source=ASSIGNMENT_SOURCE_MANUAL,
        created_at=datetime(2026, 1, 1),
    )
    retired = ClusterPersonAssignment(
        cluster_id=cluster.id, person_id=person,
        status="unassigned", created_at=datetime(2026, 1, 2),
    )
    harness.assignments.add_assignments([confirmed, retired])

    views = harness.service.approved_clusters(cluster_run.id)

    assert views == []


def test_photos_dedup_by_photo_id_and_ignore_ignored_generation_photos():
    harness = _Harness()
    run, cluster_run = harness.seed_generation()
    # 同一照片两张脸（合影）→ 视图去重为一张
    photo_id = uuid4()
    harness.runs.add_run_photos(run.id, [
        RunPhotoSnapshot(run.id, photo_id, "photos/合影.jpg", datetime(2026, 1, 1)),
    ])
    faces = []
    for index in range(2):
        observation = FaceObservation(
            run_id=run.id, photo_id=photo_id, face_index=index,
            photo_face_count=2, det_score=0.9,
            box=FaceBox(index, 0, 10, 10),
            embedding=FaceEmbedding((1.0, 0.0)),
            scope_verdict="in_selected_scope",
        )
        harness.observations.add_many([observation])
        faces.append(observation)
    ignored_obs = harness.seed_photo(run.id, "photos/ignored.jpg")
    cluster = harness.seed_cluster(
        cluster_run, run.id, 0, faces + [ignored_obs],
    )
    harness.ignores.add(PhotoIgnoreState(
        cluster_run_id=cluster_run.id, photo_id=ignored_obs.photo_id,
    ))
    harness.assignments.add_assignments([
        harness.confirmed(cluster.id, uuid4()),
    ])

    views = harness.service.approved_clusters(cluster_run.id)

    assert len(views) == 1
    view = views[0]
    assert view.photo_count == 1  # 合影去重为一张，被忽略照片剔除
    assert view.photos[0].path == "photos/合影.jpg"


def test_mixed_empty_snapshot_paths_are_excluded_from_view():
    """快照缺失（空路径）成员不入视图：卡片计数/导出口径不虚高。

    与 ClusterFolderExportService.plan 的可导出过滤同一口径——计划期本就
    静默丢弃空路径照片，视图若仍计入会让 photo_count/按钮数虚高。
    """
    harness = _Harness()
    run, cluster_run = harness.seed_generation()
    obs_ok = harness.seed_photo(run.id, "photos/ok.jpg")
    obs_missing = harness.seed_photo(run.id, "")  # 快照路径为空
    cluster = harness.seed_cluster(
        cluster_run, run.id, 0, [obs_ok, obs_missing],
    )
    harness.assignments.add_assignments([
        harness.confirmed(cluster.id, uuid4()),
    ])

    views = harness.service.approved_clusters(cluster_run.id)

    assert len(views) == 1
    view = views[0]
    assert view.photo_count == 1
    assert [photo.path for photo in view.photos] == ["photos/ok.jpg"]


def test_unknown_run_and_empty_assignment_port_return_empty():
    harness = _Harness()
    assert harness.service.approved_clusters(uuid4()) == []
    bare = ClusterResultsService(
        harness.runs, harness.observations, harness.clusters,
    )
    run, cluster_run = harness.seed_generation()
    assert bare.approved_clusters(cluster_run.id) == []


def test_list_all_runs_is_newest_first():
    """仓储按创建序升序（投影重建契约）——服务反转透出，默认选中最新代际。"""
    harness = _Harness()
    older_cluster_run = harness.seed_generation()[1]
    newer_cluster_run = harness.seed_generation()[1]
    # InMemory 仓储按 created_at 排序——显式给时间差验证方向（实体构造即
    # 盖 now 时间戳，直接覆写）。
    older_cluster_run.created_at = datetime(2026, 1, 1)
    newer_cluster_run.created_at = datetime(2026, 1, 2)

    runs = harness.service.list_all_runs()

    assert [r.id for r in runs] == [newer_cluster_run.id, older_cluster_run.id]


# ---- Owner 2026-11-22（聚类与终审迁移主线·阶段 3）：全部簇卡片视图 ----

def test_cluster_cards_lists_all_clusters_with_status_labels():
    """全部簇入列（终审前簇同样可见），assignment_status 取最新决策行。"""
    harness = _Harness()
    run, cluster_run = harness.seed_generation()
    obs_a = harness.seed_photo(run.id, "photos/a.jpg")
    obs_b = harness.seed_photo(run.id, "photos/b.jpg")
    obs_c = harness.seed_photo(run.id, "photos/c.jpg")
    confirmed = harness.seed_cluster(cluster_run, run.id, 0, [obs_a])
    suggested = harness.seed_cluster(cluster_run, run.id, 1, [obs_b])
    auto = harness.seed_cluster(cluster_run, run.id, 2, [obs_c])
    harness.seed_cluster(cluster_run, run.id, 3, [obs_a, obs_b])  # 跨照片成员，无决策行
    person = uuid4()
    harness.assignments.add_assignments([
        harness.confirmed(confirmed.id, person),
        ClusterPersonAssignment(
            cluster_id=suggested.id, person_id=person, status="suggested",
        ),
        ClusterPersonAssignment(
            cluster_id=auto.id, person_id=person,
            status="auto_confirmed", source=ASSIGNMENT_SOURCE_ORDERED_AUTO_CONFIRM,
        ),
    ])

    cards = harness.service.cluster_cards(cluster_run.id)

    assert [card.ordinal for card in cards] == [0, 1, 2, 3]  # 全部簇（不只 confirmed）
    by_ordinal = {card.ordinal: card for card in cards}
    assert by_ordinal[0].assignment_status == "confirmed"
    assert by_ordinal[1].assignment_status == "suggested"
    assert by_ordinal[2].assignment_status == "auto_confirmed"
    assert by_ordinal[3].assignment_status is None  # 无决策行 → 未匹配
    assert by_ordinal[3].photo_count == 2  # 簇内不同照片数（展示口径）
    assert by_ordinal[0].cluster_status == "pending"


def test_cluster_cards_latest_decision_wins_per_cluster():
    """逐簇最新决策行扫描与 approved_clusters 同源（首见即最新）。

    两行决策必须显式钉住 created_at——同刻创建时排序回落 id（随机），
    "更晚 confirmed"会随机器翻车（datetime.now() 同刻教训）。
    """
    harness = _Harness()
    run, cluster_run = harness.seed_generation()
    obs = harness.seed_photo(run.id, "photos/a.jpg")
    cluster = harness.seed_cluster(cluster_run, run.id, 0, [obs])
    person = uuid4()
    harness.assignments.add_assignments([
        ClusterPersonAssignment(
            cluster_id=cluster.id, person_id=person, status="suggested",
            created_at=datetime(2026, 1, 1, 8, 0),
        ),
        ClusterPersonAssignment(
            cluster_id=cluster.id, person_id=person,
            status="confirmed", source=ASSIGNMENT_SOURCE_MANUAL,
            created_at=datetime(2026, 1, 1, 9, 0),  # 更晚的 confirmed 行
        ),
    ])

    cards = harness.service.cluster_cards(cluster_run.id)

    assert cards[0].assignment_status == "confirmed"
    assert cards[0].person_id == person


def test_cluster_cards_without_assignment_port_all_unmatched():
    """assignment 仓储缺位（最小上下文）→ 全部簇可见且状态为未匹配。"""
    runs = _RunRepoWithPhotos()
    observations = InMemoryFaceObservationRepository()
    clusters = InMemoryFaceClusterRepository()
    service = ClusterResultsService(runs, observations, clusters)
    run = RecognitionRun(parameters={})
    runs.add_run(run)
    cluster_run = FaceClusterRun(recognition_run_id=run.id, algorithm_version="v1")
    clusters.add_cluster_run(cluster_run)
    cluster = FaceCluster(
        cluster_run_id=cluster_run.id, run_id=run.id, ordinal=0,
        member_count=0, sort_key="k0",
    )
    clusters.add_clusters([cluster])

    cards = service.cluster_cards(cluster_run.id)

    assert len(cards) == 1
    assert cards[0].assignment_status is None
    assert cards[0].cluster_status == "pending"


def test_cluster_members_returns_single_cluster_detail():
    """单簇成员视图：命中返回明细（成员已确定性排序）；未命中/无代际 → None。"""
    harness = _Harness()
    run, cluster_run = harness.seed_generation()
    obs_a = harness.seed_photo(run.id, "photos/a.jpg")
    obs_b = harness.seed_photo(run.id, "photos/b.jpg")
    cluster = harness.seed_cluster(cluster_run, run.id, 0, [obs_a, obs_b])
    other = harness.seed_cluster(cluster_run, run.id, 1, [obs_b])

    detail = harness.service.cluster_members(cluster_run.id, cluster.id)
    assert detail is not None
    assert detail.cluster_id == cluster.id
    assert detail.photo_count == 2  # a/b 两张照片
    other_detail = harness.service.cluster_members(cluster_run.id, other.id)
    assert other_detail is not None and other_detail.photo_count == 1
    assert harness.service.cluster_members(cluster_run.id, uuid4()) is None
    assert harness.service.cluster_members(uuid4(), cluster.id) is None
