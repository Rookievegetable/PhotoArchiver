"""按簇文件夹导出服务 — 数据处理中心的导出用例（2026-11-03）.

把已人工终审簇的成员照片**复制**（绝不移动）到用户选择的目录，每簇一个
文件夹：``{destination}/簇{ordinal:02d}_{person_name}/{original_name}``。
与既有 ``ArchivePhotosService``（{人名}/{日期} 布局 + ArchiveRecord 台账）
是两条独立通路：

- 本服务面向"所见即所得"的簇文件夹交付，不写 ArchiveRecord——布局不同，
  复用归档台账会污染按 (person, photo) 的归档去重语义；
- 幂等语义 = 目标文件已存在即跳过（重复导出安全）；同一计划内不同照片
  撞名时经 ``ArchiveFileStore.find_available_sibling`` 协商 ``.dup-N`` 名，
  绝不静默丢照片。

全部文件系统触点经 ``ArchiveFileStore`` 端口（DEP §17：application 层
直接 stdlib 文件 I/O 被架构守卫禁止），实现沿用归档执行器的
``FilesystemArchiveFileStore``（.part 原子替换 + 包含性校验）。
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from loguru import logger

from photo_archiver.application.dtos.cluster_results import ApprovedClusterView
from photo_archiver.application.ports.archive_file_store import ArchiveFileStore
from photo_archiver.domain.value_objects.archive_path import sanitize_windows_filename

# 簇文件夹名序号段宽（与聚类页「簇00..36」两位数展示口径一致）。
_ORDINAL_WIDTH = 2


@dataclass(frozen=True, slots=True)
class FolderExportItem:
    """One planned photo copy: source file → target path inside the destination."""

    photo_id: str
    source: Path
    target: Path


@dataclass(frozen=True, slots=True)
class FolderExportPlan:
    """The full copy plan for one export run: per-cluster folders and items."""

    destination: Path
    items: tuple[FolderExportItem, ...]

    @property
    def photo_count(self) -> int:
        """Return how many photos the plan intends to place."""
        return len(self.items)


@dataclass(frozen=True, slots=True)
class FolderExportResult:
    """Outcome summary of one executed export plan."""

    exported: int
    skipped: int
    failed: int
    errors: tuple[str, ...] = ()

    @property
    def total(self) -> int:
        """Return every planned photo (exported + skipped + failed)."""
        return self.exported + self.skipped + self.failed


class ClusterFolderExportService:
    """Copy approved clusters to per-cluster folders under a chosen destination."""

    def __init__(self, file_store: ArchiveFileStore) -> None:
        """Initialize with the filesystem port (same impl as the archive executor)."""
        self._file_store = file_store

    def plan(
        self,
        destination: Path,
        clusters: Sequence[ApprovedClusterView],
    ) -> FolderExportPlan:
        """Build the copy plan: one folder per cluster, deduplicated photo targets.

        文件夹名 = ``簇{ordinal:02d}`` + （人名存在时）``_{person_name}``，
        经 ``sanitize_windows_filename`` 净化（净化结果可能为空——空段回落
        纯序号名，绝不产出空路径段）。计划内不同照片撞目标名时协商
        ``.dup-N`` 兄弟名；快照缺失（photo_path 为空）的照片不入计划。
        """
        items: list[FolderExportItem] = []
        taken: set[Path] = set()
        for cluster in clusters:
            folder = self._cluster_folder_name(cluster)
            for photo in cluster.photos:
                if not photo.path:
                    continue  # 快照缺失：execute 阶段无源可拷，计划期即排除
                target = destination / folder / Path(photo.path).name
                if target in taken:
                    target = self._file_store.find_available_sibling(target, ".dup")
                taken.add(target)
                items.append(FolderExportItem(
                    photo_id=str(photo.photo_id),
                    source=Path(photo.path),
                    target=target,
                ))
        return FolderExportPlan(destination=destination, items=tuple(items))

    def execute(
        self,
        plan: FolderExportPlan,
        progress: Callable[[int, int], None] | None = None,
    ) -> FolderExportResult:
        """Copy every planned item; existing targets are skipped (idempotent).

        逐项独立处理：源缺失 / 包含性校验拒绝 / 复制异常都计为 failed 并
        记录消息，不中断整批（与归档执行器"逐项落账、部分成功"同语义）。
        ``progress(done, total)`` 可选回调供后台任务流式回报。
        """
        exported = skipped = failed = 0
        errors: list[str] = []
        total = plan.photo_count
        for done, item in enumerate(plan.items, start=1):
            if not self._file_store.path_exists(item.source):
                failed += 1
                errors.append(f"{item.source}: 源文件不存在")
            elif self._file_store.path_exists(item.target):
                skipped += 1  # 幂等：重复导出/续导安全
            else:
                problem = self._file_store.verify_target_containment(
                    plan.destination, item.target,
                )
                if problem is not None:
                    failed += 1
                    errors.append(f"{item.target}: {problem}")
                else:
                    try:
                        self._file_store.ensure_parent_directory(item.target)
                        self._file_store.copy_atomically(item.source, item.target)
                        exported += 1
                    except OSError as exc:
                        failed += 1
                        errors.append(f"{item.source} → {item.target}: {exc}")
                        logger.warning("Folder export copy failed: {}", exc)
            if progress is not None:
                progress(done, total)
        return FolderExportResult(
            exported=exported, skipped=skipped, failed=failed,
            errors=tuple(errors),
        )

    @staticmethod
    def _cluster_folder_name(cluster: ApprovedClusterView) -> str:
        """Return the sanitized per-cluster folder name（簇NN[_人名]）."""
        ordinal = f"簇{cluster.ordinal:0{_ORDINAL_WIDTH}d}"
        if cluster.person_name:
            return sanitize_windows_filename(f"{ordinal}_{cluster.person_name}")
        return sanitize_windows_filename(ordinal) or ordinal
