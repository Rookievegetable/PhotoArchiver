"""ClusterFolderExportService 测试 — 按簇文件夹导出（2.9.16）.

契约：每簇一个文件夹（簇NN[_人名]，Windows 文件名净化）、照片复制不移动、
目标已存在即跳过（幂等）、计划内撞名协商 .dup-N（taken+磁盘双重冲突，
IMG.dup-1.jpg/IMG.dup-2.jpg… 连号）、快照缺失不入计划、逐项失败不中断
整批、无 ArchiveRecord 写入。
"""

from pathlib import Path
from uuid import uuid4

import pytest

from photo_archiver.application.dtos.cluster_results import (
    ApprovedClusterPhoto,
    ApprovedClusterView,
)
from photo_archiver.application.services import ClusterFolderExportService
from photo_archiver.application.services.cluster_folder_export_service import (
    FolderExportPlan,
)


class _FakeFileStore:
    """In-memory ArchiveFileStore double: records copies, never touches disk."""

    def __init__(self) -> None:
        self.existing: set[Path] = set()
        self.copied: list[tuple[Path, Path]] = []
        self.parents_created: list[Path] = []

    def path_exists(self, path: Path) -> bool:
        return path in self.existing

    def ensure_parent_directory(self, target: Path) -> None:
        self.parents_created.append(target.parent)

    def verify_target_containment(self, archive_root: Path, target: Path) -> str | None:
        try:
            target.relative_to(archive_root)
        except ValueError:
            return "escapes destination"
        return None

    def copy_atomically(self, source: Path, target: Path) -> None:
        self.copied.append((source, target))
        self.existing.add(target)

    def find_available_sibling(self, target: Path, conflict_suffix: str) -> Path:
        stem, suffix = target.stem, target.suffix
        counter = 1
        while True:
            candidate = target.with_name(f"{stem}{conflict_suffix}-{counter}{suffix}")
            if candidate not in self.existing and candidate not in {t for _, t in self.copied}:
                return candidate
            counter += 1


@pytest.fixture
def store() -> _FakeFileStore:
    return _FakeFileStore()


@pytest.fixture
def service(store) -> ClusterFolderExportService:
    return ClusterFolderExportService(file_store=store)  # type: ignore[arg-type]


def _view(ordinal, person, photos):
    return ApprovedClusterView(
        cluster_id=uuid4(), ordinal=ordinal,
        person_id=uuid4() if person else None,
        person_name=person, photos=tuple(photos),
    )


def test_plan_names_folders_after_person_without_cluster_prefix(service):
    """Owner 2026-11-22：人名文件夹不再带「簇NN_」前缀。"""
    view = _view(3, "1曹敬文", [
        ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/IMG_1001.jpg"),
    ])

    plan = service.plan(Path("D:/out"), [view])

    assert plan.photo_count == 1
    assert plan.items[0].target == Path("D:/out/1曹敬文/IMG_1001.jpg")
    assert plan.items[0].source == Path("D:/lib/IMG_1001.jpg")


def test_plan_unnamed_cluster_falls_back_to_ordinal_only(service):
    view = _view(5, None, [
        ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/a.jpg"),
    ])

    plan = service.plan(Path("D:/out"), [view])

    assert plan.items[0].target == Path("D:/out/簇05/a.jpg")


def test_plan_sanitizes_person_name(service):
    view = _view(1, '坏名字:<>?"|', [
        ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/a.jpg"),
    ])

    plan = service.plan(Path("D:/out"), [view])

    folder = plan.items[0].target.parent.name
    assert ":" not in folder and "?" not in folder
    assert not folder.startswith("簇01_")


def test_plan_negotiates_sibling_for_intra_plan_name_clash(service):
    """同簇两张不同源照片同名 → 第二张 .dup-1，绝不静默覆盖/丢弃。"""
    view = _view(2, "李四", [
        ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/a/IMG.jpg"),
        ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/b/IMG.jpg"),
    ])

    plan = service.plan(Path("D:/out"), [view])

    targets = [item.target.name for item in plan.items]
    assert targets == ["IMG.jpg", "IMG.dup-1.jpg"]


def test_plan_negotiates_three_same_named_photos_without_gap(service):
    """同簇三张不同源同名照片：连号 IMG.dup-1/IMG.dup-2，绝不共用目标。

    回归：旧协商只看磁盘、看不见计划内 taken，第三张照片重复拿到第二张的
    ``IMG.dup-1.jpg``，执行期被幂等跳过而静默丢失。
    """
    view = _view(2, "李四", [
        ApprovedClusterPhoto(photo_id=uuid4(), path=f"D:/lib/{part}/IMG.jpg")
        for part in ("a", "b", "c")
    ])

    plan = service.plan(Path("D:/out"), [view])

    targets = [item.target.name for item in plan.items]
    assert targets == ["IMG.jpg", "IMG.dup-1.jpg", "IMG.dup-2.jpg"]
    assert len(set(plan.items)) == 3


def test_plan_negotiation_avoids_on_disk_conflicts(service, store):
    """协商同时避开磁盘已占用：候选已存在 → 跳到下一个连号兄弟。"""
    store.existing.add(Path("D:/out/李四/IMG.dup-1.jpg"))
    view = _view(2, "李四", [
        ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/a/IMG.jpg"),
        ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/b/IMG.jpg"),
    ])

    plan = service.plan(Path("D:/out"), [view])

    assert [item.target.name for item in plan.items] == ["IMG.jpg", "IMG.dup-2.jpg"]


def test_execute_exports_three_same_named_photos_uniquely(service, store, tmp_path):
    """端到端：三张同名照片全部导出，目标互不相同（无一被跳过）。"""
    sources = []
    for index in range(3):
        source = tmp_path / f"src{index}" / "IMG.jpg"
        source.parent.mkdir()
        source.write_bytes(b"data")
        store.existing.add(source)
        sources.append(source)
    view = _view(0, "孙七", [
        ApprovedClusterPhoto(photo_id=uuid4(), path=str(source))
        for source in sources
    ])
    plan = service.plan(tmp_path / "out", [view])

    result = service.execute(plan)

    assert (result.exported, result.skipped, result.failed) == (3, 0, 0)
    assert len({item.target for item in plan.items}) == 3
    copied_targets = [target for _, target in store.copied]
    assert len(set(copied_targets)) == 3


def test_same_person_clusters_share_one_person_folder(service):
    """同名两个簇合并进同一人名文件夹；文件名撞名由 dup 协商兜底。"""
    clusters = [
        _view(0, "1曹敬文", [
            ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/a/IMG.jpg"),
        ]),
        _view(3, "1曹敬文", [
            ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/b/IMG.jpg"),
        ]),
    ]

    plan = service.plan(Path("D:/out"), clusters)

    assert {item.target.parent for item in plan.items} == {Path("D:/out/1曹敬文")}
    assert [item.target.name for item in plan.items] == ["IMG.jpg", "IMG.dup-1.jpg"]


def test_plan_skips_photos_without_snapshot(service):
    view = _view(2, "李四", [
        ApprovedClusterPhoto(photo_id=uuid4(), path=""),
        ApprovedClusterPhoto(photo_id=uuid4(), path="D:/lib/a.jpg"),
    ])

    plan = service.plan(Path("D:/out"), [view])

    assert plan.photo_count == 1


def test_execute_copies_moves_nothing_and_reports_counts(service, store, tmp_path):
    source = tmp_path / "IMG.jpg"
    source.write_bytes(b"data")
    store.existing.add(source)
    view = _view(0, "王五", [
        ApprovedClusterPhoto(photo_id=uuid4(), path=str(source)),
    ])
    plan = service.plan(tmp_path / "out", [view])

    result = service.execute(plan)

    assert (result.exported, result.skipped, result.failed) == (1, 0, 0)
    assert store.copied == [(source, plan.items[0].target)]
    assert source.exists()  # 复制不移动


def test_execute_skips_existing_targets_idempotently(service, store, tmp_path):
    source = tmp_path / "IMG.jpg"
    source.write_bytes(b"data")
    store.existing.add(source)
    view = _view(0, "王五", [
        ApprovedClusterPhoto(photo_id=uuid4(), path=str(source)),
    ])
    plan = service.plan(tmp_path / "out", [view])

    first = service.execute(plan)
    second = service.execute(plan)

    assert first.exported == 1
    assert (second.exported, second.skipped) == (0, 1)
    assert len(store.copied) == 1  # 第二轮未再复制


def test_execute_reports_missing_source_and_keeps_going(service, store, tmp_path):
    ghost = ApprovedClusterPhoto(photo_id=uuid4(), path=str(tmp_path / "missing.jpg"))
    real = tmp_path / "real.jpg"
    real.write_bytes(b"x")
    store.existing.add(real)
    view = _view(0, "赵六", [
        ghost,
        ApprovedClusterPhoto(photo_id=uuid4(), path=str(real)),
    ])
    plan = service.plan(tmp_path / "out", [view])

    result = service.execute(plan)

    assert (result.exported, result.skipped, result.failed) == (1, 0, 1)
    assert result.total == 2
    assert any("源文件不存在" in error for error in result.errors)


def test_execute_rejects_escape_and_counts_progress(service, store, tmp_path):
    """包含性校验拒绝越界目标——失败计数 + 消息，progress 逐项回报。"""
    source = tmp_path / "IMG.jpg"
    source.write_bytes(b"data")
    store.existing.add(source)
    view = _view(0, "钱七", [
        ApprovedClusterPhoto(photo_id=uuid4(), path=str(source)),
    ])
    plan = service.plan(tmp_path / "out", [view])
    # 人工构造越界目标：计划 destination 换到别处后重放 containment 语义
    rogue_plan = FolderExportPlan(
        destination=tmp_path / "elsewhere",
        items=plan.items,
    )
    seen: list[tuple[int, int]] = []

    result = service.execute(rogue_plan, progress=lambda done, total: seen.append((done, total)))

    assert result.failed == 1
    assert result.exported == 0
    assert any("escapes" in error for error in result.errors)
    assert seen == [(1, 1)]
