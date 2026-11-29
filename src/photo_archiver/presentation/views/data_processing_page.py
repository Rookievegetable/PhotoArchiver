"""识别与复核常驻页——聚类与终审工作台（Owner 2026-11-22 迁移主线）.

演进：审核中心退役（2.9.16）→ 已终审簇两级浏览 → Owner 2026-11-22 裁决
（聚类与终审迁移主线）：**聚类与终审功能自人员与分组页迁入本页**。2.9.26
（Owner：批次与代际上下文整理）：页面标题与导航统一为「识别与复核」，UI
分**两个清楚的区域**——

- **新建聚类**：特征数据（识别批次）+ 人员名单范围 + 运行按钮 + 记录删
  除入口。两个选择器只决定**新运行**的输入（名单口径随聚类命令进代际参
  数快照），不影响已有代际的终审。
- **浏览与复核结果**：聚类代际选择器 + 代内全部簇两级浏览（分组卡片墙 →
  组内缩略图墙 → 高清详情，复用照片库 PhotoWall 管线）+「打开该代际终审
  工作台」+ 刷新。终审使用的名单范围以**该代际的参数快照**为准（缺失/
  无效/批次已删时要求显式选择，绝不静默回落全部名单——
  :mod:`photo_archiver.presentation.roster_snapshot`）。

布局契约::

    [📁 图标] 识别与复核
             副标题（簇数/照片数统计）
    ┌ 新建聚类 ────────────────────────────────────────────┐
    │ 特征数据（识别批次）[▾]  人员名单范围 [▾]            │
    │ [▶运行人脸聚类] [删除该运行记录…]（含目标批次提示）   │
    │ 分区说明（两个选择器只决定新运行的输入）              │
    └──────────────────────────────────────────────────────┘
    ┌ 浏览与复核结果 ──────────────────────────────────────┐
    │ 聚类代际 [▾]  [打开该代际终审工作台] [刷新]          │
    │ 分区说明（终审按当前选中代际与其名单快照）           │
    └──────────────────────────────────────────────────────┘
    QStackedWidget:
      0 分组视图：QListWidget#GroupGrid 文件夹卡片（图标+簇NN 人名+N 张）
      1 照片视图：[‹ 返回分组] [组名 · N 张] + QListView#PhotoWall 缩略图墙
      2 空态卡片：尚无可展示的簇 → 页内引导（运行聚类/终审）
      3 读取失败/重试
"""

from uuid import UUID

from loguru import logger
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QListView,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from photo_archiver.application.dtos.cluster_results import (
    ClusterCardView,
)
from photo_archiver.domain import FaceClusterRun, Photo
from photo_archiver.presentation import visual_style
from photo_archiver.presentation.controllers.data_center_controller import (
    DataCenterController,
)
from photo_archiver.presentation.controllers.photo_list_controller import (
    PhotoListController,
)
from photo_archiver.presentation.roster_snapshot import (
    RosterSnapshot,
    resolve_roster_snapshot,
)
from photo_archiver.presentation.ui_text import (
    CLUSTER_PAGE_HINT,
    CLUSTER_PAGE_NO_RUNS,
    CLUSTER_PAGE_RESULTS_BUTTON,
    CLUSTER_PAGE_RUN_BUTTON,
    CLUSTER_PAGE_RUN_ENTRY,
    CLUSTER_PAGE_RUN_LABEL,
    CLUSTER_PAIRING_IGNORED_MARK,
    DATA_CENTER_BACK_BUTTON,
    DATA_CENTER_CLUSTER_EMPTY,
    DATA_CENTER_CLUSTER_NAME,
    DATA_CENTER_CLUSTER_NAME_UNNAMED,
    DATA_CENTER_CLUSTER_PHOTOS,
    DATA_CENTER_DELETE_RUN_TOOLTIP,
    DATA_CENTER_EMPTY_DETAIL,
    DATA_CENTER_EMPTY_TITLE,
    DATA_CENTER_ERROR_DETAIL,
    DATA_CENTER_ERROR_TITLE,
    DATA_CENTER_REFRESH_BUTTON,
    DATA_CENTER_RETRY_BUTTON,
    DATA_CENTER_ROSTER_ALL,
    DATA_CENTER_ROSTER_LABEL,
    DATA_CENTER_CARD_STATUS_AUTO_CONFIRMED,
    DATA_CENTER_CARD_STATUS_CONFIRMED,
    DATA_CENTER_CARD_STATUS_IGNORED,
    DATA_CENTER_CARD_STATUS_SUGGESTED,
    DATA_CENTER_CARD_STATUS_UNMATCHED,
    DATA_CENTER_CARD_STATUS_UNKNOWN,
    DATA_CENTER_RUN_LABEL,
    DATA_CENTER_RUN_NONE,
    DATA_CENTER_SECTION_NEW,
    DATA_CENTER_SECTION_REVIEW,
    DATA_CENTER_SECTION_REVIEW_HINT,
    DATA_CENTER_SUBTITLE,
    DATA_CENTER_TITLE,
    PEOPLE_PAGE_DELETE_RUN_RECORD_BUTTON,
    cluster_run_status_label,
    import_batch_entry_label,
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
from photo_archiver.presentation.views.run_deletion_dialog import (
    RunRecordDeletionDialog,
)
from photo_archiver.presentation.visual_style import (
    ROLE_DANGER,
    ROLE_PRIMARY,
    ROLE_SECONDARY,
    assign_button_icon,
    assign_label_icon,
    assign_role,
    style_card,
    style_empty_state_card,
    style_page_subtitle,
    style_page_title,
    style_section_title,
    token,
)

# 组卡角色数据：值 = ClusterCardView 在 self._clusters 中的行号。
_GROUP_ROW_ROLE = Qt.ItemDataRole.UserRole + 1

# 分组卡片网格与照片墙的几何（照片墙与主窗口照片库同一单元格尺寸）。
_GROUP_GRID_CELL = QSize(212, 132)
_WALL_CELL = QSize(184, 202)


class DataProcessingPage(QWidget):
    """Face-clustering workbench: run card + two-level results browser."""

    #: 用户点击「运行人脸聚类」——窗口负责范围弹窗与任务管线准入。
    cluster_run_requested = Signal()
    #: 用户点击「查看聚类结果」——窗口负责打开配对终审对话框。
    cluster_results_requested = Signal()
    #: 运行记录删除终态——窗口联动刷新其余页面（特征数据下拉/名单标记）。
    run_records_changed = Signal()

    def __init__(
        self,
        controller: DataCenterController,
        photo_list_controller: PhotoListController | None = None,
        *,
        delete_run_record=None,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize the page with its controller and clustering services.

        Args:
            controller: reads（特征数据/名单批次/代际/簇）+ 簇导出提交（供
                数据工具导出弹窗共用）。
            photo_list_controller: shared PhotoListController（缩略图管线复用
                ——``thumbnail_loaded`` 信号与 ``status_badges``/``load_thumbnail``
                能力）；``None`` 时缩略图/角标静默缺席（最小测试上下文），
                墙面退化为文件名列表，绝不因缺源而不可用。
            delete_run_record: 运行级记录清理服务（迁移自人员页聚类卡）；
                ``None`` 时「删除该运行记录…」置灰（最小测试上下文）。
            parent: Optional parent widget.
        """
        super().__init__(parent)
        self._controller = controller
        self._photo_services = photo_list_controller
        self._delete_run_record = delete_run_record
        self._clusters: list[ClusterCardView] = []
        self._current_cluster: ClusterCardView | None = None
        # 聚类代际完整对象缓存（2.9.26：selected_generation/名单快照解析的
        # 上下文权威来源；_reload_runs 每次刷新重建）。
        self._generations: list[FaceClusterRun] = []
        self._photos_by_id: dict[UUID, Photo] = {}
        self._busy = False
        self._last_deletion_message = ""
        self._wall_model = PhotoListModel(parent=self)
        self._build_ui()
        # 构建期即初始化聚类卡下拉与可用性（空态提示/按钮禁用不依赖首次
        # 进入页面的 refresh）——读取失败必须降级到内联错误页，绝不能让异常
        # 逃逸阻断主窗口构建（Owner 2026-11-23 交互审计 P1）。
        try:
            self.refresh_clustering()
        except Exception as error:  # noqa: BLE001 - UI read boundary with retry
            self._show_error(error)
        if self._photo_services is not None:
            # 缩略图管线：后台加载完成后仅刷新本墙面的对应格（photo_id 寻址，
            # 与主窗口照片墙的多连接共存安全）。
            self._photo_services.thumbnail_loaded.connect(
                self._wall_model.set_thumbnail,
            )

    # ---- UI construction ----

    def _build_ui(self) -> None:
        """Lay out the header, the two sections, and the results views.

        2.9.26 两分区：新建聚类卡（新运行输入）与浏览与复核结果卡（代际选
        择 + 终审入口 + 刷新），选择器各归其区、互不混淆。
        """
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

        layout.addWidget(self._build_clustering_card())
        layout.addWidget(self._build_review_card())

        self._views = QStackedWidget(self)
        self._views.addWidget(self._build_groups_view())  # index 0: 分组视图
        self._views.addWidget(self._build_photos_view())  # index 1: 照片视图
        self._views.addWidget(self._build_empty_view())  # index 2: 全局空态
        self._views.addWidget(self._build_error_view())  # index 3: 读取失败/重试
        layout.addWidget(self._views, 1)

    def _build_clustering_card(self) -> QWidget:
        """Build the 新建聚类 card（特征数据/名单范围只决定新运行的输入）.

        页面只发请求信号——运行/终审对话框由主窗口按既有任务管线处理；
        「删除该运行记录…」保留页内弹窗语义（tooltip 与确认内容均携带目标
        识别批次标签）。
        """
        card = QFrame(self)
        style_card(card)
        card_layout = QVBoxLayout(card)
        group_title = QLabel(DATA_CENTER_SECTION_NEW, card)
        style_section_title(group_title)
        card_layout.addWidget(group_title)

        # 两行布局（1200px 窗口宽度约束：单行「双下拉+多按钮」会顶破最小
        # 宽度）——第一行＝选择器，第二行＝动作。
        selector_row = QHBoxLayout()
        selector_row.addWidget(QLabel(CLUSTER_PAGE_RUN_LABEL, card))
        self._cluster_run_combo = QComboBox(card)
        self._cluster_run_combo.setMinimumWidth(280)
        # 切换特征数据 → 运行/删除记录可用性随锚点变化。
        self._cluster_run_combo.currentIndexChanged.connect(
            self._on_cluster_selection_changed,
        )
        selector_row.addWidget(self._cluster_run_combo)
        selector_row.addSpacing(16)
        selector_row.addWidget(QLabel(DATA_CENTER_ROSTER_LABEL, card))
        self._roster_combo = QComboBox(card)
        self._roster_combo.setMinimumWidth(220)
        # 名单口径仅随聚类命令进快照（新运行输入），不联动已渲染内容
        # （与人员页批次筛选不联动统计的既有口径一致）。
        selector_row.addWidget(self._roster_combo)
        selector_row.addStretch()
        card_layout.addLayout(selector_row)

        action_row = QHBoxLayout()
        self._cluster_run_button = QPushButton(CLUSTER_PAGE_RUN_BUTTON, card)
        self._cluster_run_button.clicked.connect(self.cluster_run_requested.emit)
        assign_role(self._cluster_run_button, ROLE_PRIMARY)
        assign_button_icon(self._cluster_run_button, "play", token("pa-accent-text"))
        action_row.addWidget(self._cluster_run_button)
        self._delete_run_record_button = QPushButton(
            PEOPLE_PAGE_DELETE_RUN_RECORD_BUTTON, card,
        )
        self._delete_run_record_button.clicked.connect(
            self._on_delete_run_record_clicked,
        )
        assign_role(self._delete_run_record_button, ROLE_DANGER)
        assign_button_icon(
            self._delete_run_record_button, "delete", token("pa-danger-text"),
        )
        action_row.addWidget(self._delete_run_record_button)
        action_row.addStretch()
        card_layout.addLayout(action_row)

        hint = QLabel(CLUSTER_PAGE_HINT, card)
        hint.setWordWrap(True)
        style_page_subtitle(hint)
        card_layout.addWidget(hint)
        self._cluster_hint = QLabel("", card)
        self._cluster_hint.setWordWrap(True)
        card_layout.addWidget(self._cluster_hint)
        return card

    def _build_review_card(self) -> QWidget:
        """Build the 浏览与复核结果 card（代际驱动浏览与终审）.

        「打开该代际终审工作台」＝当前选中聚类代际的目标终审入口；复核按
        该代际的名单参数快照执行（缺失/无效时在对话框内要求显式选择）。
        """
        card = QFrame(self)
        style_card(card)
        card_layout = QVBoxLayout(card)
        group_title = QLabel(DATA_CENTER_SECTION_REVIEW, card)
        style_section_title(group_title)
        card_layout.addWidget(group_title)

        toolbar = QWidget(card)
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        run_label = QLabel(DATA_CENTER_RUN_LABEL, toolbar)
        self._run_combo = QComboBox(toolbar)
        self._run_combo.setMinimumWidth(280)
        self._run_combo.currentIndexChanged.connect(self._on_run_changed)
        toolbar_layout.addWidget(run_label)
        toolbar_layout.addWidget(self._run_combo)
        toolbar_layout.addSpacing(16)
        self._cluster_results_button = QPushButton(CLUSTER_PAGE_RESULTS_BUTTON, card)
        self._cluster_results_button.clicked.connect(
            self.cluster_results_requested.emit,
        )
        assign_role(self._cluster_results_button, ROLE_PRIMARY)
        assign_button_icon(
            self._cluster_results_button, "view", token("pa-accent-text"),
        )
        toolbar_layout.addWidget(self._cluster_results_button)
        toolbar_layout.addStretch()
        self._refresh_button = QPushButton(DATA_CENTER_REFRESH_BUTTON, toolbar)
        self._refresh_button.clicked.connect(self.refresh)
        assign_role(self._refresh_button, ROLE_SECONDARY)
        toolbar_layout.addWidget(self._refresh_button)
        card_layout.addWidget(toolbar)

        hint = QLabel(DATA_CENTER_SECTION_REVIEW_HINT, card)
        hint.setWordWrap(True)
        style_page_subtitle(hint)
        card_layout.addWidget(hint)
        return card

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
        """Build the empty state with in-page guidance（不再外跳人员页）."""
        self._empty_state = EmptyState(
            DATA_CENTER_EMPTY_TITLE,
            DATA_CENTER_EMPTY_DETAIL,
            icon_name="folder",
            parent=self,
        )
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
        self._error_state.set_detail(
            DATA_CENTER_ERROR_DETAIL.format(detail=str(error) or type(error).__name__),
        )
        self._views.setCurrentIndex(3)

    # ---- Public protocol (window wiring) ----

    def refresh(self, preferred_generation_id: UUID | None = None) -> None:
        """Reload combos, generations and clusters while keeping selections.

        ``preferred_generation_id``（2.9.26）：聚类任务终态传入新代际 id——
        存在时优先选中（新代际即时成为浏览目标）；普通手动刷新传缺省
        ``None``，保留用户当前选择。
        """
        try:
            self._reload_runs(preferred_generation_id)
            self._reload_clusters()
            self.refresh_clustering()
        except Exception as error:  # noqa: BLE001 - UI read boundary with retry
            self._show_error(error)

    def set_busy(self, busy: bool) -> None:
        """Gray the card and toolbar entries while any window task runs."""
        self._busy = busy
        self._refresh_button.setEnabled(not busy)
        if self._error_state.action_button is not None:
            self._error_state.action_button.setEnabled(not busy)
        self._render_cluster_availability()

    # ---- Clustering card（新建聚类区：仅决定新运行的输入） ----

    def refresh_clustering(self) -> None:
        """Reload the feature-run and roster selectors plus availability.

        选择按 id 锚定（刷新后保持合理当前选择）；无运行时按钮禁用并给出
        明确空态文案。扫描/聚类终态与进入页面时均须重读（运行下拉停在构建
        期空态的既有教训）。
        """
        self._refresh_run_combo()
        self._refresh_roster_combo()
        self._render_cluster_availability()

    def selected_recognition_run_id(self) -> UUID | None:
        """Return the recognition run id behind the feature-data selector.

        仅「新建聚类」区的输入口径——与结果浏览的代际选择无关。
        """
        data = self._cluster_run_combo.currentData()
        return data if isinstance(data, UUID) else None

    def selected_roster_batch_id(self) -> UUID | None:
        """Return the selected roster scope（新建聚类区的名单口径）.

        「全部名单」返回 ``None``＝全库名单（新运行的建议生成回退全库口
        径）；指定导入批次返回其 id。**只随新聚类命令进参数快照**，不覆
        盖任何已有代际的快照。
        """
        data = self._roster_combo.currentData()
        return data if isinstance(data, UUID) else None

    def selected_generation(self) -> FaceClusterRun | None:
        """Return the full FaceClusterRun behind the generation selector.

        2.9.26：浏览与复核区的上下文权威对象（``id``/``recognition_run_id``/
        ``parameters`` 快照齐全）——终审工作台按它打开（识别运行锚点 +
        初始代际 + 名单快照解析）。
        """
        selected = self._run_combo.currentData()
        if not isinstance(selected, UUID):
            return None
        for run in self._generations:
            if run.id == selected:
                return run
        return None

    def selected_generation_roster_snapshot(self) -> RosterSnapshot:
        """Resolve the selected generation's roster scope（四态表，绝不静默全库）.

        字段存在且为 ``None``＝全部名单；有效批次＝该批次；缺失/不可解析/
        批次已删＝REQUIRES_SELECTION（由终审对话框要求显式选择）。
        """
        generation = self.selected_generation()
        parameters = generation.parameters if generation is not None else None
        return resolve_roster_snapshot(parameters, self.roster_scope_options())

    def roster_scope_options(self) -> tuple[tuple[UUID | None, str], ...]:
        """Return the available roster scopes（(batch_id, 展示名) 元组序列）.

        「全部名单」不在此列——由快照 ALL 态或覆盖选择器的显式项表达。
        """
        scopes: list[tuple[UUID | None, str]] = []
        for summary in self._controller.list_roster_batches():
            scopes.append((
                summary.batch.id,
                import_batch_entry_label(
                    summary.batch.file_name,
                    summary.batch.created_at,
                    summary.batch.status,
                    summary.person_count,
                ),
            ))
        return tuple(scopes)

    def last_deletion_message(self) -> str:
        """Return the last successful run-record deletion message (window status)."""
        return self._last_deletion_message

    def _refresh_run_combo(self) -> None:
        """Refill the feature-data selector, preserving the current run id."""
        selected = self.selected_recognition_run_id()
        self._cluster_run_combo.blockSignals(True)
        self._cluster_run_combo.clear()
        for run in self._controller.list_recognition_runs():
            self._cluster_run_combo.addItem(
                CLUSTER_PAGE_RUN_ENTRY.format(
                    created_at=run.created_at.strftime("%Y-%m-%d %H:%M")
                    if run.created_at is not None else "—",
                    status=cluster_run_status_label(run.status),
                    faces=run.face_count,
                ),
                run.id,
            )
        self._cluster_run_combo.blockSignals(False)
        if selected is not None:
            # findData 对值相等但非同一实例的 UUID 不可靠（QVariant 比较），
            # 用值扫描保持刷新后的当前选择（人员页同教训）。
            for index in range(self._cluster_run_combo.count()):
                if self._cluster_run_combo.itemData(index) == selected:
                    self._cluster_run_combo.setCurrentIndex(index)
                    break

    def _refresh_roster_combo(self) -> None:
        """Refill the roster selector（全部名单 + 各导入批次），保留当前选择."""
        selected = self.selected_roster_batch_id()
        self._roster_combo.blockSignals(True)
        self._roster_combo.clear()
        self._roster_combo.addItem(DATA_CENTER_ROSTER_ALL, None)
        for summary in self._controller.list_roster_batches():
            # 与人员页批次筛选同源同格式（D10：同名批次须带时间与状态区分）。
            self._roster_combo.addItem(
                import_batch_entry_label(
                    summary.batch.file_name,
                    summary.batch.created_at,
                    summary.batch.status,
                    summary.person_count,
                ),
                summary.batch.id,
            )
        self._roster_combo.blockSignals(False)
        restore = 0  # 批次已消失（被删除）→ 回落「全部名单」
        if selected is not None:
            for index in range(self._roster_combo.count()):
                if self._roster_combo.itemData(index) == selected:
                    restore = index
                    break
        self._roster_combo.setCurrentIndex(restore)

    def _render_cluster_availability(self) -> None:
        """Enable run on a selected feature run; review needs a generation.

        2.9.26 门控口径拆分：运行/删除记录＝新建聚类区（按特征数据选择）；
        终审工作台＝浏览与复核区（按**当前选中聚类代际**，与新建聚类区的
        选择无关）。忙碌门控两者共用（Owner 2026-11-23 交互审计语义不变）。
        """
        run_id = self.selected_recognition_run_id()
        self._cluster_run_button.setEnabled(not self._busy and run_id is not None)
        has_generation = self.selected_generation() is not None
        # Owner 2026-11-23 交互审计：终审入口纳入忙碌门控——对话框内的
        # 「生成建议」是写入操作，忙时打开会绕过任务互斥（对话框保留只读
        # 查看路径的既有语义由协调器准入兜底）。
        self._cluster_results_button.setEnabled(not self._busy and has_generation)
        # 记录清理入口：无选中运行 / 服务未注入时禁用（不静默无响应）。
        self._delete_run_record_button.setEnabled(
            not self._busy and run_id is not None and self._delete_run_record is not None
        )
        label = self._selected_run_label()
        self._delete_run_record_button.setToolTip(
            DATA_CENTER_DELETE_RUN_TOOLTIP.format(label=label)
            if run_id is not None else ""
        )
        self._cluster_hint.setText(
            "" if run_id is not None else CLUSTER_PAGE_NO_RUNS
        )

    def _selected_run_label(self) -> str:
        """Return the selected run's readable label（删除对话框披露用）."""
        index = self._cluster_run_combo.currentIndex()
        if index < 0:
            return "—"
        return self._cluster_run_combo.itemText(index)

    def _on_cluster_selection_changed(self, _index: int) -> None:
        """Feature-run selection changed → availability refresh（锚点变化）."""
        self._render_cluster_availability()

    def _on_delete_run_record_clicked(self) -> None:
        """删除该识别运行的残留记录（迁移自人员页，弹窗语义不变）."""
        run_id = self.selected_recognition_run_id()
        if self._busy or run_id is None or self._delete_run_record is None:
            return
        dialog = RunRecordDeletionDialog(
            self._delete_run_record, run_id, self._selected_run_label(), parent=self,
        )
        if not dialog.exec():
            return
        logger.info("Data processing page deleted one recognition run's residual record")
        self._last_deletion_message = dialog.last_message()
        self.refresh()
        self.run_records_changed.emit()

    # ---- Internals: generation / cluster loading ----

    def _reload_runs(self, preferred_generation_id: UUID | None = None) -> None:
        """Reload generations, retaining the current id when it still exists.

        选择语义（2.9.26）：优先级＝任务终态新代际（``preferred_generation_
        id``）> 仍存在的当前选择 > 最新可用代际（回退：当前代际被删除后绝
       不停留在空选择）。Owner 2026-11-23 交互审计：恢复选择用**值扫描**
        而非 findData——QVariant 对值相等但非同一实例的 UUID 匹配不可靠
        （SQLite 每次读取都新建 UUID 实例，findData 返回 -1 → 代际选择被
        静默重置）。特征数据下拉与人员页各下拉同教训。

        完整 ``FaceClusterRun`` 对象保留在 ``self._generations``——
        :meth:`selected_generation` 与名单快照解析的上下文权威来源。
        """
        selected = self._run_combo.currentData()
        self._generations = list(self._controller.list_runs())
        self._run_combo.blockSignals(True)
        self._run_combo.clear()
        if not self._generations:
            self._run_combo.addItem(DATA_CENTER_RUN_NONE, None)
        for run in self._generations:
            label = self._run_label(run)
            self._run_combo.addItem(label, run.id)
        self._run_combo.blockSignals(False)

        def _index_of(target) -> int | None:
            if target is None:
                return None
            for index in range(self._run_combo.count()):
                if self._run_combo.itemData(index) == target:
                    return index
            return None

        target_index = _index_of(preferred_generation_id)
        if target_index is None and selected is not None:
            target_index = _index_of(selected)
        if target_index is None and self._run_combo.count():
            # 回退到最新可用代际（list_runs newest-first，首位即最新）。
            target_index = 0
        if target_index is not None:
            self._run_combo.setCurrentIndex(target_index)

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
        """Re-query the selected generation's all clusters and rebuild.

        Owner 2026-11-22（迁移主线·阶段 3）：浏览口径升级为当前代际全部簇
        （终审前的簇同样可见，携带状态标注）——终审通过簇的导出口径仍由
        ``list_approved_clusters`` 承载（数据工具导出弹窗）。
        """
        run_id = self._run_combo.currentData()
        if run_id is None:
            self._clusters = []
        else:
            self._clusters = self._controller.list_cluster_cards(run_id)
        self._rebuild_group_cards()

    def _rebuild_group_cards(self) -> None:
        """Render one folder card per cluster（全部簇+状态，不展示照片）."""
        self._group_list.clear()
        has_content = bool(self._clusters)
        total_photos = sum(cluster.photo_count for cluster in self._clusters)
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
        self._views.setCurrentIndex(2 if not has_content else 0)

    @staticmethod
    def _card_status_text(cluster: ClusterCardView) -> str:
        """Return the card's status label（簇状态优先于指派状态）.

        簇被人工标记（ignored/unknown）时以簇状态为准；否则按最新决策行
        状态标注——机器结论（suggested/auto_confirmed）仅为展示标注，不
        改变终审确认门（``PROJECTION_SUPPORT_STATUSES``）。
        """
        if cluster.cluster_status == "ignored":
            return DATA_CENTER_CARD_STATUS_IGNORED
        if cluster.cluster_status == "unknown":
            return DATA_CENTER_CARD_STATUS_UNKNOWN
        status = cluster.assignment_status
        if status == "confirmed":
            return DATA_CENTER_CARD_STATUS_CONFIRMED
        if status == "auto_confirmed":
            return DATA_CENTER_CARD_STATUS_AUTO_CONFIRMED
        if status == "suggested":
            return DATA_CENTER_CARD_STATUS_SUGGESTED
        return DATA_CENTER_CARD_STATUS_UNMATCHED

    @classmethod
    def _cluster_name_text(cls, cluster: ClusterCardView) -> str:
        """Return「簇NN 人名」or「簇NN」(person deleted/未指派回落簇号).

        Owner 2026-11-23 交互审计：编号统一 **1 基**（与聚类结果对话框
        ``detail.ordinal + 1`` 一致）——持久化 ordinal 为 0 基序位，展示
        层必须 +1，否则同一簇在两处编号不同（簇00 vs 簇01）。
        """
        display_ordinal = cluster.ordinal + 1
        if cluster.person_name:
            return DATA_CENTER_CLUSTER_NAME.format(
                ordinal=display_ordinal,
                person=cluster.person_name,
            )
        return DATA_CENTER_CLUSTER_NAME_UNNAMED.format(ordinal=display_ordinal)

    @classmethod
    def _cluster_card_text(cls, cluster: ClusterCardView) -> str:
        """Return the folder card text（簇NN 人名 · 状态\\nN 张照片）."""
        name = f"{cls._cluster_name_text(cluster)} · {cls._card_status_text(cluster)}"
        return f"{name}\n{DATA_CENTER_CLUSTER_PHOTOS.format(count=cluster.photo_count)}"

    @classmethod
    def _cluster_title_text(
        cls,
        cluster: ClusterCardView,
        resolved_count: int | None = None,
    ) -> str:
        """Return the photos-view header using the resolved wall count."""
        name = (
            f"{cls._cluster_name_text(cluster)} · {cls._card_status_text(cluster)}"
        )
        count = cluster.photo_count if resolved_count is None else resolved_count
        return f"{name} · {DATA_CENTER_CLUSTER_PHOTOS.format(count=count)}"

    # ---- Internals: two-level navigation ----

    def _show_groups(self) -> None:
        """Back to the folder-card grid."""
        self._views.setCurrentIndex(0 if self._clusters else 2)

    def _on_group_activated(self, item: QListWidgetItem) -> None:
        """Open on Enter; the preceding click already handles double-click."""
        if self._views.currentIndex() == 0:
            self._on_group_clicked(item)

    def _on_group_clicked(self, item: QListWidgetItem) -> None:
        """Open the clicked cluster's thumbnail wall（成员明细数据源）."""
        row = item.data(_GROUP_ROW_ROLE)
        if not isinstance(row, int) or not (0 <= row < len(self._clusters)):
            return
        cluster = self._clusters[row]
        run_id = self._run_combo.currentData()
        if run_id is None:
            return
        self._current_cluster = cluster
        try:
            detail = self._controller.cluster_members(run_id, cluster.cluster_id)
        except Exception as error:  # noqa: BLE001 - UI read boundary with retry
            self._show_error(error)
            return
        members = detail.members if detail is not None else ()
        # 首见去重（成员明细已按路径+脸序确定性排序——照片次序稳定）。
        photo_ids: list[UUID] = []
        for member in members:
            if member.photo_id is not None and member.photo_id not in photo_ids:
                photo_ids.append(member.photo_id)
        try:
            photos = [
                photo
                for photo in self._controller.photos_for(photo_ids)
                if photo.id is not None
            ]
            photo_ids = [photo.id for photo in photos if photo.id is not None]
        except Exception as error:  # noqa: BLE001 - UI read boundary with retry
            self._show_error(error)
            return
        self._cluster_title.setText(self._cluster_title_text(cluster, len(photos)))
        self._photos_by_id = dict(zip(photo_ids, photos))
        self._wall_model.load_photos(photos)
        if self._photo_services is not None:
            if photo_ids:
                badges = self._photo_services.status_badges(photo_ids)
                # Owner 2026-11-23 交互审计：该代际被忽略的照片必须在墙面标出
                # （覆盖识别/归档角标，与聚类结果对话框同文案）——此前只读
                # detail.members 未消费 ignored_photo_ids，忽略状态不可见。
                if detail is not None:
                    for ignored_id in detail.ignored_photo_ids:
                        if ignored_id in self._photos_by_id:
                            badges[ignored_id] = CLUSTER_PAIRING_IGNORED_MARK
                self._wall_model.set_status_badges(badges)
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
        """Switch generations on combo change（复核按钮随代际可用性联动）."""
        try:
            self._reload_clusters()
        except Exception as error:  # noqa: BLE001 - UI read boundary with retry
            self._show_error(error)
        self._render_cluster_availability()
