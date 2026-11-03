"""Background worker task primitives and application task wrappers."""

from photo_archiver.workers.application_tasks import (
    ArchivePhotosTask,
    ClusterFacesTask,
    ConfirmImportTask,
    ImportPeopleTask,
    MatchPersonsTask,
    RunRecognitionTask,
    ScanAndRegisterPhotosTask,
    ScanRegisterAnalyzeTask,
)
from photo_archiver.workers.export_task import ClusterFolderExportTask, ExportTask
from photo_archiver.workers.events import (
    TaskCancelled,
    TaskCompleted,
    TaskEvent,
    TaskEventHandler,
    TaskFailed,
    TaskProgress,
    TaskStarted,
)
from photo_archiver.workers.qt_executor import QtWorkerExecutor, QtWorkerRunnable, QtWorkerSignals
from photo_archiver.workers.task import WorkerTask, WorkerTaskCancelled

__all__ = [
    "ArchivePhotosTask",
    "ClusterFacesTask",
    "ClusterFolderExportTask",
    "ExportTask",
    "ConfirmImportTask",
    "ImportPeopleTask",
    "MatchPersonsTask",
    "RunRecognitionTask",
    "QtWorkerExecutor",
    "QtWorkerRunnable",
    "QtWorkerSignals",
    "ScanAndRegisterPhotosTask",
    "ScanRegisterAnalyzeTask",
    "TaskCancelled",
    "TaskCompleted",
    "TaskEvent",
    "TaskEventHandler",
    "TaskFailed",
    "TaskProgress",
    "TaskStarted",
    "WorkerTask",
    "WorkerTaskCancelled",
]
