"""SQLite implementation of the person repository interface."""

from collections.abc import Sequence
from uuid import UUID

from photo_archiver.domain import Person, PersonIdentity, PersonRepository
from photo_archiver.infrastructure.database.sqlite_connection import SQLiteConnectionProvider
from photo_archiver.infrastructure.database.sqlite_mappers import datetime_to_text, person_from_row


class SQLitePersonRepository(PersonRepository):
    """Persist people in SQLite."""

    def __init__(self, connection_provider: SQLiteConnectionProvider) -> None:
        """Initialize the repository with a connection provider."""
        self._connection_provider = connection_provider

    def add(self, person: Person) -> None:
        """Persist a person entity in SQLite using an idempotent upsert by id."""
        with self._connection_provider.connect() as connection:
            connection.execute(
                """
                INSERT INTO people (id, name, identity, department, note, created_at,
                                    roster_order, source_batch_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    identity = excluded.identity,
                    department = excluded.department,
                    note = excluded.note,
                    created_at = excluded.created_at,
                    roster_order = excluded.roster_order,
                    source_batch_id = excluded.source_batch_id
                """,
                (
                    str(person.id),
                    person.name,
                    str(person.identity) if person.identity is not None else None,
                    person.department,
                    person.note,
                    datetime_to_text(person.created_at),  # type: ignore[arg-type]  # guaranteed non-None
                    person.roster_order,
                    str(person.source_batch_id) if person.source_batch_id is not None else None,
                ),
            )

    def find_by_id(self, person_id: UUID) -> Person | None:
        """Find a person by its domain identifier."""
        with self._connection_provider.connect() as connection:
            row = connection.execute("SELECT * FROM people WHERE id = ?", (str(person_id),)).fetchone()
        return person_from_row(row) if row is not None else None

    def apply_historical_backfill(
        self, person_id: UUID, source_batch_id: UUID, roster_order: int | None,
    ) -> int:
        """Stage F 历史回填：COALESCE 保序（已有 roster_order 不覆盖）。"""
        with self._connection_provider.connect() as connection:
            cursor = connection.execute(
                """
                UPDATE people
                SET source_batch_id = ?,
                    roster_order = COALESCE(roster_order, ?)
                WHERE id = ?
                """,
                (str(source_batch_id),
                 roster_order if roster_order is not None else None,
                 str(person_id)),
            )
            return cursor.rowcount

    def remove(self, person_id: UUID) -> int:
        """Remove the person; return 1 when removed, else 0 (idempotent).

        ADR-034（D2）：外键既有语义承担级联——人脸嵌入 CASCADE 删除、识别
        结果归属 SET NULL 为"未知人员"、照片全部保留（F2/F3 实证）。磁盘
        文件一律不动（D3）。
        """
        with self._connection_provider.connect() as connection:
            cursor = connection.execute("DELETE FROM people WHERE id = ?", (str(person_id),))
        return cursor.rowcount

    def find_by_identity(self, identity: PersonIdentity) -> Person | None:
        """Find a person by its external identity."""
        with self._connection_provider.connect() as connection:
            row = connection.execute("SELECT * FROM people WHERE identity = ?", (str(identity),)).fetchone()
        return person_from_row(row) if row is not None else None

    def find_by_name_department(self, name: str, department: str | None) -> Person | None:
        """Find a person by exact normalized name and department (P0-7, D-B2).

        ``department IS ?`` is deliberately NULL-safe so a ``None`` department
        matches stored NULLs as well as any concrete value.
        """
        with self._connection_provider.connect() as connection:
            row = connection.execute(
                "SELECT * FROM people WHERE name = ? AND department IS ?",
                (name, department),
            ).fetchone()
        return person_from_row(row) if row is not None else None

    def list_all(self) -> list[Person]:
        """Return all known people in a stable, roster-aware order.

        Stage A: people with a confirmed ``roster_order`` come first in that
        order; legacy people (``roster_order IS NULL``, stage F will backfill)
        follow in the pre-existing ``created_at, name, id`` order — which also
        breaks ties deterministically (Phase C, LIMIT-005).
        """
        with self._connection_provider.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM people
                ORDER BY CASE WHEN roster_order IS NULL THEN 1 ELSE 0 END,
                         roster_order, created_at, name, id
                """
            ).fetchall()
        return [person_from_row(row) for row in rows]

    def count_all(self) -> int:
        """Return the roster size with a scalar aggregate query."""
        with self._connection_provider.connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS n FROM people").fetchone()
        return int(row["n"])

    def max_roster_order(self) -> int | None:
        """Return the largest confirmed roster order (None when nobody has one)."""
        with self._connection_provider.connect() as connection:
            value = connection.execute("SELECT MAX(roster_order) FROM people").fetchone()[0]
        return value if value is not None else None

    def reorder(self, orders: Sequence[tuple[UUID, int]]) -> int:
        """Persist roster positions in one transaction (stage B drag reorder)."""
        updated = 0
        with self._connection_provider.connect() as connection:
            for person_id, position in orders:
                cursor = connection.execute(
                    "UPDATE people SET roster_order = ? WHERE id = ?",
                    (position, str(person_id)),
                )
                updated += cursor.rowcount
        return updated
