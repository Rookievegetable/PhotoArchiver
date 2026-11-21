"""ExportTask threading tests (Phase 7 Commit 1 — scope contract signatures).

Commit 1 of FEATURE-004 only threads the ``criteria`` parameter through the
export chain (contract: docs/health-check/PHASE_7_SCOPE_CONTRACT_REVISION.md
§3/F5/§6). These tests pin the ExportTask → ExportService call surface:

- a supplied ``criteria`` reaches ``service.export`` verbatim, next to scope;
- the defaults (scope=ALL, criteria=None) keep the pre-Commit-1 call surface
  working for existing callers.

Test-double boundary: the service is a recording stub because the unit under
test is the task's *threading* behavior, not data gathering (the real
ExportService + real exporters are exercised by
tests/integration/export/test_export_e2e.py). What remains real: ExportTask,
the WorkerTask lifecycle (run() → started/progress/completed events), and the
domain objects (ExportScope / PhotoSearchCriteria).
"""

from uuid import UUID, uuid4

from photo_archiver.application.dtos.export import ExportScope
from photo_archiver.domain import PhotoSearchCriteria
from photo_archiver.workers.export_task import ExportTask


class RecordingExportServiceStub:
    """Record the export() call surface without gathering any data."""

    def __init__(self) -> None:
        self.calls: list[
            tuple[object, str, ExportScope, PhotoSearchCriteria | None, list[UUID] | None]
        ] = []

    def export(self, exporter, output_path, scope=ExportScope.ALL, criteria=None, photo_ids=None):  # noqa: ANN001
        self.calls.append((exporter, output_path, scope, criteria, photo_ids))
        return "Exported 0 rows"


class _FakeExporter:
    """Sentinel exporter — the recording service never invokes it."""


def test_export_task_threads_criteria_to_service() -> None:
    """A supplied criteria reaches service.export verbatim, next to scope."""
    service = RecordingExportServiceStub()
    exporter = _FakeExporter()
    criteria = PhotoSearchCriteria(person_id=uuid4())

    task = ExportTask(
        service=service,  # type: ignore[arg-type]
        exporter=exporter,  # type: ignore[arg-type]
        output_path="out/export.csv",
        scope=ExportScope.FILTERED,
        criteria=criteria,
    )
    result = task.run()

    assert result == "Exported 0 rows"
    assert service.calls == [
        (exporter, "out/export.csv", ExportScope.FILTERED, criteria, None),
    ]


def test_export_task_threads_photo_ids_to_service() -> None:
    """A supplied photo_ids snapshot reaches service.export verbatim (FILTERED)."""
    service = RecordingExportServiceStub()
    exporter = _FakeExporter()
    photo_ids = [uuid4(), uuid4()]
    expected_photo_ids = tuple(photo_ids)

    task = ExportTask(
        service=service,  # type: ignore[arg-type]
        exporter=exporter,  # type: ignore[arg-type]
        output_path="out/export.csv",
        scope=ExportScope.FILTERED,
        photo_ids=photo_ids,
    )
    photo_ids.clear()  # queued tasks must own an immutable snapshot
    result = task.run()

    assert result == "Exported 0 rows"
    assert service.calls == [
        (exporter, "out/export.csv", ExportScope.FILTERED, None, expected_photo_ids),
    ]


def test_export_task_empty_photo_ids_tuple_is_forwarded() -> None:
    """An explicit empty tuple is forwarded (legal empty main set) — not None."""
    service = RecordingExportServiceStub()
    exporter = _FakeExporter()

    task = ExportTask(
        service=service,  # type: ignore[arg-type]
        exporter=exporter,  # type: ignore[arg-type]
        output_path="out/export.csv",
        scope=ExportScope.FILTERED,
        photo_ids=(),
    )
    task.run()

    assert service.calls == [
        (exporter, "out/export.csv", ExportScope.FILTERED, None, ()),
    ]


def test_export_task_defaults_keep_legacy_call_surface() -> None:
    """Default construction threads scope=ALL and criteria=None (compat)."""
    service = RecordingExportServiceStub()
    exporter = _FakeExporter()

    task = ExportTask(
        service=service,  # type: ignore[arg-type]
        exporter=exporter,  # type: ignore[arg-type]
        output_path="out/export.csv",
    )
    task.run()

    assert service.calls == [(exporter, "out/export.csv", ExportScope.ALL, None, None)]
