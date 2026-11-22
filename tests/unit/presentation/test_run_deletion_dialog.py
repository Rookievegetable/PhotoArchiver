"""按识别运行删除对话框 + 名册页入口的界面测试（批次删除功能 D1~D7/D10）.

覆盖：

- 名单对话框：默认 A3 披露、A1 模式切换文案、硬阻断禁用执行按钮、
  知悉勾选门控确认按钮（取消持默认焦点）；
- 照片对话框：级联披露、purge 勾选警告、空快照空态、硬阻断禁用执行；
- 名册页：两个「删除该运行…」按钮随运行选择启停；来源批次标签带
  创建时间与状态（D10——同名批次不可再混淆）。

服务为真实应用服务 + 真实 SQLite（与服务层测试同构），不弹模态。
"""

from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QDialogButtonBox, QPushButton

from photo_archiver.app.repositories import build_sqlite_repositories
from photo_archiver.application.dtos import (
    RunPeopleDeletionPreview,
    RunPhotosDeletionPreview,
    RunPhotosDeletionResult,
    RunRecordDeletionPreview,
    RunRecordDeletionResult,
)
from photo_archiver.application.services import (
    ClusterResultsService,
    DeletePersonService,
    DeleteRunRecordService,
    ListPersonsService,
    ListRecognitionRunsService,
    ManagePeopleService,
    RosterClusterStatsService,
)
from photo_archiver.domain.entities.import_batch import ImportBatch
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.views.people_admin_page import PeopleAdminPage
from photo_archiver.presentation.views.run_deletion_dialog import (
    RunPeopleDeletionDialog,
    RunPhotosDeletionDialog,
    RunRecordDeletionDialog,
)

_PEOPLE_BLOCKED = RunPeopleDeletionPreview(
    run_found=True, run_created_at=None, run_status="completed",
    cluster_count=2, decision_count=2,
    person_ids=(uuid4(), uuid4()), people_names=("人员甲", "人员乙"),
    embedding_count=0, recognition_count=2, assignment_count=2,
    sample_count=3, archive_count=1, ground_truth_count=1,
    blocked_reasons=("归档记录", "GT 裁定", "样本库"),
)
_PEOPLE_FREE = RunPeopleDeletionPreview(
    run_found=True, run_created_at=None, run_status="completed",
    cluster_count=2, decision_count=2,
    person_ids=(uuid4(), uuid4()), people_names=("人员甲", "人员乙"),
    embedding_count=0, recognition_count=2, assignment_count=2,
    sample_count=0, archive_count=0, ground_truth_count=0,
)
_PHOTOS_BLOCKED = RunPhotosDeletionPreview(
    run_found=True, run_created_at=None, run_status="completed",
    photo_count=2, recognition_count=2, archive_count=1,
    observation_count=2, sample_count=3, member_count=2,
    other_run_snapshot_count=0, cluster_count=2, decision_count=2,
    ground_truth_count=1, blocked_reasons=("归档记录",),
)
_PHOTOS_FREE = RunPhotosDeletionPreview(
    run_found=True, run_created_at=None, run_status="completed",
    photo_count=2, recognition_count=2, archive_count=0,
    observation_count=2, sample_count=0, member_count=2,
    other_run_snapshot_count=1, cluster_count=2, decision_count=2,
    ground_truth_count=0,
)


class _StubPeopleService:
    """预览可编排的名单删除服务替身（对话框纯展示，不执行）。"""

    def __init__(self, preview: RunPeopleDeletionPreview) -> None:
        self._preview = preview

    def preview(self, _run_id):
        return self._preview


class _StubPhotosService:
    """预览可编排的照片删除服务替身（对话框纯展示，不执行）。"""

    def __init__(self, preview: RunPhotosDeletionPreview) -> None:
        self._preview = preview
        self.commands: list = []

    def preview(self, _run_id):
        return self._preview


    def execute(self, command):
        self.commands.append(command)
        return RunPhotosDeletionResult(
            requested=2, removed=2, missing=0, recognition_cascade=0,
            archive_cascade=0, observation_cascade=0, sample_cascade=0,
            member_cascade=0, other_run_snapshot_cascade=0,
            unassigned_decisions=0, clusters_recounted=0,
            generations_purged=1, ground_truth_orphaned=0,
            run_removed=1 if command.delete_run_record else 0,
        )


_RECORD_BLOCKED = RunRecordDeletionPreview(
    run_found=True, run_created_at=None, run_status="completed",
    photo_count=2, generation_count=1, cluster_count=2, decision_count=2,
    ground_truth_count=0, observation_count=0, snapshot_count=2,
    blocked_reasons=("该运行仍有 2 张照片登记——请先使用「删除该运行照片…」"
                    "清理照片及其级联数据",),
)
_RECORD_FREE = RunRecordDeletionPreview(
    run_found=True, run_created_at=None, run_status="completed",
    photo_count=0, generation_count=1, cluster_count=2, decision_count=2,
    ground_truth_count=0, observation_count=0, snapshot_count=0,
)
_RECORD_GONE = RunRecordDeletionPreview(
    run_found=False, run_created_at=None, run_status="",
    photo_count=0, generation_count=0, cluster_count=0, decision_count=0,
    ground_truth_count=0, observation_count=0, snapshot_count=0,
)


class _StubRecordService:
    """预览/执行可编排的记录清理服务替身（对话框纯展示 + 执行断言）。"""

    def __init__(self, preview: RunRecordDeletionPreview) -> None:
        self._preview = preview
        self.executed_run_ids: list = []

    def preview(self, _run_id):
        return self._preview

    def execute(self, command):
        self.executed_run_ids.append(command.run_id)
        return RunRecordDeletionResult(
            run_removed=1, generations_purged=1, decision_cascade=2,
            observation_cascade=0, snapshot_cascade=0,
        )


def _ok_button(dialog) -> QPushButton:
    return dialog._buttons.button(QDialogButtonBox.StandardButton.Ok)


# ── 名单对话框 ──────────────────────────────────────────────────────────


def test_people_dialog_blocks_execution_on_evidence(qtbot) -> None:
    """D5 硬阻断：阻断原因展示 + 知悉勾选与执行按钮禁用。"""
    dialog = RunPeopleDeletionDialog(
        _StubPeopleService(_PEOPLE_BLOCKED), "run-1", "2026-10-28 17:07 · 已完成",
    )
    qtbot.addWidget(dialog)
    assert _ok_button(dialog).isEnabled() is False
    assert dialog._aware_checkbox.isEnabled() is False
    assert "归档记录" in dialog._blocked_label.text()


def test_people_dialog_gates_ok_on_aware_checkbox(qtbot) -> None:
    """知悉勾选前确认按钮禁用；勾选后启用（A3 默认披露）。"""
    dialog = RunPeopleDeletionDialog(
        _StubPeopleService(_PEOPLE_FREE), "run-1", "2026-10-28 17:07 · 已完成",
    )
    qtbot.addWidget(dialog)
    assert _ok_button(dialog).isEnabled() is False
    dialog._aware_checkbox.setChecked(True)
    assert _ok_button(dialog).isEnabled() is True
    assert "人员甲" in dialog._impact_label.text()


def test_people_dialog_unassign_mode_switches_impact(qtbot) -> None:
    """A1 模式：展示解除匹配语义且不受硬阻断约束。"""
    dialog = RunPeopleDeletionDialog(
        _StubPeopleService(_PEOPLE_BLOCKED), "run-1", "2026-10-28 17:07 · 已完成",
    )
    qtbot.addWidget(dialog)
    dialog._unassign_mode.setChecked(True)
    assert "解除" in dialog._impact_label.text()
    # A1 不删除证据——阻断解除，可勾选知悉并执行
    assert dialog._aware_checkbox.isEnabled() is True
    assert dialog._blocked_label.isVisibleTo(dialog) is False


# ── 照片对话框 ──────────────────────────────────────────────────────────


def test_photos_dialog_blocks_execution_on_evidence(qtbot) -> None:
    """D5 硬阻断：归档记录非空 → 执行按钮与知悉勾选禁用。"""
    dialog = RunPhotosDeletionDialog(
        _StubPhotosService(_PHOTOS_BLOCKED), "run-1", "2026-10-28 17:07 · 已完成",
    )
    qtbot.addWidget(dialog)
    assert _ok_button(dialog).isEnabled() is False
    assert dialog._aware_checkbox.isEnabled() is False


def test_photos_dialog_purge_toggle_shows_warning(qtbot) -> None:
    """B2 勾选：先披露代际与决策行的级联删除，再允许执行。"""
    dialog = RunPhotosDeletionDialog(
        _StubPhotosService(_PHOTOS_FREE), "run-1", "2026-10-28 17:07 · 已完成",
    )
    qtbot.addWidget(dialog)
    assert dialog._purge_warning.isVisibleTo(dialog) is False
    dialog._aware_checkbox.setChecked(True)
    assert _ok_button(dialog).isEnabled() is True
    dialog._purge_checkbox.setChecked(True)
    assert dialog._purge_warning.isVisibleTo(dialog) is True
    assert "决策行" in dialog._purge_warning.text()
    assert "2" in dialog._purge_warning.text()  # 簇数/决策数进入披露文案


def test_photos_dialog_empty_snapshot_shows_explicit_empty_state(qtbot) -> None:
    """历史运行无快照：明确空态，执行按钮禁用（不静默 no-op）。"""
    empty = RunPhotosDeletionPreview(
        run_found=True, run_created_at=None, run_status="completed",
        photo_count=0, recognition_count=0, archive_count=0,
        observation_count=0, sample_count=0, member_count=0,
        other_run_snapshot_count=0, cluster_count=0, decision_count=0,
        ground_truth_count=0,
    )
    dialog = RunPhotosDeletionDialog(_StubPhotosService(empty), "run-1", "历史运行")
    qtbot.addWidget(dialog)
    assert "快照" in dialog._impact_label.text()
    assert _ok_button(dialog).isEnabled() is False


# ── 合并模式（追加轮 22：照片库批次入口＝B+C 一次确认）─────────────────


def test_photos_dialog_combined_mode_switches_text_and_hides_purge(qtbot) -> None:
    """合并模式：标题/按钮切批次语义、purge 复选框隐藏、披露并入影响行。"""
    dialog = RunPhotosDeletionDialog(
        _StubPhotosService(_PHOTOS_FREE), "run-1", "2026-10-28 17:07 · 已完成",
        delete_run_record=True,
    )
    qtbot.addWidget(dialog)
    assert dialog.windowTitle() == text.RUN_DELETE_BATCH_DIALOG_TITLE
    assert _ok_button(dialog).text() == text.RUN_DELETE_BATCH_BUTTON
    assert not dialog._purge_checkbox.isVisibleTo(dialog)
    assert "识别运行记录将删除" in dialog._impact_label.text()


def test_photos_dialog_combined_mode_executes_record_deletion(qtbot) -> None:
    """合并模式确认：命令携带 delete_run_record=True 且 purge 强制置位。"""
    from photo_archiver.application.commands.deletion import DeleteRunPhotosCommand

    service = _StubPhotosService(_PHOTOS_FREE)
    dialog = RunPhotosDeletionDialog(
        service, "run-1", "2026-10-28 17:07 · 已完成",
        delete_run_record=True,
    )
    qtbot.addWidget(dialog)
    dialog._aware_checkbox.setChecked(True)
    dialog._on_confirm()
    assert dialog.result() == dialog.DialogCode.Accepted
    assert len(service.commands) == 1
    command = service.commands[0]
    assert isinstance(command, DeleteRunPhotosCommand)
    assert command.delete_run_record is True
    assert command.purge_cluster_generations is True
    assert "识别运行记录已删除" in dialog.last_message()


# ── 记录清理对话框（功能 C，追加轮 21）─────────────────────────────────


def test_record_dialog_blocks_execution_while_photos_registered(qtbot) -> None:
    """照片仍在登记 → 阻断原因展示 + 知悉勾选与执行按钮禁用。"""
    dialog = RunRecordDeletionDialog(
        _StubRecordService(_RECORD_BLOCKED), "run-1", "2026-10-28 17:07 · 已完成",
    )
    qtbot.addWidget(dialog)
    assert _ok_button(dialog).isEnabled() is False
    assert dialog._aware_checkbox.isEnabled() is False
    assert "删除该运行照片" in dialog._blocked_label.text()


def test_record_dialog_gates_ok_on_aware_checkbox(qtbot) -> None:
    """知悉勾选前确认按钮禁用；勾选后启用并披露残留代际/决策计数。"""
    service = _StubRecordService(_RECORD_FREE)
    dialog = RunRecordDeletionDialog(
        service, "run-1", "2026-10-28 17:07 · 已完成",
    )
    qtbot.addWidget(dialog)
    assert _ok_button(dialog).isEnabled() is False
    assert "残留聚类代际 1 个" in dialog._impact_label.text()
    assert "身份决策 2 条" in dialog._impact_label.text()

    dialog._aware_checkbox.setChecked(True)
    assert _ok_button(dialog).isEnabled() is True

    dialog._on_confirm()
    assert dialog.result() == dialog.DialogCode.Accepted
    assert service.executed_run_ids == ["run-1"]
    assert "残留代际 1 个" in dialog.last_message()
    assert "决策 2 条级联清除" in dialog.last_message()


def test_record_dialog_unknown_run_shows_empty_state(qtbot) -> None:
    """运行不存在（已被删除）→ 空态文案 + 执行按钮禁用。"""
    dialog = RunRecordDeletionDialog(
        _StubRecordService(_RECORD_GONE), "run-1", "2026-10-28 17:07 · 已完成",
    )
    qtbot.addWidget(dialog)
    assert "没有任何可删除的对象" in dialog._impact_label.text()
    assert _ok_button(dialog).isEnabled() is False


# ── 名册页入口 + D10 标签 ───────────────────────────────────────────────


def _page(tmp_path: Path):
    repositories = build_sqlite_repositories(tmp_path / "run_delete_page.db")
    delete_person = DeletePersonService(
        repositories.people, repositories.photos, repositories.recognition,
        repositories.face_embeddings,
        assignment_repository=repositories.cluster_assignments,
        sample_repository=repositories.person_face_samples,
    )
    page = PeopleAdminPage(
        ManagePeopleService(repositories.people, repositories.import_batches),
        ListPersonsService(repositories.people),
        delete_person,
        RosterClusterStatsService(
            repositories.face_clusters,
            repositories.face_observations,
            repositories.cluster_assignments,
        ),
    )
    return page, repositories


def _data_page(tmp_path: Path):
    """数据中心页（Owner 2026-11-22 迁移主线·阶段 2）：记录清理入口所在页。"""
    from unittest.mock import Mock

    from photo_archiver.presentation.controllers.data_center_controller import (
        DataCenterController,
    )
    from photo_archiver.presentation.views.data_processing_page import (
        DataProcessingPage,
    )

    repositories = build_sqlite_repositories(tmp_path / "run_delete_data_page.db")
    delete_run_record = DeleteRunRecordService(
        repositories.recognition_runs, repositories.face_observations,
        repositories.face_clusters, repositories.cluster_assignments,
        repositories.calibration_annotations,
    )
    controller = DataCenterController(
        cluster_results=ClusterResultsService(
            repositories.recognition_runs,
            repositories.face_observations,
            repositories.face_clusters,
        ),
        folder_export=Mock(),
        list_recognition_runs=ListRecognitionRunsService(
            repositories.recognition_runs,
        ),
    )
    page = DataProcessingPage(controller, None, delete_run_record=delete_run_record)
    return page, repositories


def test_data_page_run_delete_button_disabled_without_runs(qtbot, tmp_path) -> None:
    """无特征数据时删除入口禁用；有运行且服务注入后可用（不静默无响应）。"""
    page, repositories = _data_page(tmp_path)
    qtbot.addWidget(page)
    assert page._delete_run_record_button.isEnabled() is False
    assert page._cluster_run_button.isEnabled() is False

    from photo_archiver.domain import RecognitionRun

    repositories.recognition_runs.add_run(RecognitionRun(parameters={}))
    page.refresh_clustering()
    assert page._cluster_run_button.isEnabled() is True
    assert page._delete_run_record_button.isEnabled() is True


def test_page_batch_label_carries_time_and_status(qtbot, tmp_path) -> None:
    """D10：来源批次标签 = 文件名 · 创建时间 · 状态（同名批次可区分）。"""
    page, repositories = _page(tmp_path)
    qtbot.addWidget(page)
    repositories.import_batches.add_batch(ImportBatch(
        file_name="名单_test.txt", file_hash="h", source_type="txt",
        status="confirmed", created_at=datetime(2026, 10, 28, 9, 30),
    ))
    page.refresh()
    labels = [
        page._batch_combo.itemText(index)
        for index in range(page._batch_combo.count())
    ]
    matching = [label for label in labels if "名单_test.txt" in label]
    assert matching, labels
    assert matching[0].startswith("名单_test.txt · 2026-10-28 09:30 · 已确认")


def test_import_batch_entry_label_disambiguates_same_names() -> None:
    """同名批次因时间/状态差异可区分（D10 的动机用例）。"""
    first = text.import_batch_entry_label(
        "名单_test.txt", datetime(2026, 10, 28, 9, 30), "confirmed", 36,
    )
    second = text.import_batch_entry_label(
        "名单_test.txt", datetime(2026, 10, 28, 10, 0), "draft", 0,
    )
    assert first != second
    assert "草稿" in second
    assert "（36 人）" in first
