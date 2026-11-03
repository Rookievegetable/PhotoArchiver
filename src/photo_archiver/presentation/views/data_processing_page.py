"""数据处理中心常驻页（2026-11-03，替代原审核中心页）。

Owner 裁决：审核队列整体移除（批量确认已覆盖其职责），本页承载"数据
出口"职责——人工终审通过（最新决策行 status=confirmed）的簇以**树形
文件夹**列出（簇=文件夹节点、照片=子行），并提供**按簇导出**：每个簇
复制为一个文件夹（照片复制不移动、重名跳过），与页面所见即所得。

布局契约::

    [📁 图标] 数据处理中心
             副标题（簇数/照片数统计）
    [聚类代际 ▾]                      [导出全部簇（N 张）]
    QTreeWidget：簇文件夹 → 照片行（双击照片开大图）
    [空态卡片：尚无已终审簇 → 引导去人员与分组]
"""

from datetime import datetime
from pathlib import Path
from uuid import UUID

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QStyledItemDelegate,
    QStyle,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from photo_archiver.application.dtos.cluster_results import (
    ApprovedClusterPhoto,
    ApprovedClusterView,
)
from photo_archiver.application.services.cluster_folder_export_service import (
    FolderExportResult,
)
from photo_archiver.presentation import visual_style
from photo_archiver.presentation.controllers.data_center_controller import (
    DataCenterController,
)
from photo_archiver.presentation.ui_text import (
    CLUSTER_PAGE_RUN_ENTRY,
    DATA_CENTER_CLUSTER_NODE,
    DATA_CENTER_CLUSTER_NODE_UNNAMED,
    DATA_CENTER_COLUMN_DATE,
    DATA_CENTER_COLUMN_NAME,
    DATA_CENTER_EMPTY_TEXT,
    DATA_CENTER_EXPORT_BUTTON,
    DATA_CENTER_EXPORT_BUTTON_COUNTED,
    DATA_CENTER_EXPORT_SUMMARY,
    DATA_CENTER_EXPORT_SUMMARY_TITLE,
    DATA_CENTER_RUN_LABEL,
    DATA_CENTER_RUN_NONE,
    DATA_CENTER_SUBTITLE,
    DATA_CENTER_TITLE,
    STATUS_BADGE_APPROVED,
    cluster_run_status_label,
)
from photo_archiver.presentation.visual_style import (
    ROLE_SUCCESS,
    assign_label_icon,
    assign_role,
    style_empty_state_card,
    style_page_subtitle,
    style_page_title,
    token,
)

# 照片行角色数据：值 = photo_id 字符串（双击打开详情用）。
_PHOTO_DATA_ROLE = Qt.ItemDataRole.UserRole + 1

# 选中/悬停自绘配色（走品牌蓝令牌，不走系统 accent——Owner 机器系统
# accent 为紫色，原生 Win11 选中指示条曾以系统紫上屏，与卡片语言失配）。
_ROW_SELECTED_BG_ALPHA = 26   # ≈ pa-accent-soft 的 10% 蓝
_ROW_HOVER_BG_ALPHA = 15
_ROW_RADIUS = 6

# PySide6 运行时 QStyle.State 存在但 stub 未标注——模块级取用一次（单点 ignore）。
_STATE_SELECTED = QStyle.State.State_Selected  # type: ignore[attr-defined]
_STATE_MOUSE_OVER = QStyle.State.State_MouseOver  # type: ignore[attr-defined]
_STATE_SELECTION_MASK = ~_STATE_SELECTED & ~_STATE_MOUSE_OVER


class _BrowseTree(QTreeWidget):
    """只读浏览树：点击不产生持久选中/current（数据处理中心专用）.

    治理记录（2026-11-04 像素取证）：Win11 原生样式对选中/current 行在行
    左缘 branch 沟槽画**系统 accent 色圆角指示条**（Owner 机器系统 accent＝
    紫，截图实证 (221,164,231)）；该原语在条目矩形之外，委托与 ::item QSS
    均不可达，QProxyStyle 的 Python 重写在 PySide6 下段错误（两次实测）。
    本树是只读浏览面——选中态本无业务用途，点击即清 current，原生指示条
    无从谈起（fresh 无交互渲染 0 紫像素实证）。悬停反馈由委托自绘补足。
    """

    def mousePressEvent(self, event) -> None:  # noqa: N802, ANN001
        """Press → super 的 current 赋值 → 立即清空（同帧内无指示条可画）。"""
        super().mousePressEvent(event)
        self.setCurrentItem(None)  # type: ignore[call-overload]  # PySide6 运行时接受 None


class _TreeSelectionDelegate(QStyledItemDelegate):
    """树行悬停/选中态自绘（品牌蓝圆角底），与卡片语言一致.

    选中分支为防御性保留（:class:`_BrowseTree` 已令选中态不可达）；悬停
    反馈是本委托的实际职责——原生树无行级 hover 反馈，卡片化语言需要它。
    """

    def paint(self, painter: QPainter, option, index) -> None:  # noqa: ANN001
        """Paint our own row background, then the content without native states."""
        state = option.state
        selected = bool(state & _STATE_SELECTED)
        hovered = bool(state & _STATE_MOUSE_OVER)
        if selected or hovered:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            alpha = _ROW_SELECTED_BG_ALPHA if selected else _ROW_HOVER_BG_ALPHA
            painter.setBrush(QColor(37, 99, 235, alpha))
            painter.drawRoundedRect(option.rect.adjusted(2, 1, -2, -1), _ROW_RADIUS, _ROW_RADIUS)
            painter.restore()
            stripped = QStyleOptionViewItem(option)
            # 仅清选中/悬停（原生指示条与高亮的来源）；State_Active 等保留。
            stripped.state = state & _STATE_SELECTION_MASK
            option = stripped
        super().paint(painter, option, index)


class DataProcessingPage(QWidget):
    """Tree of human-confirmed clusters with per-cluster folder export."""

    #: 用户点击导出按钮且当前代际存在已终审簇（窗口槽负责目录选择与提交）。
    export_requested = Signal()

    def __init__(
        self,
        controller: DataCenterController,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize the page with its read/export controller."""
        super().__init__(parent)
        self._controller = controller
        self._clusters: list[ApprovedClusterView] = []
        self._busy = False
        self._build_ui()

    # ---- UI construction ----

    def _build_ui(self) -> None:
        """Lay out the header, generation/export toolbar, and cluster tree."""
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
        self._export_button = QPushButton(DATA_CENTER_EXPORT_BUTTON, toolbar)
        self._export_button.clicked.connect(self._on_export_clicked)
        assign_role(self._export_button, ROLE_SUCCESS)
        self._export_button.setEnabled(False)
        toolbar_layout.addWidget(self._export_button)
        layout.addWidget(toolbar)

        self._tree = _BrowseTree(self)
        self._tree.setColumnCount(2)
        self._tree.setHeaderLabels([DATA_CENTER_COLUMN_NAME, DATA_CENTER_COLUMN_DATE])
        self._tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._tree.setRootIsDecorated(True)
        # 只读浏览树（点击即清 current，类注释有案）+ 悬停自绘委托 +
        # NoFocus（0dadd03 三列表同先例）——原生系统紫指示条/焦点框全灭。
        self._tree.setSelectionMode(_BrowseTree.SelectionMode.NoSelection)
        self._tree.setItemDelegate(_TreeSelectionDelegate(self._tree))
        self._tree.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        layout.addWidget(self._tree, 1)

        self._empty = QWidget(self)
        style_empty_state_card(self._empty)
        empty_layout = QVBoxLayout(self._empty)
        empty_label = QLabel(DATA_CENTER_EMPTY_TEXT, self._empty)
        empty_label.setWordWrap(True)
        empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(empty_label)
        layout.addWidget(self._empty)
        self._empty.setVisible(False)

    # ---- Public protocol (window wiring) ----

    def refresh(self) -> None:
        """Reload the generation combo and the selected generation's clusters."""
        if not self._run_combo.count():
            self._reload_runs()
        self._reload_clusters()

    def set_busy(self, busy: bool) -> None:
        """Gray the export entry while any window task runs（窗口任务联动）."""
        self._busy = busy
        self._export_button.setEnabled(
            not busy and bool(self._clusters),
        )

    @property
    def current_clusters(self) -> list[ApprovedClusterView]:
        """Expose the displayed clusters for the window's export flow."""
        return list(self._clusters)

    def show_export_summary(self, result: FolderExportResult) -> None:
        """Report one finished export run（窗口任务终态回调）."""
        QMessageBox.information(
            self,
            DATA_CENTER_EXPORT_SUMMARY_TITLE,
            DATA_CENTER_EXPORT_SUMMARY.format(
                exported=result.exported,
                skipped=result.skipped,
                failed=result.failed,
            )
            + "".join(f"\n· {error}" for error in result.errors[:5])
            + ("…" if len(result.errors) > 5 else ""),
        )

    # ---- Internals ----

    def _reload_runs(self) -> None:
        """Fill the generation combo (newest first), defaulting to the latest."""
        self._run_combo.blockSignals(True)
        self._run_combo.clear()
        runs = self._controller.list_runs()
        if not runs:
            self._run_combo.addItem(DATA_CENTER_RUN_NONE, None)
        for run in runs:
            label = self._run_label(run)
            self._run_combo.addItem(label, run.id)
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
        self._rebuild_tree()

    def _rebuild_tree(self) -> None:
        """Render folder nodes per approved cluster, photo rows beneath."""
        self._tree.clear()
        has_content = bool(self._clusters)
        self._tree.setVisible(has_content)
        self._empty.setVisible(not has_content)
        total_photos = 0
        for cluster in self._clusters:
            total_photos += cluster.photo_count
            folder_node = QTreeWidgetItem(
                [self._cluster_node_text(cluster), ""],
            )
            folder_node.setIcon(0, visual_style.fluent_icon("folder"))
            for photo in cluster.photos:
                photo_node = QTreeWidgetItem(folder_node, self._photo_row(photo))
                photo_node.setIcon(0, visual_style.fluent_icon("photo"))
                photo_node.setData(0, _PHOTO_DATA_ROLE, str(photo.photo_id))
                photo_node.setForeground(
                    1, QBrush(QColor(visual_style.token("pa-text-secondary"))),
                )
            self._tree.addTopLevelItem(folder_node)
        if has_content:
            self._tree.expandAll()
        self._subtitle.setText(self._subtitle_text(len(self._clusters), total_photos))
        self._export_button.setEnabled(
            not self._busy and bool(self._clusters) and total_photos > 0,
        )
        self._export_button.setText(self._export_button_text(total_photos))

    @staticmethod
    def _cluster_node_text(cluster: ApprovedClusterView) -> str:
        """Return the folder node label（簇NN 人名（N 张））."""
        if cluster.person_name:
            return DATA_CENTER_CLUSTER_NODE.format(
                ordinal=cluster.ordinal, person=cluster.person_name,
                count=cluster.photo_count,
            )
        return DATA_CENTER_CLUSTER_NODE_UNNAMED.format(
            ordinal=cluster.ordinal, count=cluster.photo_count,
        )

    @staticmethod
    def _photo_row(photo: ApprovedClusterPhoto) -> list[str]:
        """Return the two-column texts of one photo row."""
        name = Path(photo.path).name if photo.path else f"（快照缺失 {photo.photo_id}）"
        captured = (
            photo.captured_at.strftime("%Y-%m-%d")
            if isinstance(photo.captured_at, datetime) else ""
        )
        return [name, captured]

    @staticmethod
    def _subtitle_text(cluster_count: int, photo_count: int) -> str:
        """Return the header statistics line."""
        return DATA_CENTER_SUBTITLE.format(
            cluster_count=cluster_count, photo_count=photo_count,
        )

    @staticmethod
    def _export_button_text(photo_count: int) -> str:
        """Return the export button label (plain when there is nothing to count)."""
        if photo_count <= 0:
            return DATA_CENTER_EXPORT_BUTTON
        return DATA_CENTER_EXPORT_BUTTON_COUNTED.format(count=photo_count)

    def _on_run_changed(self, _index: int) -> None:
        """Switch generations on combo change（无代际时保持空态）."""
        self._reload_clusters()

    def _on_export_clicked(self) -> None:
        """Emit the export request when the current generation has clusters."""
        if self._busy or not self._clusters:
            return
        self.export_requested.emit()

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        """Open the read-only detail dialog for a double-clicked photo row."""
        raw = item.data(0, _PHOTO_DATA_ROLE)
        if not isinstance(raw, str):
            return  # 文件夹节点无照片数据
        try:
            photo_id = UUID(raw)
        except ValueError:  # pragma: no cover - 行数据恒为合法 UUID 字符串
            return
        photo = self._controller.photo_for(photo_id)
        if photo is None:
            return
        from photo_archiver.presentation.views.photo_detail_dialog import (
            PhotoDetailDialog,  # 局部导入避免窗口↔页面循环依赖
        )

        PhotoDetailDialog(
            photo,
            badge=STATUS_BADGE_APPROVED,
            thumbnail_path=None,
            parent=self.window(),
        ).exec()
