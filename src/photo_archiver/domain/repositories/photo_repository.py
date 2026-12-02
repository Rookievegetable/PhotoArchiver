"""Photo repository interface."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from typing import Protocol
from uuid import UUID

from photo_archiver.domain.entities import MatchStatus, Photo
from photo_archiver.domain.value_objects import (
    UNMATCHED,
    PhotoMetadata,
    PhotoPath,
    PhotoSearchCriteria,
    UnmatchedSentinel,
)


class PhotoRepository(Protocol):
    """Define persistence operations for photo entities."""

    def add(self, photo: Photo) -> None:
        """Add a photo entity or replace the existing aggregate with the same id."""

    def remove(self, photo_ids: Sequence[UUID]) -> int:
        """Remove the given photos from the registry; return the removed count.

        ADR-034（D1）：删除仅作用于库内登记——识别结果与归档记录随照片
        级联删除（SQLite 外键既有语义）；**磁盘文件一律不动**（D3）。
        幂等：目标不存在计 0 行，不抛错。InMemory 测试替身不模拟级联——
        级联语义的唯一裁判是真实 SQLite 集成测试。
        """

    def update_metadata(self, photo_id: UUID, metadata: PhotoMetadata | None) -> int:
        """Update only the metadata columns for a photo.

        Phase E E-5 重扫对账（ADR-034 D5）：文件内容变化（mtime/content
        hash 变）时刷新元数据。只更新 metadata 相关列（width / height /
        file_size_bytes / modified_at / content_hash）——**保留** captured_at
        与 created_at 等快照列（ISSUE-019 快照语义：已入库不回填拍摄时刻）。

        Returns:
            The number of rows updated (1 on hit, 0 when the photo id is
            missing). Callers SHOULD treat 0 as a concurrent-removal signal
            rather than silently assuming success.
        """

    def update_capture_time(self, photo_id: UUID, captured_at: datetime | None) -> int:
        """Update only the captured_at column for a photo.

        Phase F F-1（ADR-035）：Issue-019 后历史照片拍摄时刻一次性回填的
        专用通道——与 ``update_metadata`` 对称，只动 captured_at 列
        （metadata_* 与 created_at 等列不动）。

        Returns:
            The number of rows updated (1 on hit, 0 when the photo id is
            missing). Callers SHOULD treat 0 as a concurrent-removal signal.
        """

    def find_by_id(self, photo_id: UUID) -> Photo | None:
        """Find a photo by its domain identifier."""

    def find_by_path(self, path: PhotoPath) -> Photo | None:
        """Find a photo by its path value."""

    def list_all(self) -> list[Photo]:
        """Return all known photos."""

    def list_by_folder_id(self, folder_id: UUID) -> list[Photo]:
        """Return photos belonging to the given folder."""

    def count_all(self) -> int:
        """Return the library photo count without requiring entity hydration.

        SQL-backed repositories override this compatibility fallback with a
        lightweight ``COUNT(*)`` query.
        """
        return len(self.list_all())

    def search(
        self,
        criteria: PhotoSearchCriteria,
        *,
        statuses: Sequence[MatchStatus | UnmatchedSentinel] | None = None,
        recognition_run_id: UUID | None = None,
    ) -> list[Photo]:
        """Return photos matching every supplied criterion (AND combination).

        ``statuses`` is the batch form of ``criteria.match_status``: selected
        states combine by OR while person/date/batch axes remain ANDed. ``None``
        retains the single-status criteria behavior, and an empty sequence is
        an explicit empty result. ``recognition_run_id`` restricts photos to
        that run's input snapshot. Supplying both ``statuses`` and a non-None
        ``criteria.match_status`` is ambiguous and must be rejected.

        All fields of ``criteria`` are optional; an unset field means "no
        constraint on this axis". The empty criteria (all None) matches every
        photo — equivalent to ``list_all`` but routed through the same search
        contract for UI consistency.

        Field semantics:
            person_id: photos linked to this person via a recognition result
                (JOIN recognition_results); status filtering is independent
                — use ``match_status`` to additionally constrain the result status.
            match_status: photos having ≥1 recognition result in this status.
                ``MatchStatus.PENDING/APPROVED/REJECTED`` filter by that status.
                Photos with NO recognition results at all are **excluded** from
                those filters. Pass the ``UNMATCHED`` sentinel (ADR-036 D6) to
                invert the axis: only photos with no recognition results at all.
                Photos returned by a person/match_status query appear exactly
                once each even when they carry multiple recognition rows.
            captured_from / captured_to: inclusive closed interval over
                ``Photo.captured_at``. Photos with NULL ``captured_at`` are
                **excluded** from any date-axis constraint (documented default).

        Returns:
            A list of matching ``Photo`` aggregates ordered by ``created_at``
            then ``id`` for stable presentation. Empty when no photo matches.
        """

    def count_by_status(
        self,
        criteria: PhotoSearchCriteria,
        *,
        recognition_run_id: UUID | None = None,
    ) -> dict[str, int]:
        """Count all four UI states under the shared person/date/batch axes.

        The returned mapping always has ``pending``, ``approved``, ``rejected``
        and ``unmatched`` keys. Each state independently follows ``search``'s
        existential semantics, so a photo with multiple recognition rows may
        contribute to multiple state counts but never more than once to one
        state. SQLite overrides this compatibility fallback with one aggregate
        query that does not hydrate ``Photo`` entities.
        """
        if criteria.match_status is not None:
            raise ValueError("count_by_status expects criteria without match_status")
        statuses = (
            ("pending", MatchStatus.PENDING),
            ("approved", MatchStatus.APPROVED),
            ("rejected", MatchStatus.REJECTED),
            ("unmatched", UNMATCHED),
        )
        counts: dict[str, int] = {}
        for key, status in statuses:
            status_criteria = replace(criteria, match_status=status)
            matches = (
                self.search(
                    status_criteria,
                    recognition_run_id=recognition_run_id,
                )
                if recognition_run_id is not None
                else self.search(status_criteria)
            )
            counts[key] = len(matches)
        return counts

    def list_by_ids(self, photo_ids: Sequence[UUID]) -> list[Photo]:
        """Return the photos with the given ids, preserving input order.

        FILTERED-export id-snapshot channel（显式 ``photo_ids`` 快照）：把调用方
        持有的 id 列表解析为 ``Photo`` 聚合，**不经过** ``search`` 重查。契约：

            dedupe      — 重复输入 id 不得产生重复行（IN 子句语义）；
            input order — 结果按（去重后的）输入顺序返回，而非存储顺序；
            missing     — 库中不存在的 id 静默忽略（快照解析幂等）；
            empty       — 空输入直接返回 ``[]``，不发起查询。

        Default implementation loops ``find_by_id``，最小实现（测试替身）无需
        改动即继承（``add_many`` / ``list_by_photo_ids`` 默认实现先例）。
        SQL-backed repositories SHOULD override with a chunked IN-clause
        push-down（见 ``SQLitePhotoRepository.list_by_ids``）。
        """
        photos: list[Photo] = []
        seen_photo_ids: set[UUID] = set()
        for photo_id in photo_ids:
            if photo_id in seen_photo_ids:
                continue
            seen_photo_ids.add(photo_id)
            photo = self.find_by_id(photo_id)
            if photo is not None:
                photos.append(photo)
        return photos

    def list_duplicate_groups(self) -> list[list[Photo]]:
        """Return groups of photos sharing the same non-null content hash.

        Each inner list contains two or more ``Photo`` aggregates that hashed
        to the same SHA-256 digest, indicating the same underlying file was
        imported more than once. Photos whose ``metadata.content_hash`` is
        ``None`` are excluded from grouping — they predate B1 wiring and are
        handled by the one-time backfill CLI rather than this query.

        Returns:
            A list of duplicate groups. Empty when no content hash appears
            on more than one photo. Group order and intra-group photo order
            are implementation-defined but stable across re-invocation.
        """
