"""Owner-facing selector for exporting one approved clustering generation.

数据工具「导出数据」入口（Owner 2026-11-22）：不再导出通用目录台账，而是
选择一个聚类代际，随后复用数据处理中心的簇导出管线——只复制人工终审通过
且已指派人员的簇照片。对话框自身只做选择与预检，复制仍经
``DataCenterController`` 的 Worker 任务执行。
"""

from collections.abc import Callable, Sequence
from pathlib import Path
from uuid import UUID

from loguru import logger
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from photo_archiver.application.dtos.cluster_results import ApprovedClusterView
from photo_archiver.domain import FaceClusterRun
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.visual_style import (
    ROLE_PRIMARY,
    ROLE_SECONDARY,
    assign_role,
    style_page_subtitle,
    style_page_title,
    style_section_title,
)


class ClusterExportDialog(QDialog):
    """Pick one clustering generation and the folder that receives it."""

    def __init__(
        self,
        runs: Sequence[FaceClusterRun],
        load_clusters: Callable[[UUID], Sequence[ApprovedClusterView]],
        default_output_root: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the generation/target selector with a read-only cluster preview.

        Args:
            runs: Available clustering generations, newest first.
            load_clusters: Approved-cluster loader for the selected generation;
                the returned snapshots are submitted directly on acceptance.
            default_output_root: Initial folder for the directory picker.
        """
        super().__init__(parent)
        self.setWindowTitle(text.CLUSTER_EXPORT_DIALOG_TITLE)
        self.setMinimumWidth(520)
        self._load_clusters = load_clusters
        self._default_output_root = default_output_root
        self._clusters: list[ApprovedClusterView] = []
        self._destination: Path | None = None
        self._build_ui(list(runs))

    def _build_ui(self, runs: list[FaceClusterRun]) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel(text.CLUSTER_EXPORT_DIALOG_TITLE, self)
        style_page_title(title)
        layout.addWidget(title)

        hint = QLabel(text.CLUSTER_EXPORT_HINT, self)
        hint.setWordWrap(True)
        style_page_subtitle(hint)
        layout.addWidget(hint)

        generation_label = QLabel(text.CLUSTER_EXPORT_GENERATION_LABEL, self)
        style_section_title(generation_label)
        layout.addWidget(generation_label)

        self._generation_combo = QComboBox(self)
        self._generation_combo.setMinimumWidth(360)
        for index, run in enumerate(runs):
            if run.id is None:  # pragma: no cover - entity always generates id
                continue
            label = text.CLUSTER_RESULTS_GENERATION_ENTRY.format(
                created_at=run.created_at.strftime("%Y-%m-%d %H:%M")
                if run.created_at is not None else "—",
                status=text.cluster_run_status_label(run.status),
                clusters=run.cluster_count,
                members=run.member_count,
            )
            if index == 0:
                label += text.CLUSTER_RESULTS_GENERATION_LATEST_MARK
            self._generation_combo.addItem(label, run.id)
        layout.addWidget(self._generation_combo)

        target_label = QLabel(text.CLUSTER_EXPORT_TARGET_LABEL, self)
        style_section_title(target_label)
        layout.addWidget(target_label)

        target_row = QHBoxLayout()
        self._target_edit = QLineEdit(self)
        self._target_edit.setPlaceholderText(text.CLUSTER_EXPORT_TARGET_PLACEHOLDER)
        browse_button = QPushButton(text.EXPORT_BROWSE_BUTTON, self)
        assign_role(browse_button, ROLE_SECONDARY)
        browse_button.clicked.connect(self._on_browse)
        target_row.addWidget(self._target_edit, 1)
        target_row.addWidget(browse_button, 0)
        layout.addLayout(target_row)

        self._summary_label = QLabel("", self)
        self._summary_label.setWordWrap(True)
        layout.addWidget(self._summary_label)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        self._buttons.accepted.connect(self._on_accept)
        self._buttons.rejected.connect(self.reject)
        ok_button = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_button = self._buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_button is not None:
            ok_button.setText(text.ACTION_EXPORT_DATA)
            assign_role(ok_button, ROLE_PRIMARY)
        if cancel_button is not None:
            cancel_button.setText(text.PEOPLE_PAGE_CANCEL_BUTTON)
            assign_role(cancel_button, ROLE_SECONDARY)
        layout.addWidget(self._buttons)
        # Wire and populate only after every widget touched by the initial
        # refresh exists; otherwise a failed loader would race construction.
        self._generation_combo.currentIndexChanged.connect(
            self._on_generation_changed,
        )
        self._on_generation_changed(self._generation_combo.currentIndex())

    def _on_generation_changed(self, index: int) -> None:
        """Reload approved clusters and update the exportable summary."""
        run_id = self._generation_combo.itemData(index)
        self._clusters = []
        if not isinstance(run_id, UUID):
            self._summary_label.setText(text.CLUSTER_EXPORT_NO_RUNS)
            self._refresh_accept_state()
            return
        try:
            self._clusters = list(self._load_clusters(run_id))
        except Exception as exc:  # noqa: BLE001 - UI read boundary with visible state
            logger.exception("Cluster export generation read failed")
            self._summary_label.setText(
                text.CLUSTER_EXPORT_LOAD_FAILED.format(detail=exc),
            )
            self._refresh_accept_state()
            return
        self._refresh_summary()
        self._refresh_accept_state()

    def _refresh_summary(self) -> None:
        total_photos = sum(cluster.photo_count for cluster in self._clusters)
        if total_photos <= 0:
            self._summary_label.setText(text.CLUSTER_EXPORT_EMPTY)
            return
        self._summary_label.setText(text.CLUSTER_EXPORT_SUMMARY.format(
            clusters=len(self._clusters), photos=total_photos,
        ))

    def _refresh_accept_state(self) -> None:
        ok_button = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_button is not None:
            ok_button.setEnabled(any(
                cluster.photo_count > 0 for cluster in self._clusters
            ))

    def _on_browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self,
            text.CLUSTER_EXPORT_SELECT_TITLE,
            str(self._default_output_root) if self._default_output_root else "",
        )
        if folder:
            self._target_edit.setText(folder)

    def _on_accept(self) -> None:
        raw = self._target_edit.text().strip()
        if not raw:
            QMessageBox.warning(
                self,
                text.CLUSTER_EXPORT_NO_PATH_TITLE,
                text.CLUSTER_EXPORT_NO_PATH_MESSAGE,
            )
            return
        self._destination = Path(raw)
        self.accept()

    @property
    def selected_run_id(self) -> UUID | None:
        """Return the accepted generation id, or ``None`` before acceptance."""
        data = self._generation_combo.currentData()
        return data if isinstance(data, UUID) else None

    @property
    def clusters(self) -> list[ApprovedClusterView]:
        """Return the approved clusters selected at acceptance time."""
        return list(self._clusters)

    @property
    def destination(self) -> Path | None:
        """Return the validated destination folder, or ``None`` before accept."""
        return self._destination
