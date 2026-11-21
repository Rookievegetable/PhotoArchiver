"""Tests for the PhotoRepository.list_by_ids id-snapshot contract.

核验 FILTERED 导出的显式 photo_ids 快照通道所需的按 id 批量解析（契约见
``PhotoRepository.list_by_ids`` docstring）：

- SQLite 下推：500 参数分块 IN 查询（ADR-029 先例），收集后按（去重后的）
  输入顺序恢复结果——分块查询各自按 ``created_at, id`` 序返回，不能直接拼接；
- Protocol 默认实现（循环 ``find_by_id``）：去重、保输入顺序、缺失忽略、
  空输入不查询——最小测试替身继承默认实现本身（``add_many`` /
  ``list_by_photo_ids`` 默认实现先例）；
- 对照测试：同数据同输入（含重复 id、乱序、缺失 id、>500 分块边界）两实现
  产出完全一致——沿 test_list_by_photo_ids.py / test_photo_repository_search.py
  双实现对照模式。

Test-double boundary：替身仅是默认实现的宿主，被测对象是两个 ``list_by_ids``
实现；What remains real：真实 SQLite 仓储 + 真实 schema + 真实 domain 实体。
SQLite 测试数据按真实外键关系 seed（photos.folder_id → folders(id)）——
Folder → Photo，禁关闭 foreign_keys 绕过。
"""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from photo_archiver.domain import Folder, Photo, PhotoPath, PhotoRepository
from photo_archiver.infrastructure.database.sqlite_connection import (
    SQLiteConnectionProvider,
)
from photo_archiver.infrastructure.database.sqlite_folder_repository import (
    SQLiteFolderRepository,
)
from photo_archiver.infrastructure.database.sqlite_photo_repository import (
    SQLitePhotoRepository,
)

_CHUNK_BOUNDARY_SIZE = 501  # _SQLITE_PARAMETER_CHUNK(500) + 1 → 恰跨一个分块


# ── Default-implementation host (minimal Protocol fake) ──────────────────────


class _DefaultFindLoopPhotoRepository(PhotoRepository):
    """Minimal repo exercising the Protocol-default list_by_ids (find_by_id loop)."""

    def __init__(self) -> None:
        self._photos: list[Photo] = []

    def add(self, photo: Photo) -> None:
        self._photos.append(photo)

    def find_by_id(self, photo_id: UUID) -> Photo | None:
        return next((p for p in self._photos if p.id == photo_id), None)


# ── SQLite stack（FK-honest seeding：Folder → Photo）──────────────────────────


@dataclass
class _SQLiteStack:
    """Real photo repository over one fresh SQLite database, plus FK-honest seeds.

    Schema 外键（002_split_create_ddl.py）：photos.folder_id → folders(id)。
    seed 顺序必须 Folder → Photo。每个 stack 复用一个 folder（folders 表有
    UNIQUE(raw_path, path_base) 约束，真实 schema 的常规数据形状）。
    """

    folders: SQLiteFolderRepository
    photos: SQLitePhotoRepository
    _folder: Folder | None = None

    def seed_photo(self) -> Photo:
        """Seed one (shared) Folder → Photo pair and return the Photo."""
        if self._folder is None:
            self._folder = Folder(path=PhotoPath("photos"), total_photos=1)
            self.folders.add(self._folder)
        photo = Photo(
            path=PhotoPath(f"photos/{uuid4().hex}.jpg"),
            folder_id=self._folder.id,
            original_name=uuid4().hex,
        )
        self.photos.add(photo)
        return photo


@pytest.fixture()
def stack(tmp_path: Path) -> _SQLiteStack:
    """Provide real repositories over one fresh SQLite database."""
    provider = SQLiteConnectionProvider(tmp_path / "test.db")
    provider.initialize_schema()
    return _SQLiteStack(
        folders=SQLiteFolderRepository(provider),
        photos=SQLitePhotoRepository(provider),
    )


# ── SQLite list_by_ids ────────────────────────────────────────────────────────


def test_sqlite_returns_photos_in_input_order(stack: _SQLiteStack) -> None:
    """结果按输入顺序返回，而非存储顺序（created_at, id）。"""
    photo_a = stack.seed_photo()
    photo_b = stack.seed_photo()
    photo_c = stack.seed_photo()

    got = stack.photos.list_by_ids([photo_c.id, photo_a.id, photo_b.id])

    assert [p.id for p in got] == [photo_c.id, photo_a.id, photo_b.id]


def test_sqlite_dedupes_and_ignores_missing_ids(stack: _SQLiteStack) -> None:
    """重复 id 不产生重复行（IN 语义）；缺失 id 静默忽略。"""
    photo_a = stack.seed_photo()
    photo_b = stack.seed_photo()
    stack.seed_photo()  # photo_c — 不在请求集合内
    missing_id = uuid4()

    got = stack.photos.list_by_ids([photo_b.id, missing_id, photo_a.id, photo_b.id])

    assert [p.id for p in got] == [photo_b.id, photo_a.id]


def test_sqlite_empty_input_returns_empty_without_query(stack: _SQLiteStack) -> None:
    """空集合：不开连接直接返回空。"""
    stack.seed_photo()

    assert stack.photos.list_by_ids([]) == []


def test_sqlite_default_and_sqlite_implementations_agree(stack: _SQLiteStack) -> None:
    """对照：默认实现（find_by_id 循环）与 SQLite 分块 IN 下推产出一致。

    输入乱序 + 重复 + 缺失 id——两实现都必须去重、保（去重后的）输入顺序、
    忽略缺失，产出完全相同的列表。
    """
    photo_a = stack.seed_photo()
    photo_b = stack.seed_photo()
    photo_c = stack.seed_photo()
    photo_d = stack.seed_photo()
    default_repo = _DefaultFindLoopPhotoRepository()
    for photo in (photo_a, photo_b, photo_c, photo_d):
        default_repo.add(photo)
        stack.photos.add(photo)  # 幂等 upsert by id — 同一聚合

    query = [photo_c.id, uuid4(), photo_a.id, photo_d.id, photo_c.id]  # 乱序+重复+缺失

    from_default = default_repo.list_by_ids(query)
    from_sqlite = stack.photos.list_by_ids(query)

    assert [p.id for p in from_default] == [p.id for p in from_sqlite]
    assert [p.id for p in from_sqlite] == [photo_c.id, photo_a.id, photo_d.id]


def test_sqlite_chunk_boundary_beyond_500_photo_ids(stack: _SQLiteStack) -> None:
    """501 个 photo id（恰跨 500 参数分块边界）全量返回且保输入顺序。"""
    folder = Folder(path=PhotoPath("photos"), total_photos=_CHUNK_BOUNDARY_SIZE)
    stack.folders.add(folder)
    photos: list[Photo] = []
    for _ in range(_CHUNK_BOUNDARY_SIZE):
        photo = Photo(
            path=PhotoPath(f"photos/{uuid4().hex}.jpg"),
            folder_id=folder.id,
            original_name=uuid4().hex,
        )
        stack.photos.add(photo)
        photos.append(photo)

    shuffled_ids = [p.id for p in reversed(photos)]  # 乱序输入（含跨分块）
    got = stack.photos.list_by_ids(shuffled_ids)

    assert [p.id for p in got] == shuffled_ids
