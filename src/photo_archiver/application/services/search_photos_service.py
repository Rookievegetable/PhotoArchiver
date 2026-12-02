"""Search photos service — B2 搜索/筛选编排.

本服务编排 ``PhotoRepository.search(criteria)``（Protocol 扩展于 B2-2），
返回 ``list[Photo]`` DTO 返 Presentation 层。无 SQL、无 GUI——纯用例编排，
符合 DEP-012/013。

不新建专门 DTO：Photo 已 Domain 实体，跨用例直接持引用合规（与 B1
DetectDuplicatesService 同模式；无序列化落地故无冗余）。
"""

from collections.abc import Sequence
from uuid import UUID

from loguru import logger

from photo_archiver.domain import (
    MatchStatus,
    Photo,
    PhotoSearchCriteria,
    UnmatchedSentinel,
)
from photo_archiver.domain.repositories import PhotoRepository


class SearchPhotosService:
    """Orchestrate photo search over the photo repository.

    The service is a thin coordination layer: the actual filtering logic lives
    in the repository implementation (SQL push-down for SQLite, in-memory
    filtering for InMemory — dual-strategy with consistency guarded by contrast
    tests). The service injects the criteria and logs the result count for
    observability; no business decision is made here.
    """

    def __init__(self, photo_repository: PhotoRepository) -> None:
        """Initialize the service with the photo repository to query.

        Args:
            photo_repository: Persistence target whose ``search`` supplies the
                filtered photos. Must satisfy the Protocol defined in
                ``domain/repositories/photo_repository.py``.
        """
        self._photo_repository = photo_repository

    def execute(
        self,
        criteria: PhotoSearchCriteria,
        *,
        statuses: Sequence[MatchStatus | UnmatchedSentinel] | None = None,
        recognition_run_id: UUID | None = None,
    ) -> list[Photo]:
        """Return photos matching every supplied criterion (AND combination).

        ``statuses`` pushes a multi-state OR down to the repository instead of
        hydrating one result list per state in Presentation. The run axis is an
        input-snapshot intersection and never changes status/person semantics.
        """
        if statuses is None and recognition_run_id is None:
            # Keep the original call shape for light-weight repository test
            # doubles that only implement the original Protocol method.
            results = self._photo_repository.search(criteria)
        else:
            results = self._photo_repository.search(
                criteria,
                statuses=statuses,
                recognition_run_id=recognition_run_id,
            )
        logger.info(
            "SearchPhotosService: person_id={} status={} statuses={} run={} "
            "from={} to={} matched {} photo(s)",
            criteria.person_id,
            criteria.match_status,
            statuses,
            recognition_run_id,
            criteria.captured_from,
            criteria.captured_to,
            len(results),
        )
        return results

    def count_all(self) -> int:
        """Return the full-library count without hydrating a photo list."""
        return self._photo_repository.count_all()

    def count_by_status(
        self,
        criteria: PhotoSearchCriteria,
        *,
        recognition_run_id: UUID | None = None,
    ) -> dict[str, int]:
        """Return all four state counts in one repository aggregation call."""
        counts = self._photo_repository.count_by_status(
            criteria,
            recognition_run_id=recognition_run_id,
        )
        logger.info(
            "SearchPhotosService: status counts person_id={} run={} from={} to={}: {}",
            criteria.person_id,
            recognition_run_id,
            criteria.captured_from,
            criteria.captured_to,
            counts,
        )
        return counts
