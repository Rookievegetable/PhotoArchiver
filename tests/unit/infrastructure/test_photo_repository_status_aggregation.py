"""Multi-state search and aggregate-count parity with legacy single-state search."""

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from photo_archiver.app.repositories import build_sqlite_repositories
from photo_archiver.domain import (
    UNMATCHED,
    MatchStatus,
    Person,
    Photo,
    PhotoPath,
    PhotoSearchCriteria,
    RecognitionResult,
    RecognitionRun,
    RunPhotoSnapshot,
)
from photo_archiver.infrastructure.database import sqlite_photo_repository as module


def _photo(name: str, created_at: datetime) -> Photo:
    return Photo(
        path=PhotoPath(f"photos/{name}.jpg"),
        original_name=f"{name}.jpg",
        captured_at=created_at,
        created_at=created_at,
    )


def _seed(tmp_path: Path) -> SimpleNamespace:
    repos = build_sqlite_repositories(tmp_path / "status-aggregation.db")
    alice = Person(name="Alice")
    bob = Person(name="Bob")
    repos.people.add(alice)
    repos.people.add(bob)

    other = _photo("other", datetime(2024, 1, 5))
    multi = _photo("multi", datetime(2024, 1, 10))
    unmatched = _photo("unmatched", datetime(2024, 1, 15))
    rejected = _photo("rejected", datetime(2024, 1, 20))
    old_unmatched = _photo("old-unmatched", datetime(2023, 12, 31))
    for photo in (other, multi, unmatched, rejected, old_unmatched):
        repos.photos.add(photo)

    def result(photo: Photo, person: Person, status: MatchStatus) -> None:
        row = RecognitionResult(photo_id=photo.id, confidence=0.8, person_id=person.id)
        if status is MatchStatus.APPROVED:
            row.approve()
        elif status is MatchStatus.REJECTED:
            row.reject()
        repos.recognition.add(row)

    # Multiple rows of one state must not inflate a count. This photo also
    # legitimately contributes to both pending and approved independently.
    result(multi, alice, MatchStatus.PENDING)
    result(multi, alice, MatchStatus.APPROVED)
    result(multi, alice, MatchStatus.APPROVED)
    result(rejected, alice, MatchStatus.REJECTED)
    result(rejected, bob, MatchStatus.PENDING)
    result(other, bob, MatchStatus.APPROVED)

    run = RecognitionRun(parameters={})
    repos.recognition_runs.add_run(run)
    repos.recognition_runs.add_run_photos(
        run.id,
        [
            RunPhotoSnapshot(run.id, photo.id, str(photo.path.raw_path), photo.captured_at)
            for photo in (multi, unmatched, rejected)
        ],
    )
    return SimpleNamespace(
        repos=repos,
        alice=alice,
        bob=bob,
        other=other,
        multi=multi,
        unmatched=unmatched,
        rejected=rejected,
        old_unmatched=old_unmatched,
        run=run,
    )


def _legacy_counts(world: SimpleNamespace, criteria: PhotoSearchCriteria, run_id=None):
    counts: dict[str, int] = {}
    for key, status in (
        ("pending", MatchStatus.PENDING),
        ("approved", MatchStatus.APPROVED),
        ("rejected", MatchStatus.REJECTED),
        ("unmatched", UNMATCHED),
    ):
        matches = world.repos.photos.search(
            PhotoSearchCriteria(
                person_id=criteria.person_id,
                match_status=status,
                captured_from=criteria.captured_from,
                captured_to=criteria.captured_to,
            ),
            recognition_run_id=run_id,
        )
        counts[key] = len(matches)
    return counts


@pytest.mark.parametrize("mode", ["axes", "dates", "person", "run", "person-run"])
def test_aggregate_counts_match_each_legacy_single_status_query(
    tmp_path: Path,
    mode: str,
) -> None:
    world = _seed(tmp_path)
    person_id = world.alice.id if mode in {"person", "person-run"} else None
    run_id = world.run.id if mode in {"run", "person-run"} else None
    criteria = PhotoSearchCriteria(
        person_id=person_id,
        captured_from=datetime(2024, 1, 1) if mode == "dates" else None,
        captured_to=datetime(2024, 1, 31, 23, 59, 59) if mode == "dates" else None,
    )

    counts = world.repos.photos.count_by_status(
        criteria,
        recognition_run_id=run_id,
    )

    assert counts == _legacy_counts(world, criteria, run_id)
    if mode == "axes":
        assert counts == {"pending": 2, "approved": 2, "rejected": 1, "unmatched": 2}
    if mode == "person":
        # Person + non-approved remains a same-record contradiction even though
        # Alice has pending/rejected rows and the library has unmatched photos.
        assert counts == {"pending": 0, "approved": 1, "rejected": 0, "unmatched": 0}
    if mode == "run":
        assert counts == {"pending": 2, "approved": 1, "rejected": 1, "unmatched": 1}


def test_aggregate_uses_one_connection_and_hydrates_no_photo_entities(
    tmp_path: Path,
    monkeypatch,
) -> None:
    world = _seed(tmp_path)
    repository = world.repos.photos
    connect = Mock(wraps=repository._connection_provider.connect)
    monkeypatch.setattr(repository._connection_provider, "connect", connect)
    monkeypatch.setattr(
        module,
        "photo_from_row",
        Mock(side_effect=AssertionError("counts must not hydrate Photo entities")),
    )

    assert repository.count_by_status(PhotoSearchCriteria()) == {
        "pending": 2,
        "approved": 2,
        "rejected": 1,
        "unmatched": 2,
    }
    assert connect.call_count == 1


def test_multi_state_single_query_matches_union_without_duplicates_and_stable_order(
    tmp_path: Path,
) -> None:
    world = _seed(tmp_path)
    repository = world.repos.photos
    statuses = (MatchStatus.PENDING, MatchStatus.APPROVED)
    legacy_union: list[Photo] = []
    seen = set()
    for status in statuses:
        for photo in repository.search(PhotoSearchCriteria(match_status=status)):
            if photo.id not in seen:
                seen.add(photo.id)
                legacy_union.append(photo)

    connect = Mock(wraps=repository._connection_provider.connect)
    repository._connection_provider.connect = connect
    results = repository.search(PhotoSearchCriteria(), statuses=statuses)

    assert connect.call_count == 1
    assert {photo.id for photo in results} == {photo.id for photo in legacy_union}
    assert len(results) == len({photo.id for photo in results}) == 3
    assert [photo.original_name for photo in results] == [
        "other.jpg",
        "multi.jpg",
        "rejected.jpg",
    ]


def test_multi_state_person_date_and_run_axes_keep_and_or_semantics(tmp_path: Path) -> None:
    world = _seed(tmp_path)
    repository = world.repos.photos

    locked = repository.search(
        PhotoSearchCriteria(person_id=world.alice.id),
        statuses=(MatchStatus.PENDING, MatchStatus.APPROVED, UNMATCHED),
    )
    assert [photo.original_name for photo in locked] == ["multi.jpg"]

    scoped = repository.search(
        PhotoSearchCriteria(captured_from=datetime(2024, 1, 1)),
        statuses=(MatchStatus.PENDING, UNMATCHED),
        recognition_run_id=world.run.id,
    )
    assert [photo.original_name for photo in scoped] == [
        "multi.jpg",
        "unmatched.jpg",
        "rejected.jpg",
    ]


def test_explicit_empty_statuses_returns_empty_without_opening_connection(tmp_path: Path) -> None:
    world = _seed(tmp_path)
    repository = world.repos.photos
    repository._connection_provider.connect = Mock(
        side_effect=AssertionError("empty state set must not query the full library"),
    )

    assert repository.search(PhotoSearchCriteria(), statuses=()) == []


def test_lightweight_library_counts(tmp_path: Path, monkeypatch) -> None:
    world = _seed(tmp_path)
    monkeypatch.setattr(
        module,
        "photo_from_row",
        Mock(side_effect=AssertionError("COUNT(*) must not hydrate photos")),
    )

    assert world.repos.photos.count_all() == 5
    assert world.repos.people.count_all() == 2
