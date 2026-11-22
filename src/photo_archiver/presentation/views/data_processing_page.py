"""数据处理中心常驻页（2026-11-03，替代原审核中心页）.

Owner 裁决与演进：审核队列整体移除（批量确认已覆盖其职责）；已人工终审
通过（最新决策行 status=confirmed）的簇承载"数据出口"职责。展示形式
2.9.16 二轮裁决（Owner 2026-11-04）：**两级浏览**——进入页面只见分组
（文件夹卡片墙），点击分组进入组内照片缩略图墙，点击缩略图看高清详情
（复用照片库 PhotoWall 管线：PhotoListModel + PhotoThumbnailDelegate +
PhotoDetailDialog）。导出＝按簇复制到所选目录（照片复制不移动、重名跳过），
始终作用于当前代际全部簇。

布局契约::

    [📁 图标] 数据处理中心
             副标题（簇数/照片数统计）
    [聚类代际 ▾]                      [导出全部簇（N 张）]
    QStackedWidget:
      0 分组视图：QListWidget#GroupGrid 文件夹卡片（图标+簇NN 人名+N 张）
      1 照片视图：[‹ 返回分组] [组名 · N 张] + QListView#PhotoWall 缩略图墙
      2 空态卡片：尚无已终审簇 → 引导去人员与分组
"""

from uuid import UUID

from loguru import logger
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QListView,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from photo_archiver.application.dtos.cluster_results import (
    ApprovedClusterView,
)
from photo_archiver.application.services.cluster_folder_export_service import (
    FolderExportResult,
)
from photo_archiver.domain import Photo
from photo_archiver.presentation import visual_style
from photo_archiver.presentation.controllers.data_center_controller import (
    DataCenterController,
)
from photo_archiver.presentation.controllers.photo_list_controller import (
    PhotoListController,
)
from photo_archiver.presentation.ui_text import (
    CLUSTER_PAGE_RUN_ENTRY,
    DATA_CENTER_BACK_BUTTON,
    DATA_CENTER_CLUSTER_EMPTY,
    DATA_CENTER_CLUSTER_NAME,
    DATA_CENTER_CLUSTER_NAME_UNNAMED,
    DATA_CENTER_CLUSTER_PHOTOS,
    DATA_CENTER_EMPTY_ACTION,
    DATA_CENTER_EMPTY_DETAIL,
    DATA_CENTER_EMPTY_TITLE,
    DATA_CENTER_ERROR_DETAIL,
    DATA_CENTER_ERROR_TITLE,
    DATA_CENTER_EXPORT_BUTTON,
    DATA_CENTER_EXPORT_BUTTON_COUNTED,
    DATA_CENTER_EXPORT_SUMMARY,
    DATA_CENTER_EXPORT_SUMMARY_TITLE,
    DATA_CENTER_REFRESH_BUTTON,
    DATA_CENTER_RETRY_BUTTON,
    DATA_CENTER_RUN_LABEL,
    DATA_CENTER_RUN_NONE,
    DATA_CENTER_SUBTITLE,
    DATA_CENTER_TITLE,
    cluster_run_status_label,
)
from photo_archiver.presentation.views.empty_state import EmptyState
from photo_archiver.presentation.views.photo_list_delegate import (
    PhotoThumbnailDelegate,
)
from photo_archiver.presentation.views.photo_list_model import (
    PHOTO_ID_ROLE,
    STATUS_BADGE_ROLE,
    THUMBNAIL_ROLE,
    PhotoListModel,
)
from photo_archiver.presentation.visual_style import (
    ROLE_SECONDARY,
    ROLE_SUCCESS,
    assign_label_icon,
    assign_role,
    style_empty_state_card,
    style_page_subtitle,
    style_page_title,
    token,
)

# 组卡角色数据：值 = ApprovedClusterView 在 self._clusters 中的行号。
_GROUP_ROW_ROLE = Qt.ItemDataRole.UserRole + 1

# 分组卡片网格与照片墙的几何（照片墙与主窗口照片库同一单元格尺寸）。
_GROUP_GRID_CELL = QSize(212, 132)
_WALL_CELL = QSize(184, 202)


class DataProcessingPage(QWidget):
    """Two-level browser of human-confirmed clusters with per-cluster export."""

    #: 用户点击导出按钮且当前代际存在已终审簇（窗口槽负责目录选择与提交）。
    export_requested = Signal()
    people_requested = Signal()

    def __init__(
        self,
        controller: DataCenterController,
        photo_list_controller: PhotoListController | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize the page with its read/export controller.

        Args:
            controller: approved-cluster reads + folder-export submission.
            photo_list_controller: shared PhotoListController（缩略图管线复用
                ——``thumbnail_loaded`` 信号与 ``status_badges``/``load_thumbnail``
                能力）；``None`` 时缩略图/角标静默缺席（最小测试上下文），
                墙面退化为文件名列表，绝不因缺源而不可用。
        """
        super().__init__(parent)
        self._controller = controller
        self._photo_services = photo_list_controller
        self._clusters: list[ApprovedClusterView] = []
        self._current_cluster: ApprovedClusterView | None = None
        self._photos_by_id: dict[UUID, Photo] = {}
        self._busy = False
        self._wall_model = PhotoListModel(parent=self)
        self._build_ui()
        if self._photo_services is not None:
            # 缩略图管线：后台加载完成后仅刷新本墙面的对应格（photo_id 寻址，
            # 与主窗口照片墙的多连接共存安全）。
            self._photo_services.thumbnail_loaded.connect(
                self._wall_model.set_thumbnail,
            )

    # ---- UI construction ----

    def _build_ui(self) -> None:
        """Lay out the header, generation/export toolbar, and two-level views."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)

        header = QWidget(self)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(12)
        page_icon = QLabel(header)
        assign_label_icon(page_icon, "folder", token("pa-accent-fg"), 22)
        title_block = QWidget(header)
        title_layout = QVBoxLayout(title_block)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(2)
        title = QLabel(DATA_CENTER_TITLE, title_block)
        style_page_title(title)
        self._subtitle = QLabel("", title_block)
        style_page_subtitle(self._subtitle)
        title_layout.addWidget(title)
        title_layout.addWidget(self._subtitle)
        header_layout.addWidget(page_icon)
        header_layout.addWidget(title_block)
        header_layout.addStretch()
        layout.addWidget(header)

        toolbar = QWidget(self)
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        run_label = QLabel(DATA_CENTER_RUN_LABEL, toolbar)
        self._run_combo = QComboBox(toolbar)
        self._run_combo.setMinimumWidth(280)
        self._run_combo.currentIndexChanged.connect(self._on_run_changed)
        toolbar_layout.addWidget(run_label)
        toolbar_layout.addWidget(self._run_combo)
        toolbar_layout.addStretch()
        self._refresh_button = QPushButton(DATA_CENTER_REFRESH_BUTTON, toolbar)
        self._refresh_button.clicked.connect(self.refresh)
        assign_role(self._refresh_button, ROLE_SECONDARY)
        toolbar_layout.addWidget(self._refresh_button)
        self._export_button = QPushButton(DATA_CENTER_EXPORT_BUTTON, toolbar)
        self._export_button.clicked.connect(self._on_export_clicked)
        assign_role(self._export_button, ROLE_SUCCESS)
        self._export_button.setEnabled(False)
        toolbar_layout.addWidget(self._export_button)
        layout.addWidget(toolbar)

        self._views = QStackedWidget(self)
        self._views.addWidget(self._build_groups_view())  # index 0: 分组视图
        self._views.addWidget(self._build_photos_view())  # index 1: 照片视图
        self._views.addWidget(self._build_empty_view())  # index 2: 全局空态
        self._views.addWidget(self._build_error_view())  # index 3: 读取失败/重试
        layout.addWidget(self._views, 1)

    def _build_groups_view(self) -> QWidget:
        """Build the folder-card grid（进入页面默认视图，只展示分组）."""
        self._group_list = QListWidget(self)
        self._group_list.setObjectName("GroupGrid")
        self._group_list.setViewMode(QListWidget.ViewMode.IconMode)
        self._group_list.setFlow(QListWidget.Flow.LeftToRight)
        self._group_list.setWrapping(True)
        self._group_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self._group_list.setUniformItemSizes(True)
        self._group_list.setGridSize(_GROUP_GRID_CELL)
        self._group_list.setSpacing(12)
        self._group_list.setIconSize(QSize(36, 36))
        self._group_list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._group_list.itemClicked.connect(self._on_group_clicked)
        self._group_list.itemActivated.connect(self._on_group_activated)
        return self._group_list

    def _build_photos_view(self) -> QWidget:
        """Build the per-cluster thumbnail wall（点分组进入）."""
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        back_row = QHBoxLayout()
        self._back_button = QPushButton(DATA_CENTER_BACK_BUTTON, page)
        self._back_button.clicked.connect(self._show_groups)
        assign_role(self._back_button, ROLE_SECONDARY)
        back_row.addWidget(self._back_button)
        self._cluster_title = QLabel("", page)
        back_row.addSpacing(8)
        back_row.addWidget(self._cluster_title)
        back_row.addStretch()
        layout.addLayout(back_row)

        self._wall = QListView(page)
        self._wall.setObjectName("PhotoWall")  # 与照片库同一墙面 QSS
        self._wall.setModel(self._wall_model)
        self._wall.setViewMode(QListView.ViewMode.IconMode)
        self._wall.setFlow(QListView.Flow.LeftToRight)
        self._wall.setWrapping(True)
        self._wall.setResizeMode(QListView.ResizeMode.Adjust)
        self._wall.setUniformItemSizes(True)
        self._wall.setGridSize(_WALL_CELL)
        self._wall.setSpacing(8)
        self._wall.setItemDelegate(PhotoThumbnailDelegate(self._wall))
        self._wall.setMouseTracking(True)
        self._wall.activated.connect(self._on_photo_double_clicked)

        self._wall_stack = QStackedWidget(page)
        self._wall_stack.addWidget(self._wall)  # index 0: 缩略图墙
        cluster_empty = QWidget(page)
        style_empty_state_card(cluster_empty)
        empty_layout = QVBoxLayout(cluster_empty)
        empty_label = QLabel(DATA_CENTER_CLUSTER_EMPTY, cluster_empty)
        empty_label.setWordWrap(True)
        empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(empty_label)
        self._wall_stack.addWidget(cluster_empty)  # index 1: 该簇无照片
        layout.addWidget(self._wall_stack, 1)
        return page

    def _build_empty_view(self) -> QWidget:
        """Build the generation-empty state with a clear recovery action."""
        self._empty_state = EmptyState(
            DATA_CENTER_EMPTY_TITLE,
            DATA_CENTER_EMPTY_DETAIL,
            icon_name="people",
            action_text=DATA_CENTER_EMPTY_ACTION,
            parent=self,
        )
        self._empty_state.action_requested.connect(self.people_requested.emit)
        return self._empty_state

    def _build_error_view(self) -> QWidget:
        """Build an inline read-failure surface whose action retries in place."""
        self._error_state = EmptyState(
            DATA_CENTER_ERROR_TITLE,
            icon_name="folder",
            action_text=DATA_CENTER_RETRY_BUTTON,
            parent=self,
        )
        self._error_state.action_requested.connect(self.refresh)
        return self._error_state

    def _show_error(self, error: Exception) -> None:
        logger.exception("Data processing page read failed: {}", error)
        self._clusters = []
        self._group_list.clear()
        self._wall_model.load_photos([])
        self._subtitle.setText(DATA_CENTER_SUBTITLE.format(cluster_count=0, photo_count=0))
        self._export_button.setEnabled(False)
        self._error_state.set_detail(
            DATA_CENTER_ERROR_DETAIL.format(detail=str(error) or type(error).__name__),
        )
        self._views.setCurrentIndex(3)

    # ---- Public protocol (window wiring) ----

    def refresh(self) -> None:
        """Reload generations and clusters while preserving a valid selection."""
        try:
            self._reload_runs()
            self._reload_clusters()
        except Exception as error:  # noqa: BLE001 - UI read boundary with retry
            self._show_error(error)

    def set_busy(self, busy: bool) -> None:
        """Gray the export entry while any window task runs（窗口任务联动）."""
        self._busy = busy
        self._refresh_button.setEnabled(not busy)
        if self._error_state.action_button is not None:
            self._error_state.action_button.setEnabled(not busy)
        self._export_button.setEnabled(
            not busy and self._total_photo_count() > 0,
        )

    @property
    def current_clusters(self) -> list[ApprovedClusterView]:
        """Expose the displayed clusters for the window's export flow."""
        return list(self._clusters)

    def show_export_summary(self, result: FolderExportResult) -> None:
        """Report one finished export run with an honest result severity."""
        message = DATA_CENTER_EXPORT_SUMMARY.format(
            exported=result.exported,
            skipped=result.skipped,
            failed=result.failed,
        ) + "".join(f"\n· {error}" for error in result.errors[:5]) + (
            "…" if len(result.errors) > 5 else ""
        )
        report = QMessageBox.warning if result.failed or result.errors else QMessageBox.information
        report(self, DATA_CENTER_EXPORT_SUMMARY_TITLE, message)

    # ---- Internals: generation / cluster loading ----

    def _reload_runs(self) -> None:
        """Reload generations, retaining the current id when it still exists."""
        selected = self._run_combo.currentData()
        self._run_combo.blockSignals(True)
        self._run_combo.clear()
        runs = self._controller.list_runs()
        if not runs:
            self._run_combo.addItem(DATA_CENTER_RUN_NONE, None)
        for run in runs:
            label = self._run_label(run)
            self._run_combo.addItem(label, run.id)
        if selected is not None:
            selected_index = self._run_combo.findData(selected)
            if selected_index >= 0:
                self._run_combo.setCurrentIndex(selected_index)
        self._run_combo.blockSignals(False)

    @staticmethod
    def _run_label(run) -> str:
        """Return the combo label for one generation（与照片库运行下拉同语言）.

        注意实体差异：这里是 ``FaceClusterRun``（聚类代际），脸数用
        ``member_count``——照片库下拉的 ``face_count`` 属 ``RecognitionRun``，
        抄错字段曾在进入页面时抛 AttributeError 把导航拦在概览（2.9.16 实测）。
        """
        return CLUSTER_PAGE_RUN_ENTRY.format(
            created_at=run.created_at.strftime("%Y-%m-%d %H:%M")
            if run.created_at is not None else "—",
            status=cluster_run_status_label(run.status),
            faces=run.member_count,
        )

    def _reload_clusters(self) -> None:
        """Re-query the selected generation's approved clusters and rebuild."""
        run_id = self._run_combo.currentData()
        if run_id is None:
            self._clusters = []
        else:
            self._clusters = self._controller.list_approved_clusters(run_id)
        self._rebuild_group_cards()

    def _total_photo_count(self) -> int:
        """Return the exportable photo total used by every enabled-state path."""
        return sum(cluster.photo_count for cluster in self._clusters)

    def _rebuild_group_cards(self) -> None:
        """Render one folder card per approved cluster（不展示照片）."""
        self._group_list.clear()
        has_content = bool(self._clusters)
        total_photos = self._total_photo_count()
        for row, cluster in enumerate(self._clusters):
            item = QListWidgetItem(
                visual_style.fluent_icon("folder"),
                self._cluster_card_text(cluster),
            )
            item.setData(_GROUP_ROW_ROLE, row)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            item.setToolTip(self._cluster_card_text(cluster).replace("\n", " "))
            self._group_list.addItem(item)
        self._subtitle.setText(DATA_CENTER_SUBTITLE.format(
            cluster_count=len(self._clusters), photo_count=total_photos,
        ))
        self._export_button.setEnabled(
            not self._busy and bool(self._clusters) and total_photos > 0,
        )
        self._export_button.setText(self._export_button_text(total_photos))
        self._views.setCurrentIndex(2 if not has_content else 0)

    @staticmethod
    def _cluster_card_text(cluster: ApprovedClusterView) -> str:
        """Return the folder card text（簇NN\\n人名\\nN 张照片）."""
        name = DATA_CENTER_CLUSTER_NAME.format(
            ordinal=cluster.ordinal,
            person=cluster.person_name if cluster.person_name else "",
        ) if cluster.person_name else DATA_CENTER_CLUSTER_NAME_UNNAMED.format(
            ordinal=cluster.ordinal,
        )
        return f"{name}\n{DATA_CENTER_CLUSTER_PHOTOS.format(count=cluster.photo_count)}"

    @staticmethod
    def _cluster_title_text(
        cluster: ApprovedClusterView,
        resolved_count: int | None = None,
    ) -> str:
        """Return the photos-view header using the resolved wall count."""
        name = DATA_CENTER_CLUSTER_NAME.format(
            ordinal=cluster.ordinal,
            person=cluster.person_name if cluster.person_name else "",
        ) if cluster.person_name else DATA_CENTER_CLUSTER_NAME_UNNAMED.format(
            ordinal=cluster.ordinal,
        )
        count = cluster.photo_count if resolved_count is None else resolved_count
        return f"{name} · {DATA_CENTER_CLUSTER_PHOTOS.format(count=count)}"

    @staticmethod
    def _export_button_text(photo_count: int) -> str:
        """Return the export button label (plain when there is nothing to count)."""
        if photo_count <= 0:
            return DATA_CENTER_EXPORT_BUTTON
        return DATA_CENTER_EXPORT_BUTTON_COUNTED.format(count=photo_count)

    # ---- Internals: two-level navigation ----

    def _show_groups(self) -> None:
        """Back to the folder-card grid."""
        self._views.setCurrentIndex(0 if self._clusters else 2)

    def _on_group_activated(self, item: QListWidgetItem) -> None:
        """Open on Enter; the preceding click already handles double-click."""
        if self._views.currentIndex() == 0:
            self._on_group_clicked(item)

    def _on_group_clicked(self, item: QListWidgetItem) -> None:
        """Open the clicked cluster's thumbnail wall."""
        row = item.data(_GROUP_ROW_ROLE)
        if not isinstance(row, int) or not (0 <= row < len(self._clusters)):
            return
        cluster = self._clusters[row]
        self._current_cluster = cluster
        photos: list[Photo] = []
        photo_ids: list[UUID] = []
        try:
            for approved in cluster.photos:
                photo = self._controller.photo_for(approved.photo_id)
                if photo is None or photo.id is None:
                    continue
                photos.append(photo)
                photo_ids.append(photo.id)
        except Exception as error:  # noqa: BLE001 - UI read boundary with retry
            self._show_error(error)
            return
        self._cluster_title.setText(self._cluster_title_text(cluster, len(photos)))
        self._photos_by_id = dict(zip(photo_ids, photos))
        self._wall_model.load_photos(photos)
        if self._photo_services is not None:
            if photo_ids:
                self._wall_model.set_status_badges(
                    self._photo_services.status_badges(photo_ids),
                )
            for photo_id, photo in zip(photo_ids, photos):
                self._photo_services.load_thumbnail(photo_id, photo.path.raw_path)
        self._wall_stack.setCurrentIndex(0 if photos else 1)
        self._views.setCurrentIndex(1)

    def _on_photo_double_clicked(self, index) -> None:  # noqa: ANN001
        """Open the read-only detail dialog（高清加载在对话框内按需进行）."""
        if not hasattr(index, "data"):
            return
        photo_id = index.data(PHOTO_ID_ROLE)
        photo = self._photos_by_id.get(photo_id) if isinstance(photo_id, UUID) else None
        if photo is None:
            return
        from photo_archiver.presentation.views.photo_detail_dialog import (
            PhotoDetailDialog,  # 局部导入避免窗口↔页面循环依赖
        )

        PhotoDetailDialog(
            photo,
            badge=index.data(STATUS_BADGE_ROLE),
            thumbnail_path=index.data(THUMBNAIL_ROLE),
            parent=self.window(),
        ).exec()

    # ---- Internals: toolbar ----

    def _on_run_changed(self, _index: int) -> None:
        """Switch generations on combo change（无代际时保持空态）."""
        try:
            self._reload_clusters()
        except Exception as error:  # noqa: BLE001 - UI read boundary with retry
            self._show_error(error)

    def _on_export_clicked(self) -> None:
        """Emit the export request when the current generation has clusters."""
        if self._busy or self._total_photo_count() <= 0:
            return
        self.export_requested.emit()
