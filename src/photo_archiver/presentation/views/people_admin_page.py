"""People & grouping page — stage B of the people-import redesign (D5).

The roster is the ordered registry the photo library filters by, so this page
makes it editable: add, edit, delete (through the existing danger-confirm
dialog) and drag-reorder. ``来源批次`` shows which import brought a person in,
and the batch selector offers a read-only review of one batch at a time.

2.9.27（Owner：操作层级优化）——操作栏按影响范围分三级：

- **常用操作栏**：新增人员（主操作）＋导入名单＋「名单管理」菜单（收纳
  「删除导入批次……」与「清空全部人员……」两个影响范围更大的操作，不再
  以常驻红色实底按钮平铺；忙碌/无批次/空名单时对应入口禁用）。
- **选区操作栏**：仅有选中人员时显示——已选择 N 人＋编辑＋上移/下移＋
  删除所选（N）（危险样式；数量与启用状态由选区唯一驱动）。
- **人员表格和统计区**：布局与统计口径不变（复选框/表头全选仍镜像选区，
  选择模型仍是唯一语义源）。

Layer note: the page talks to Application services only (DEP-010); it owns no
repository, no SQL and no business rule — validation errors come back from
``ManagePeopleService`` and are shown verbatim.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from uuid import UUID

from loguru import logger
from PySide6.QtCore import QItemSelectionModel, QSize, Qt, QSignalBlocker, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from photo_archiver.application.commands import (
    AddPersonCommand,
    DeletePersonCommand,
    EditPersonCommand,
    ReorderPeopleCommand,
)
from photo_archiver.application.dtos import ImportBatchSummary, PersonDeletionResult
from photo_archiver.application.services import (
    ListPersonsService,
    ManagePeopleService,
    RosterClusterStatsService,
)
from photo_archiver.domain import Person
from photo_archiver.domain.exceptions import ValidationError
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.visual_style import (
    ROLE_DANGER,
    ROLE_PRIMARY,
    ROLE_SECONDARY,
    assign_label_icon,
    assign_role,
    assign_button_icon,
    style_card,
    style_page_subtitle,
    style_page_title,
    style_section_title,
    style_stat_value,
    token,
)
from photo_archiver.presentation.views.batch_person_deletion_dialog import (
    BatchPersonDeletionDialog,
    ClearAllPeopleDialog,
)
from photo_archiver.presentation.views.person_deletion_dialog import (
    MultiPersonDeletionDialog,
    PersonDeletionDialog,
)
from photo_archiver.presentation.views.person_edit_dialog import PersonEditDialog

# 界面优化 §4.1：取消行内操作列——编辑移至工具栏（选中行生效），
# 减少操作栏占用；身份/排序/批次归属/删除能力全部保留。
# 阶段 2 方案 a：新增「组/序」合并列（组号与组内序号合一以控制宽度），
# 插在「顺序」列之后；各列定位常量供渲染与选中逻辑共用。
# P4：新增「匹配状态」列（末尾）——按统计锚点（最新代际）的当前有效决策
# 判定该人员是否已被指派（D3-A）。
_COLUMNS = (
    text.PEOPLE_PAGE_COL_ORDER,
    text.PEOPLE_PAGE_COL_GROUP_ORDINAL,
    text.PEOPLE_PAGE_COL_NAME,
    text.PEOPLE_PAGE_COL_IDENTITY,
    text.PEOPLE_PAGE_COL_DEPARTMENT,
    text.PEOPLE_PAGE_COL_NOTE,
    text.PEOPLE_PAGE_COL_BATCH,
    text.PEOPLE_PAGE_COL_MATCH_STATUS,
)
# 参考图 C1（Owner 2026-10-30 裁决：D5-A 复选框列按图推翻实施）：首列为
# 行选择复选框——勾选＝选中该行，与既有 ExtendedSelection/「删除所选」/
# 多选禁拖拽语义并存（选择模型仍是唯一选择语义源，复选框仅是镜像视图）。
_COLUMN_CHECK = 0
_COLUMN_SHIFT = 1
_COLUMN_GROUP_ORDINAL = 1 + _COLUMN_SHIFT
_COLUMN_NAME = 2 + _COLUMN_SHIFT
_COLUMN_MATCH_STATUS = 7 + _COLUMN_SHIFT

# 组内序号取姓名开头的连续数字前缀（如「3张三」→ 3；无前缀 → None）。
_NAME_ORDINAL_PATTERN = re.compile(r"^\d+")

# Owner 2026-10-31：复选框列固定宽度——ResizeToContents 对空文本复选框列
# 的重算在重渲染后可能漂移（实机报告「移动后第一列偏移」），固定后恒定；
# 表头全选框几何随之稳定。
_CHECK_COLUMN_WIDTH = 40
_HEADER_CHECK_MARGIN = 8


class _HeaderSelectAll(QCheckBox):
    """表头全选框：用户点击＝请求全选/全不选（三态仅用于显示部分选中）。

    覆盖 ``nextCheckState``——用户点击不再本地翻转三态，而是向页面发
    ``toggled_all``（页面据此 selectAll/clearSelection，选择模型仍是唯一
    语义源）；显示态由页面按选区程序化设置（含 PartiallyChecked）。
    """

    toggled_all = Signal(bool)

    def nextCheckState(self) -> None:  # noqa: N802  # Qt 虚函数名
        self.toggled_all.emit(self.checkState() != Qt.CheckState.Checked)

# 阶段 3 工具行分组（决策项 #3 保守值）：仅主操作｜次级｜危险三组之间加
# 组间距，不加分隔线、不赋 neutral 角色、按钮顺序零改动。
_TOOLBAR_GROUP_SPACING = 16


def derive_group_ordinals(
    names: Sequence[str],
) -> list[tuple[int | None, int | None]]:
    """按名单顺序派生每人的（组号, 组内序号）——阶段 2 方案 a 纯只读规则。

    输入顺序必须是 roster 顺序（``roster_order`` 升序，即页面展示顺序）。
    派生规则（任务书 §1.5；纯显示值，零 schema、零持久化）：

    - 组内序号 = 姓名开头的数字前缀（``^\\d+``）；无数字前缀为 ``None``
      （前缀非数字同样不匹配，降级为 ``None``）。
    - 组号 = 沿名单顺序行走序号链：首个带序号者开启第 1 组；此后凡序号
      不再接续「前一（带序号）者 + 1」——重新从 1 开始、重复或跳号——即
      视为一次跳变，跳变处组号 +1。无前缀者不参与链比较，继承当前组号
      （组链尚未开启时为 ``None``）。
    - 整份名单只派生出一组（无任何跳变）时组号无意义，全部返回 ``None``
      （展示层显示「—」）。

    Returns:
        与 ``names`` 等长的 (组号, 组内序号) 列表，两者均可为 ``None``。
    """
    ordinals = [
        int(match.group()) if (match := _NAME_ORDINAL_PATTERN.match(name)) else None
        for name in names
    ]
    groups: list[int | None] = []
    group_no: int | None = None
    previous_ordinal: int | None = None
    for ordinal in ordinals:
        if ordinal is None:
            groups.append(group_no)
            continue
        if group_no is None or previous_ordinal is None or ordinal != previous_ordinal + 1:
            group_no = 1 if group_no is None else group_no + 1
        groups.append(group_no)
        previous_ordinal = ordinal
    if group_no is not None and group_no == 1:
        # 仅一组：组号无区分意义，按任务书显示「—」。
        groups = [None] * len(groups)
    return list(zip(groups, ordinals, strict=True))


def format_group_ordinal(group: int | None, ordinal: int | None) -> str:
    """Render one（组号, 组内序号）pair as the「组/序」cell text."""
    if group is None and ordinal is None:
        return "—"
    return f"{'—' if group is None else group}/{'—' if ordinal is None else ordinal}"


_ROW_MIME_TYPE = "application/x-qabstractitemmodeldatalist"


class _ReorderableTable(QTableWidget):
    """Table whose rows can be dragged to re-ask the page for a new order.

    A drag is a *positional request*, never a model edit: the page re-renders
    from the domain roster after the drop, so the table model stays the single
    source of truth. Two Qt details make that work (both verified against the
    shipped PySide6 build — stage-B review fix #2):

    - ``setDragDropMode(DragOnly)`` turns ``acceptDrops`` back off, so drops
      arrive only when the view *and* its viewport re-enable it after the mode
      call;
    - accepting a drop with its proposed ``MoveAction`` makes
      ``QAbstractItemView::startDrag`` run its internal ``clearOrRemove()``
      afterwards, removing the source row from the model *after* the page had
      re-rendered — exactly the blank row of the stage-B review. The drop is
      accepted as ``CopyAction`` instead (a table drag offers ``Copy|Move``, so
      the downgrade always applies), and the stale selection is cleared as a
      second guard for a drag that could not be downgraded.

    P11（D5-A 最小版）：选择模式为 ``ExtendedSelection`` 支持多选删除；但
    拖拽重排仅属于单选——选中数 > 1 时页面统一关闭 ``dragEnabled``（互斥
    规则，见 ``PeopleAdminPage._render_action_state``）。
    """

    rows_dropped = Signal(int, int)  # (source_row, target_row)

    def minimumSizeHint(self) -> QSize:  # noqa: N802  # Qt virtual method
        """Let narrow windows use the existing horizontal scrollbar.

        The complete nine-column width remains the preferred sizeHint, not a
        hard window minimum; otherwise one dense page enlarges every page in
        the main QStackedWidget beyond 1200px.
        """
        hint = super().minimumSizeHint()
        return QSize(420, hint.height())

    def __init__(self, parent: QWidget | None = None) -> None:
        """Configure the table for extended (multi-row) selection with row dragging."""
        super().__init__(parent)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._drag_source_row: int | None = None
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        # Order matters: the mode call above turns both drop flags back off.
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDropIndicatorShown(False)

    def startDrag(self, supported_actions) -> None:  # noqa: ANN001  # Qt signature
        """Remember which row the drag started from, then run Qt's drag loop."""
        self._drag_source_row = self.currentRow()
        super().startDrag(supported_actions)

    def dragEnterEvent(self, event) -> None:  # noqa: ANN001  # Qt signature
        """Accept this table's own row payload; ignore every foreign drag."""
        if self._is_row_drag(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: ANN001  # Qt signature
        """Keep one of our own row drags alive while it is over the viewport."""
        if self._is_row_drag(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: ANN001  # Qt signature
        """Translate a row drop into a reorder request instead of a copy."""
        source_row = self._drag_source_row
        self._drag_source_row = None
        if source_row is None:
            source_row = self.currentRow()
        target_row = self.indexAt(event.position().toPoint()).row()
        if target_row < 0:  # dropped in the empty area below the last row
            target_row = self.rowCount() - 1
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        if source_row < 0 or target_row < 0 or source_row == target_row:
            return
        self.rows_dropped.emit(source_row, target_row)
        if event.dropAction() != Qt.DropAction.CopyAction:
            # Qt could not downgrade this drop, so its internal clearOrRemove()
            # is about to delete the selected row from the model: no row (and
            # in particular not the freshly re-selected moved one) may stay
            # selected.
            self.clearSelection()

    def _is_row_drag(self, event) -> bool:  # noqa: ANN001  # Qt signature
        """Return True while one of our own draggable rows is over the table."""
        if not self.dragEnabled() or not event.mimeData().hasFormat(_ROW_MIME_TYPE):
            return False
        source = event.source()
        return source is None or source is self or source is self.viewport()


class PeopleAdminPage(QWidget):
    """Ordered roster table with add/edit/delete and drag reordering.

    Owner 2026-11-22（聚类与终审迁移主线·阶段 2）：聚类与终审功能迁往数据
    处理中心——本页回归纯名单管理（tab 壳撤除，内容平铺）；匹配标记与统计
    面板的锚点改为**全库最新聚类代际**（``RosterClusterStatsService.
    latest_generation``），不再依赖本页的运行选择上下文。
    """

    # structure_changed=False marks a pure reorder: the roster contents are
    # unchanged, so the window leaves the filter axis and the readiness
    # snapshot alone (the page has already re-rendered itself by then).
    people_changed = Signal(bool)
    # 名单导入入口（Owner 2026-10-30：顶部工具栏撤除后，导入人员移入本页）。
    # 页面只发请求信号；主窗口接到后经既有 _import_action 触发（任务准入/
    # 忙碌置灰语义不变）。
    import_requested = Signal()

    def __init__(
        self,
        manage_people: ManagePeopleService,
        list_persons: ListPersonsService,
        delete_person,
        roster_cluster_stats: RosterClusterStatsService,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize the page with its Application services.

        Args:
            manage_people: Roster administration use case (add/edit/reorder).
            list_persons: Read-only catalog used to reload after deletions
                (the deletion use case is not on ``ManagePeopleService``).
            delete_person: The existing deletion use case (preview + execute),
                reused so cascade semantics stay in one place.
            roster_cluster_stats: P4 read-only statistics use case — the
                latest-generation four numbers and per-person match marks.
            parent: Optional parent widget.
        """
        super().__init__(parent)
        self._manage_people = manage_people
        self._list_persons = list_persons
        self._delete_person = delete_person
        self._roster_stats = roster_cluster_stats
        self._rows: list[Person] = []
        self._batches: tuple[ImportBatchSummary, ...] = ()
        self._batch_filter: UUID | None = None
        self._matched_ids: set[UUID] = set()
        self._match_marks_loaded = False
        self._busy = False
        self._build_ui()
        self.refresh()

    # ── UI construction ──────────────────────────────────────────────────

    def _build_ui(self) -> None:
        """Lay out shared header + roster content（tab 壳撤除，内容平铺）.

        Owner 2026-11-22（聚类与终审迁移主线·阶段 2）：「聚类与终审」tab
        迁往数据处理中心——本页只剩名单管理，QTabWidget 外壳撤除，名单区
        （批次回看、两行工具栏、表格与统计卡）直接平铺在共享页头下。
        """
        layout = QVBoxLayout(self)

        # 参考图 A1/A2：页头大标题＋副标题（纯视觉容器）。
        # 参考图基线（Owner 2026-10-30）：页头加品牌蓝图标，五页同一语言。
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(12)
        page_icon = QLabel(self)
        assign_label_icon(page_icon, "people", token("pa-accent-fg"), 22)
        title_block = QWidget(self)
        header_v = QVBoxLayout(title_block)
        header_v.setContentsMargins(0, 0, 0, 0)
        header_v.setSpacing(2)
        title = QLabel(text.PEOPLE_PAGE_TITLE, title_block)
        style_page_title(title)
        subtitle = QLabel(text.PEOPLE_PAGE_SUBTITLE, title_block)
        style_page_subtitle(subtitle)
        header_v.addWidget(title)
        header_v.addWidget(subtitle)
        header_layout.addWidget(page_icon)
        header_layout.addWidget(title_block)
        header_layout.addStretch()
        layout.addLayout(header_layout)

        self._build_roster_tab(layout)

    def _build_roster_tab(self, layout: QVBoxLayout) -> None:
        """Build the roster tab: collapsible hint, batch row, toolbar, table."""
        # 原 PEOPLE_PAGE_HINT 整段文案改为「首句摘要 + 可折叠完整说明」：
        # 完整文本保留在 tooltip 与折叠标签中（可访问性不降级）。
        full_hint = text.PEOPLE_PAGE_HINT
        hint_row = QHBoxLayout()
        self._hint_short = QLabel(full_hint.split("。", 1)[0] + "。", self)
        self._hint_short.setWordWrap(True)
        self._hint_short.setToolTip(full_hint)
        self._hint_toggle = QToolButton(self)
        self._hint_toggle.setArrowType(Qt.ArrowType.RightArrow)  # 收起态
        self._hint_toggle.setCheckable(True)
        self._hint_toggle.setAutoRaise(True)
        self._hint_toggle.setToolTip(full_hint)
        self._hint_toggle.setAccessibleName(full_hint)
        self._hint_toggle.toggled.connect(self._on_hint_toggled)
        hint_row.addWidget(self._hint_short, 1)
        hint_row.addWidget(self._hint_toggle)
        layout.addLayout(hint_row)
        self._hint_detail = QLabel(full_hint, self)
        self._hint_detail.setWordWrap(True)
        self._hint_detail.setVisible(False)  # 默认收起，点击箭头展开
        layout.addWidget(self._hint_detail)

        review_row = QHBoxLayout()
        review_row.addWidget(QLabel(text.PEOPLE_PAGE_BATCH_FILTER_LABEL, self))
        self._batch_combo = QComboBox(self)
        self._batch_combo.setMinimumWidth(260)
        self._batch_combo.currentIndexChanged.connect(self._on_batch_selected)
        review_row.addWidget(self._batch_combo)
        self._batch_hint = QLabel(text.PEOPLE_PAGE_BATCH_FILTER_HINT, self)
        self._batch_hint.setWordWrap(True)
        self._batch_hint.setToolTip(text.PEOPLE_PAGE_BATCH_FILTER_HINT)
        review_row.addWidget(self._batch_hint, 1)
        layout.addLayout(review_row)

        # 2.9.27 操作层级：常用操作栏（新增/导入/名单管理菜单）＋选区操作
        # 栏（有选中人员时显示）＋表格——原两行平铺（三个常驻 danger 按钮）
        # 按影响范围收纳：批次删除/清空进菜单，删除所选随选区。
        primary_row = QHBoxLayout()
        self._add_button = QPushButton(text.PEOPLE_PAGE_ADD_BUTTON, self)
        self._add_button.clicked.connect(self._on_add_clicked)
        assign_role(self._add_button, ROLE_PRIMARY)
        # Fluent 图标（Owner 2026-10-30 裁决：DEC-10=A 按图推翻）——缺失字体
        # 时优雅降级为纯文字；按钮语义/角色赋值零变化。
        assign_button_icon(self._add_button, "add_friend", token("pa-accent-text"))
        # 名单导入（Owner 2026-10-30 移入本页）：次级形态 + 文档图标；
        # 点击只发请求信号，处理器仍走主窗口的 _import_action（准入/置灰链
        # 零变化）。
        self._import_button = QPushButton(text.ACTION_IMPORT_PEOPLE, self)
        self._import_button.setToolTip(text.PEOPLE_PAGE_IMPORT_TOOLTIP)
        assign_role(self._import_button, ROLE_SECONDARY)
        assign_button_icon(self._import_button, "document", token("pa-text-secondary"))
        self._import_button.clicked.connect(self.import_requested.emit)
        # 「名单管理」菜单（2.9.27）：收纳影响范围更大的两个操作——按钮本
        # 身不是危险主按钮（次级形态），菜单项文字/省略号表明会先弹确认框。
        self._manage_menu = QMenu(self)
        self._delete_batch_action = self._manage_menu.addAction(
            text.PEOPLE_PAGE_DELETE_BATCH_MENU,
        )
        self._delete_batch_action.triggered.connect(self._on_delete_batch_clicked)
        self._manage_menu.addSeparator()
        self._clear_all_action = self._manage_menu.addAction(
            text.PEOPLE_PAGE_CLEAR_ALL_MENU,
        )
        self._clear_all_action.triggered.connect(self._on_clear_all_clicked)
        self._manage_menu_button = QToolButton(self)
        self._manage_menu_button.setText(text.PEOPLE_PAGE_MANAGE_MENU)
        self._manage_menu_button.setToolTip(text.PEOPLE_PAGE_MANAGE_MENU_TOOLTIP)
        self._manage_menu_button.setMenu(self._manage_menu)
        self._manage_menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._manage_menu_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextOnly,
        )
        assign_role(self._manage_menu_button, ROLE_SECONDARY)
        primary_row.addWidget(self._add_button)
        primary_row.addWidget(self._import_button)
        primary_row.addSpacing(_TOOLBAR_GROUP_SPACING)
        primary_row.addWidget(self._manage_menu_button)
        primary_row.addStretch()
        layout.addLayout(primary_row)

        # 选区操作栏（2.9.27）：仅有选中人员时显示——数量文案、编辑、排序
        # 与删除所选全部由选区唯一驱动（选择模型仍是唯一语义源）。
        self._selection_bar = QWidget(self)
        selection_layout = QHBoxLayout(self._selection_bar)
        selection_layout.setContentsMargins(0, 0, 0, 0)
        selection_layout.setSpacing(8)
        self._selection_count_label = QLabel("", self._selection_bar)
        selection_layout.addWidget(self._selection_count_label)
        selection_layout.addStretch()
        # 参考图基线（Owner 2026-10-30）：编辑/上移/下移＝浅底描边次级形态。
        self._edit_button = QPushButton(text.PEOPLE_PAGE_EDIT_BUTTON, self._selection_bar)
        self._edit_button.clicked.connect(self._on_edit_selected_clicked)
        assign_role(self._edit_button, ROLE_SECONDARY)
        self._move_up_button = QPushButton(text.PEOPLE_PAGE_MOVE_UP, self._selection_bar)
        self._move_up_button.clicked.connect(lambda: self.move_selected(-1))
        assign_role(self._move_up_button, ROLE_SECONDARY)
        self._move_down_button = QPushButton(text.PEOPLE_PAGE_MOVE_DOWN, self._selection_bar)
        self._move_down_button.clicked.connect(lambda: self.move_selected(1))
        assign_role(self._move_down_button, ROLE_SECONDARY)
        self._delete_button = QPushButton(text.PEOPLE_PAGE_DELETE_BASE, self._selection_bar)
        self._delete_button.clicked.connect(self._on_delete_clicked)
        assign_role(self._delete_button, ROLE_DANGER)
        # 实底按钮上的图标取其文字色（Owner 2026-10-31：红图标在实底上不可辨）。
        assign_button_icon(self._delete_button, "delete", token("pa-danger-text"))
        assign_button_icon(self._edit_button, "edit", token("pa-text-secondary"))
        assign_button_icon(self._move_up_button, "up", token("pa-text-secondary"))
        assign_button_icon(self._move_down_button, "down", token("pa-text-secondary"))
        selection_layout.addWidget(self._edit_button)
        selection_layout.addWidget(self._move_up_button)
        selection_layout.addWidget(self._move_down_button)
        selection_layout.addWidget(self._delete_button)
        self._selection_bar.setVisible(False)  # 无选区隐藏（_render_action_state 驱动）
        layout.addWidget(self._selection_bar)

        body_row = QHBoxLayout()
        self._table = _ReorderableTable(self)
        self._table.setColumnCount(len(_COLUMNS) + _COLUMN_SHIFT)
        self._table.setHorizontalHeaderLabels(["", *list(_COLUMNS)])
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents,
        )
        # Owner 2026-10-31：首列固定宽度（见 _CHECK_COLUMN_WIDTH 注）。
        self._table.horizontalHeader().setSectionResizeMode(
            _COLUMN_CHECK, QHeaderView.ResizeMode.Fixed,
        )
        self._table.setColumnWidth(_COLUMN_CHECK, _CHECK_COLUMN_WIDTH)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.setAlternatingRowColors(True)
        self._table.rows_dropped.connect(self._on_rows_dropped)
        self._table.itemSelectionChanged.connect(self._render_action_state)
        self._table.itemChanged.connect(self._on_check_item_changed)
        # 表头全选框（Owner 2026-10-31）：覆盖首列表头区块，点击＝全选/全不选。
        self._header_check = _HeaderSelectAll(self._table.horizontalHeader())
        self._header_check.setToolTip(text.PEOPLE_PAGE_HEADER_CHECK_TOOLTIP)
        self._header_check.toggled_all.connect(self._on_header_select_all)
        self._table.horizontalHeader().sectionResized.connect(
            lambda *_: self._sync_header_check_geometry(),
        )
        body_row.addWidget(self._table, 1)
        body_row.addWidget(self._build_stats_panel(self))
        layout.addLayout(body_row)

        self._empty_label = QLabel(self)
        self._empty_label.setWordWrap(True)
        layout.addWidget(self._empty_label)

    def set_busy(self, busy: bool) -> None:
        """Disable page-local mutations while a window task owns the workspace."""
        self._busy = busy
        self._render_action_state()

    def _on_hint_toggled(self, expanded: bool) -> None:
        """折叠帮助：展开显示完整 PEOPLE_PAGE_HINT，收起只留首句摘要。"""
        self._hint_detail.setVisible(expanded)
        self._hint_toggle.setArrowType(
            Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow,
        )

    def _build_stats_panel(self, parent: QWidget) -> QFrame:
        """Build the P4 statistics card（锚点、四数、口径说明；P0-4 N4 卡组化）.

        阶段 3（P0-4 ``QFrame#Card`` 构建块，style_card）：外壳由 QGroupBox
        换为统计卡；标题复用既有键（零新键）、不加粗，标签属性名、空态
        语义与 ``maxWidth(280)`` 全部保持（决策项 #2 保守值）。
        空态（空名单 / 无 run / 无代际 / 读取失败）以 ``_stats_empty_label``
        呈现并隐藏四数字区；四数字区隐藏时面板本身仍可见（口径说明常驻）。
        阶段 2（ui/consistency-refinement）：默认展开、可收起——收起只藏
        锚点/四数/空态内容区（``_stats_content``），标题与展开入口常驻；
        折叠态由开关自己持有，``refresh`` 不重置（只翻转内容区内部标签的
        可见性，不触碰 ``_stats_content``）。口径说明在折叠态仍可见。
        """
        card = QFrame(parent)
        style_card(card)
        stats_layout = QVBoxLayout(card)
        # 同型参照 overview_page.py 步骤卡（任务书 §4）：卡内边距与行距。
        stats_layout.setContentsMargins(12, 10, 12, 10)
        stats_layout.setSpacing(6)
        title_row = QHBoxLayout()
        title = QLabel(text.PEOPLE_PAGE_STATS_TITLE, card)
        style_section_title(title)
        title_row.addWidget(title)
        title_row.addStretch()
        self._stats_toggle = QToolButton(card)
        self._stats_toggle.setText(text.PEOPLE_PAGE_STATS_COLLAPSE)  # 默认展开
        self._stats_toggle.setCheckable(True)
        self._stats_toggle.setChecked(True)
        self._stats_toggle.setAutoRaise(True)
        # Owner 2026-11-23 现象修复：未选中态（收起）回退原生渲染后完全不可见
        # （离屏取证：展开态 615 非白像素 / 收起态 0）——赋 secondary 角色让
        # 按钮在收起态仍有边框与底色，展开/收起两种状态均可辨可点。
        assign_role(self._stats_toggle, ROLE_SECONDARY)
        self._stats_toggle.toggled.connect(self._on_stats_toggled)
        title_row.addWidget(self._stats_toggle)
        stats_layout.addLayout(title_row)
        # 可收起内容区：锚点 + 四数 + 空态（折叠态整体隐藏，标签属性名不变）。
        self._stats_content = QWidget(card)
        content_layout = QVBoxLayout(self._stats_content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(6)
        self._stats_anchor_label = QLabel("", self._stats_content)
        self._stats_anchor_label.setWordWrap(True)
        content_layout.addWidget(self._stats_anchor_label)
        self._stats_values = QWidget(self._stats_content)
        values_layout = QVBoxLayout(self._stats_values)
        values_layout.setContentsMargins(0, 0, 0, 0)
        self._stats_photo_label = QLabel("", self._stats_values)
        self._stats_face_label = QLabel("", self._stats_values)
        self._stats_matched_label = QLabel("", self._stats_values)
        self._stats_unmatched_label = QLabel("", self._stats_values)
        for label in (
            self._stats_photo_label, self._stats_face_label,
            self._stats_matched_label, self._stats_unmatched_label,
        ):
            style_stat_value(label)
            values_layout.addWidget(label)
        content_layout.addWidget(self._stats_values)
        self._stats_empty_label = QLabel("", self._stats_content)
        self._stats_empty_label.setWordWrap(True)
        content_layout.addWidget(self._stats_empty_label)
        stats_layout.addWidget(self._stats_content)
        note = QLabel(text.PEOPLE_PAGE_STATS_CALIBER_NOTE, card)
        note.setWordWrap(True)
        stats_layout.addWidget(note)
        stats_layout.addStretch()
        card.setMaximumWidth(280)
        return card

    def _on_stats_toggled(self, expanded: bool) -> None:
        """统计卡收起/展开：只切换内容区可见性；refresh 不重置本状态。"""
        self._stats_content.setVisible(expanded)
        self._stats_toggle.setText(
            text.PEOPLE_PAGE_STATS_COLLAPSE if expanded else text.PEOPLE_PAGE_STATS_EXPAND,
        )

    # ── Data + rendering ────────────────────────────────────────────────

    def refresh(self) -> None:
        """Reload the roster from Application and re-render everything.

        The selection is anchored to the selected *person*, not to a row index:
        every re-render (import, deletion, reorder, the window's own refresh)
        keeps that person selected wherever the roster now puts them. Stage-B
        review follow-up: the highlight used to stay on the old row index,
        which after 「上移/下移」 is somebody else — so the next click moved the
        wrong person.
        """
        selected_ids = self._selected_person_ids()
        roster = self._manage_people.roster()
        self._rows = list(roster.people)
        self._batches = roster.batches
        self._load_match_marks()
        self._render_batch_combo()
        self._render_rows()
        self._restore_selections(selected_ids)
        self._refresh_stats()

    def _load_match_marks(self) -> None:
        """Load the per-person match marks against the anchor generation（P4/D3-A）.

        Owner 2026-11-22（迁移主线·阶段 2）：锚点 = **全库最新聚类代际**
        （``latest_generation``）——本页不再持有运行选择上下文；无代际时无
        判定数据（``_match_marks_loaded=False``，行内显示「—」）。只读，零
        写入。
        """
        self._matched_ids = set()
        self._match_marks_loaded = False
        try:
            # Owner 2026-11-23 交互审计：latest_generation 也是一次仓储读取
            # （可能失败）——必须落在降级边界内，绝不让异常逃逸中断整页刷新。
            latest = self._roster_stats.latest_generation()
            if latest is None or latest.recognition_run_id is None:
                return
            run_id = latest.recognition_run_id
            self._matched_ids = self._roster_stats.matched_person_ids(run_id)
            self._match_marks_loaded = True
        except Exception as exc:  # noqa: BLE001  UI boundary: degrade, log, no crash
            logger.warning("People page match-mark refresh failed: {}", exc)

    def _refresh_stats(self) -> None:
        """Re-render the statistics panel from the anchor generation（P4）.

        Owner 2026-11-22（迁移主线·阶段 2）：锚点 = 全库最新聚类代际。
        空态优先级：空名单 → 无聚类代际；批次筛选不参与（``roster_total``
        取全名单 ``len(self._rows)``）。
        """
        try:
            if not self._rows:
                self._render_stats_empty(text.PEOPLE_PAGE_STATS_EMPTY_NO_ROSTER)
                return
            latest = self._roster_stats.latest_generation()
            if latest is None or latest.recognition_run_id is None:
                self._render_stats_empty(text.PEOPLE_PAGE_STATS_EMPTY_NO_GENERATION)
                return
            run_id = latest.recognition_run_id
            stats = self._roster_stats.stats(run_id, roster_total=len(self._rows))
            if stats is None:
                self._render_stats_empty(text.PEOPLE_PAGE_STATS_EMPTY_NO_GENERATION)
                return
            anchor = (
                stats.anchor_created_at.strftime("%Y-%m-%d %H:%M")
                if stats.anchor_created_at is not None else "—"
            )
            self._stats_anchor_label.setText(
                text.PEOPLE_PAGE_STATS_ANCHOR_LABEL.format(anchor=anchor),
            )
            self._stats_photo_label.setText(
                text.PEOPLE_PAGE_STATS_PHOTO_COUNT.format(count=stats.photo_count),
            )
            self._stats_face_label.setText(
                text.PEOPLE_PAGE_STATS_FACE_COUNT.format(count=stats.face_count),
            )
            self._stats_matched_label.setText(
                text.PEOPLE_PAGE_STATS_MATCHED_COUNT.format(
                    count=stats.matched_person_count,
                ),
            )
            self._stats_unmatched_label.setText(
                text.PEOPLE_PAGE_STATS_UNMATCHED_COUNT.format(
                    count=stats.unmatched_person_count,
                ),
            )
            self._stats_values.setVisible(True)
            self._stats_empty_label.setVisible(False)
        except Exception as exc:  # noqa: BLE001  UI boundary: degrade, log, no crash
            logger.warning("People page stats refresh failed: {}", exc)
            self._render_stats_empty(text.PEOPLE_PAGE_STATS_UNAVAILABLE)

    def _render_stats_empty(self, message: str) -> None:
        """Show the panel's empty-state text and hide the four-number block."""
        self._stats_anchor_label.setText("")
        self._stats_values.setVisible(False)
        self._stats_empty_label.setText(message)
        self._stats_empty_label.setVisible(True)

    def visible_people(self) -> list[Person]:
        """Return the rows the table currently shows (batch filter applied)."""
        if self._batch_filter is None:
            return list(self._rows)
        return [person for person in self._rows if person.source_batch_id == self._batch_filter]

    def _selected_person_id(self) -> UUID | None:
        """Return the id of the person behind the selected row, or ``None``."""
        person = self._selected_person()
        return person.id if person is not None else None

    def _selected_person_ids(self) -> list[UUID]:
        """Return the ids behind ALL selected rows（多选语义）."""
        people = self.visible_people()
        ids: list[UUID] = []
        for index in self._table.selectionModel().selectedRows():
            if 0 <= index.row() < len(people):
                person_id = people[index.row()].id
                if person_id is not None:
                    ids.append(person_id)
        return ids

    def _restore_selections(self, person_ids: Sequence[UUID]) -> None:
        """Re-select the given ids wherever they remain in the visible roster.

        Owner 2026-11-23 交互审计：目标人员已不在可见名单（被删除/切批次后
        不在当前批次）时必须**清空选择**——Qt 保留的行索引选中会落到另一人
        身上，使编辑/删除/移动误伤未选中的人。多选按 id 集合逐个恢复。
        """
        wanted = {pid for pid in person_ids if pid is not None}
        selection_model = self._table.selectionModel()
        selection_model.clearSelection()
        first_index: int | None = None
        for index, person in enumerate(self.visible_people()):
            if person.id in wanted:
                if first_index is None:
                    first_index = index
                selection_model.select(
                    self._table.model().index(index, 0),
                    QItemSelectionModel.SelectionFlag.Select
                    | QItemSelectionModel.SelectionFlag.Rows,
                )
        if first_index is not None:
            # setCurrentCell 会把多选清成单选（实测）——用 NoUpdate 仅移动
            # 当前项，保留已恢复的多选集合。
            selection_model.setCurrentIndex(
                self._table.model().index(first_index, _COLUMN_NAME),
                QItemSelectionModel.SelectionFlag.NoUpdate,
            )

    def _focus_row(self, index: int) -> None:
        """Select row ``index``, make it the current row and reveal it.

        Focus is only taken when the table already owned it — a move started
        from the 「上移/下移」 buttons must leave those buttons keyboard-usable.
        """
        if not (0 <= index < self._table.rowCount()):
            return
        item = self._table.item(index, _COLUMN_NAME)
        if item is None:
            return
        self._table.setCurrentCell(index, _COLUMN_NAME)
        self._table.selectRow(index)
        self._table.scrollToItem(item)
        if self._table.hasFocus() or self._table.viewport().hasFocus():
            self._table.setFocus(Qt.FocusReason.OtherFocusReason)

    def _render_batch_combo(self) -> None:
        """Refill the batch selector, preserving the active filter.

        恢复用**值扫描**而非 findData——QVariant 对值相等但非同一实例的
        UUID 匹配不可靠（本文件 _select_person 与各下拉 refill 同教
        训）；匹配失败（批次已消失）才回落「全部批次」。
        """
        self._batch_combo.blockSignals(True)
        self._batch_combo.clear()
        self._batch_combo.addItem(text.PEOPLE_PAGE_BATCH_ALL, None)
        for summary in self._batches:
            # D10：同名批次无法区分——标签必须带创建时间与状态，否则删除入口
            # 会出现误删风险。
            label = text.import_batch_entry_label(
                summary.batch.file_name,
                summary.batch.created_at,
                summary.batch.status,
                summary.person_count,
            )
            self._batch_combo.addItem(label, summary.batch.id)
        restore = 0
        for index in range(self._batch_combo.count()):
            if self._batch_combo.itemData(index) == self._batch_filter:
                restore = index
                break
        self._batch_combo.setCurrentIndex(restore)
        self._batch_filter = self._batch_combo.currentData()
        self._batch_combo.blockSignals(False)

    def _render_rows(self) -> None:
        """Render the (filtered) roster into the table.

        The rebuild runs with updates frozen and table signals blocked:
        per-row ``setItem``/``setCellWidget`` would otherwise repaint and fire
        selection signals row by row (probe ④ dominated every click at 300+
        rows). Row positions come from an id→position map instead of
        ``list.index`` — an equality scan per row made the loop O(N²).
        """
        batch_names = {summary.batch.id: summary.batch.file_name for summary in self._batches}
        people = self.visible_people()
        positions = {person.id: index + 1 for index, person in enumerate(self._rows)}
        # 阶段 2 方案 a：组/序为按展示顺序（roster_order）派生的只读显示值，
        # 拖拽排序/增删后随本次重渲染自然重算，无需持久化。
        group_ordinals = derive_group_ordinals([person.name for person in people])
        self._table.setUpdatesEnabled(False)
        try:
            with QSignalBlocker(self._table):
                self._table.setRowCount(len(people))
                for row_index, person in enumerate(people):
                    # 复选框选择列（DEC-06 按图推翻）：勾选态镜像行选中态。
                    check_item = QTableWidgetItem()
                    check_item.setFlags(
                        Qt.ItemFlag.ItemIsEnabled
                        | Qt.ItemFlag.ItemIsUserCheckable
                        | Qt.ItemFlag.ItemIsSelectable,
                    )
                    check_item.setToolTip(text.PEOPLE_PAGE_SELECT_TOOLTIP)
                    self._table.setItem(row_index, _COLUMN_CHECK, check_item)
                    values = (
                        str(positions[person.id]),
                        format_group_ordinal(*group_ordinals[row_index]),
                        person.name,
                        person.identity.value if person.identity else "",
                        person.department or "",
                        person.note or "",
                        batch_names.get(person.source_batch_id, text.PEOPLE_PAGE_MANUAL_SOURCE)
                        if person.source_batch_id is not None else text.PEOPLE_PAGE_MANUAL_SOURCE,
                        self._match_status_text(person),
                    )
                    for offset, value in enumerate(values):
                        column = offset + _COLUMN_SHIFT
                        item = QTableWidgetItem(value)
                        # 组/序列的 tooltip 说明派生依据；匹配状态列说明判定口径
                        # （其余列沿用值本身）。
                        if column == _COLUMN_GROUP_ORDINAL:
                            item.setToolTip(text.PEOPLE_PAGE_GROUP_ORDINAL_TOOLTIP)
                        elif column == _COLUMN_MATCH_STATUS:
                            item.setToolTip(text.PEOPLE_PAGE_MATCH_STATUS_TOOLTIP)
                            # 参考图基线：匹配状态按语义着色（已匹配=肯定绿、
                            # 未匹配=提醒琥珀、—=默认次要），文字承载零变化。
                            if value == text.PEOPLE_PAGE_MATCH_STATUS_MARKED:
                                item.setForeground(QBrush(QColor(token("pa-success-fg"))))
                            elif value == text.PEOPLE_PAGE_MATCH_STATUS_UNMATCHED:
                                item.setForeground(QBrush(QColor(token("pa-warning-fg"))))
                        else:
                            item.setToolTip(value)
                        self._table.setItem(row_index, column, item)
                if people:
                    self._empty_label.clear()
                else:
                    self._empty_label.setText(
                        text.PEOPLE_PAGE_EMPTY if not self._rows else text.PEOPLE_PAGE_EMPTY_FILTERED
                    )
                # Owner 裁决（2026-10-28）：批次视图可调序、全部批次只读——
                # 提示常驻并按视图状态切换文案。
                if self._batch_filter is not None:
                    self._batch_hint.setText(text.PEOPLE_PAGE_BATCH_FILTER_HINT)
                else:
                    self._batch_hint.setText(text.PEOPLE_PAGE_BATCH_READONLY_HINT)
                self._batch_hint.setVisible(True)
        finally:
            self._table.setUpdatesEnabled(True)
        self._render_action_state()
        self._sync_header_check_geometry()

    def _match_status_text(self, person: Person) -> str:
        """P4/D3-A：人员行的匹配状态显示值。

        无锚点代际（无 run / 无代际）→「—」（无判定数据）；有锚点 → 该人员
        在锚点代际无 active 决策即「未匹配」（批次筛选不影响本判定）。
        """
        if not self._match_marks_loaded:
            return text.PEOPLE_PAGE_MATCH_STATUS_NONE
        if person.id is not None and person.id in self._matched_ids:
            return text.PEOPLE_PAGE_MATCH_STATUS_MARKED
        return text.PEOPLE_PAGE_MATCH_STATUS_UNMATCHED

    def _render_action_state(self) -> None:
        """Re-render all action surfaces from the current selection.

        2.9.27 操作层级：选区操作栏（数量文案/编辑/上移/下移/删除所选）仅
        在**有选中人员**时显示，数量与启用状态由选区唯一驱动；编辑与移动
        仅恰选中 1 行，删除所选对 1..n 行可用；拖拽重排与多选互斥。忙碌
        覆盖全部写操作（含「名单管理」菜单按钮与两个菜单项）。菜单项按各
        自影响范围置灰：无可删除批次 → 批次删除禁用；名单为空 → 清空禁用。
        Owner 2026-10-31 推翻 2026-10-28 只读裁决：全部批次视图同样可调序
        （拖拽与移动按钮随选区启用，语义＝全库名单顺序）。
        """
        rows = self._selected_row_indices()
        single = len(rows) == 1
        mutable = not self._busy
        index = rows[0] if single else -1
        last_index = self._table.rowCount() - 1
        reorderable = single and mutable
        # 常用操作栏（忙碌门控覆盖全部写入口）。
        self._add_button.setEnabled(mutable)
        self._import_button.setEnabled(mutable)
        self._manage_menu_button.setEnabled(mutable)
        self._delete_batch_action.setEnabled(mutable and bool(self._batches))
        self._clear_all_action.setEnabled(mutable and bool(self._rows))
        # 选区操作栏：无选区整体隐藏；显示时数量/按钮随选区联动。
        self._selection_bar.setVisible(bool(rows))
        if rows:
            self._selection_count_label.setText(
                text.PEOPLE_PAGE_SELECTION_COUNT.format(count=len(rows)),
            )
            # 删除数量只在有选区时改写（0 行时按钮在隐藏栏内，不显示无效文案）。
            self._delete_button.setText(
                text.PEOPLE_PAGE_DELETE_SELECTED.format(count=len(rows)),
            )
        self._edit_button.setEnabled(mutable and single and self._selected_person() is not None)
        self._move_up_button.setEnabled(reorderable and index > 0)
        self._move_down_button.setEnabled(reorderable and 0 <= index < last_index)
        self._delete_button.setEnabled(mutable and bool(rows))
        self._table.setDragEnabled(mutable and len(rows) <= 1)
        self._sync_check_marks(rows)
        self._sync_header_check_state()

    def _sync_check_marks(self, selected_rows: list[int]) -> None:
        """镜像行选中态到复选框列（blockSignals 防回环；DEC-06 按图推翻）."""
        with QSignalBlocker(self._table):
            for row_index in range(self._table.rowCount()):
                item = self._table.item(row_index, _COLUMN_CHECK)
                if item is None:
                    continue
                item.setCheckState(
                    Qt.CheckState.Checked if row_index in selected_rows
                    else Qt.CheckState.Unchecked,
                )

    # ── 表头全选框（Owner 2026-10-31）────────────────────────────────────

    def _on_header_select_all(self, select: bool) -> None:
        """表头全选框点击：全选/清空选择（选择模型仍是唯一语义源）。"""
        if select:
            self._table.selectAll()
        else:
            self._table.clearSelection()

    def _sync_header_check_state(self) -> None:
        """镜像选区到表头全选框（全选=✓、部分=半态、无=空；零行=禁用）。"""
        total = self._table.rowCount()
        with QSignalBlocker(self._header_check):
            self._header_check.setEnabled(total > 0)
            if total == 0:
                self._header_check.setCheckState(Qt.CheckState.Unchecked)
                return
            selected = len(self._selected_row_indices())
            if selected == 0:
                state = Qt.CheckState.Unchecked
            elif selected == total:
                state = Qt.CheckState.Checked
            else:
                state = Qt.CheckState.PartiallyChecked
            self._header_check.setCheckState(state)

    def _sync_header_check_geometry(self) -> None:
        """把全选框摆进首列表头区块（首列固定宽后几何恒定）。"""
        header = self._table.horizontalHeader()
        width = header.sectionSize(_COLUMN_CHECK)
        if width <= 0:
            self._header_check.hide()
            return
        self._header_check.setGeometry(
            _HEADER_CHECK_MARGIN,
            0,
            max(16, width - _HEADER_CHECK_MARGIN),
            max(16, header.height()),
        )
        self._header_check.show()

    def _on_check_item_changed(self, item: QTableWidgetItem) -> None:
        """复选框勾选 → 行选中/取消（与 ExtendedSelection 单一语义源并轨）."""
        if item.column() != _COLUMN_CHECK:
            return
        row_index = item.row()
        checked = item.checkState() == Qt.CheckState.Checked
        is_selected = row_index in self._selected_row_indices()
        if checked and not is_selected:
            self._table.selectRow(row_index)
        elif not checked and is_selected:
            from PySide6.QtCore import QItemSelectionModel

            self._table.selectionModel().select(
                self._table.model().index(row_index, 0),
                QItemSelectionModel.SelectionFlag.Deselect
                | QItemSelectionModel.SelectionFlag.Rows,
            )

    def _selected_row_indices(self) -> list[int]:
        """Return every selected table row (ascending, possibly empty)."""
        model = self._table.selectionModel()
        rows = model.selectedRows() if model else []
        return sorted(index.row() for index in rows)

    def _selected_row_index(self) -> int:
        """Return the first selected table row, or -1 when nothing is selected."""
        rows = self._selected_row_indices()
        return rows[0] if rows else -1

    def _selected_people(self) -> list[Person]:
        """Return the people behind every selected row (P11 multi-select)."""
        people = self.visible_people()
        return [
            people[index] for index in self._selected_row_indices()
            if 0 <= index < len(people)
        ]

    def _selected_person(self) -> Person | None:
        """Return the person behind the selected row, or None."""
        index = self._selected_row_index()
        people = self.visible_people()
        return people[index] if 0 <= index < len(people) else None

    # ── Batch review ────────────────────────────────────────────────────

    def _on_batch_selected(self, _index: int) -> None:
        """Switch the batch view and re-render（批次视图可调序；全部批次只读）.

        Owner 2026-11-23 交互审计：切换批次前按 id 集合保存选择，重渲染后仅
        在新批次仍可见的人员上恢复——绝不把行索引选中落到另一人身上（目标
        不在新批次时清空选择）。
        """
        selected_ids = self._selected_person_ids()
        self._batch_filter = self._batch_combo.currentData()
        self._render_rows()
        self._restore_selections(selected_ids)

    # ── Add / edit / delete ─────────────────────────────────────────────

    def _on_add_clicked(self) -> None:
        """Collect a new person and append them to the roster.

        Owner 2026-11-23（批次视图新增归属修复）：选中「来源批次」时新人
        归属该批次并插入批次范围末尾（状态栏同步「加入当前批次」）；全部
        批次视图＝None，走原「手工新增、排全库末尾」路径。
        """
        dialog = PersonEditDialog(parent=self)
        if not dialog.exec():
            return
        values = dialog.values()
        try:
            person = self._manage_people.add_person(AddPersonCommand(
                **values, source_batch_id=self._batch_filter,
            ))
        except ValidationError as exc:
            self._warn(text.PEOPLE_PAGE_SAVE_FAILED.format(detail=exc))
            return
        logger.info("People page added person {}", person.id)
        message = (
            text.PEOPLE_PAGE_ADDED_TO_BATCH.format(name=person.name)
            if self._batch_filter is not None
            else text.PEOPLE_PAGE_ADDED.format(name=person.name)
        )
        self._after_mutation(message)

    def _on_edit_selected_clicked(self) -> None:
        """编辑选中行的人员资料（工具栏入口；§4.1 去行内操作列）。"""
        person = self._selected_person()
        if person is not None:
            self._on_edit_clicked(person)

    def _on_edit_clicked(self, person: Person) -> None:
        """Edit one person's fields through the form dialog."""
        dialog = PersonEditDialog(person=person, parent=self)
        if not dialog.exec():
            return
        values = dialog.values()
        try:
            updated = self._manage_people.edit_person(
                EditPersonCommand(person_id=person.id, **values),  # type: ignore[arg-type]
            )
        except ValidationError as exc:
            self._warn(text.PEOPLE_PAGE_SAVE_FAILED.format(detail=exc))
            return
        logger.info("People page edited person {}", updated.id)
        self._after_mutation(text.PEOPLE_PAGE_EDITED.format(name=updated.name))

    def _on_delete_clicked(self) -> None:
        """Delete the selected people through the danger-confirm dialogs.

        P11（D5-A 最小版）：单选等价既有单人删除流（下拉确认对话框）；
        多选走批量预览 + 确认对话框 + 事务执行（``MultiPersonDeletionDialog``，
        复用 ``DeletePersonService.preview/execute`` 的级联语义）。
        """
        people = self._selected_people()
        if not people:
            return
        if len(people) == 1:
            self._delete_single_person(people[0])
            return
        dialog = MultiPersonDeletionDialog(
            [(person.id, person.name) for person in people],
            self._delete_person, parent=self,
        )
        if not dialog.exec():
            return
        logger.info("People page deleted {} selected people", len(people))
        self._after_mutation(dialog.last_message())

    def _delete_single_person(self, person: Person) -> None:
        """既有单人删除流：确认对话框（预选该人员）→ 事务执行。"""
        dialog = PersonDeletionDialog(
            self._list_persons, self._delete_person, parent=self, preselect_id=person.id,
        )
        if not dialog.exec():
            return
        person_id = dialog.selected_person_id()
        person_name = dialog.selected_person_name()
        if person_id is None:
            return
        try:
            result: PersonDeletionResult = self._delete_person.execute(
                DeletePersonCommand(person_ids=(person_id,)),
            )
        except Exception as exc:  # noqa: BLE001  # UI boundary: show, log the detail
            logger.exception("People page deletion failed")
            self._warn(
                text.PEOPLE_PAGE_DELETE_FAILED.format(detail=exc),
                text.PEOPLE_PAGE_DELETE_FAILED_TITLE,
            )
            return
        logger.info(
            "People page deleted person {} (embedded={} orphaned={})",
            person_id, result.embedding_cascade, result.recognition_orphaned,
        )
        self._after_mutation(text.PEOPLE_PAGE_DELETED.format(name=person_name))

    def _on_delete_batch_clicked(self) -> None:
        """按导入批次删除人员（界面优化 §4.3；预览+二次确认+可选清理）.

        Owner 2026-11-23 交互审计：预览默认批次必须是**当前筛选批次**——
        此前不传 preselect_batch_id，对话框停在第一个批次，用户在当前批次
        视图中直接确认即误删另一批次的成员。
        """
        if not self._batches:
            self._warn(text.PEOPLE_PAGE_EMPTY)
            return
        dialog = BatchPersonDeletionDialog(
            self._manage_people, self._delete_person,
            preselect_batch_id=self._batch_filter, parent=self,
        )
        if not dialog.exec():
            return
        logger.info("People page deleted one import batch's people")
        self._after_mutation(dialog.last_message())

    def _on_clear_all_clicked(self) -> None:
        """清空所有人员（界面优化 §4.3；显式知悉勾选 + 单事务执行）。"""
        dialog = ClearAllPeopleDialog(
            self._manage_people, self._delete_person, parent=self,
        )
        if not dialog.exec():
            return
        logger.info("People page cleared all people")
        self._after_mutation(dialog.last_message())

    # ── Reordering ──────────────────────────────────────────────────────

    def move_selected(self, offset: int) -> None:
        """Move the selected row by ``offset`` places and persist the roster.

        The person stays selected at their new position (``refresh`` re-anchors
        the selection to the person), so pressing 「上移/下移」 again keeps moving
        the same person instead of whoever the old row index now holds.
        P11：仅恰选中 1 行时执行（多选禁用移动按钮；此处为第二道门）。
        Owner 2026-10-31 推翻 2026-10-28 只读裁决：全部批次视图同样可调序
        （调整的是全库名单顺序）；批次视图仍为批次内槽位置换。
        """
        if len(self._selected_row_indices()) != 1:
            return
        index = self._selected_row_index()
        if index < 0:
            return
        self.move_row(index, index + offset)

    def move_row(self, source_index: int, target_index: int) -> None:
        """Reorder the visible rows and persist the resulting roster order.

        批次筛选视图＝批次内槽位置换（Owner 裁决 2026-10-28：本批次成员按
        新序填回它们占有的全局名次槽位，其他批次人员的名次与相对位置完全
        不变）；全部批次视图（Owner 2026-10-31 推翻只读裁决）＝可见列表即
        全名单，置换结果本身就是全库名单顺序。
        """
        people = self.visible_people()
        if not (0 <= source_index < len(people)) or not (0 <= target_index < len(people)):
            return
        if source_index == target_index:
            return
        person = people.pop(source_index)
        people.insert(target_index, person)
        if self._batch_filter is None:
            self._persist_order(people)
        else:
            self._persist_batch_order(people)

    def _on_rows_dropped(self, source_row: int, target_row: int) -> None:
        """Handle a table drag: same semantics as the move buttons."""
        self.move_row(source_row, target_row)

    def _persist_batch_order(self, ordered_subset: list[Person]) -> None:
        """Batch-view slot permutation → full roster order → existing transaction.

        取全名单中本批次成员当前占有的名次槽位，把重排后的成员按序填回；
        其余人员原位保留。构造出的全量 ``ordered_ids`` 交给既有
        ``reorder_people`` 单事务写入（服务层零改动）。
        """
        subset_ids = {person.id for person in ordered_subset}
        merged: list[Person] = []
        cursor = 0
        for person in self._rows:
            if person.id is not None and person.id in subset_ids:
                merged.append(ordered_subset[cursor])
                cursor += 1
            else:
                merged.append(person)
        self._persist_order(merged)

    def _persist_order(self, ordered_people: list[Person]) -> None:
        """Write the full roster order and refresh dependent views."""
        try:
            updated = self._manage_people.reorder_people(
                ReorderPeopleCommand(ordered_ids=tuple(
                    person.id for person in ordered_people  # type: ignore[misc]
                )),
            )
        except ValidationError as exc:
            self._warn(text.PEOPLE_PAGE_SAVE_FAILED.format(detail=exc))
            self.refresh()
            return
        logger.info("People page reordered {} people", updated)
        self._after_mutation(
            text.PEOPLE_PAGE_REORDERED.format(count=updated)
            + " " + text.PEOPLE_PAGE_REORDER_HINT,
            structure_changed=False,
        )

    # ── 匹配标记（锚点=全库最新代际；聚类卡已迁数据处理中心） ──────────

    def refresh_match_state(self) -> None:
        """Refresh match marks, row text and statistics from the latest generation.

        Owner 2026-11-22（迁移主线·阶段 2）：特征数据下拉随聚类卡迁往数据
        处理中心——聚类/扫描终态后由窗口调用本方法（替代原
        ``refresh_recognition_state``），标记与统计按全库最新代际重读。
        """
        self._load_match_marks()
        self._render_rows()
        self._refresh_stats()

    # ── Shared helpers ──────────────────────────────────────────────────

    def _after_mutation(self, message: str, *, structure_changed: bool = True) -> None:
        """Reload the page, then let the window refresh dependent surfaces.

        ``structure_changed=False`` marks a pure reorder: the page has already
        re-rendered here, and the window skips its filter-axis / snapshot
        cascade — its extra ``refresh()`` used to double every table rebuild.
        """
        self.refresh()
        self._status_message = message
        self.people_changed.emit(structure_changed)

    def last_message(self) -> str:
        """Return the message of the last successful mutation (window status)."""
        return getattr(self, "_status_message", "")

    def _warn(self, message: str, title: str = text.PEOPLE_PAGE_SAVE_FAILED_TITLE) -> None:
        """Show a non-destructive warning for a rejected operation."""
        QMessageBox.warning(self, title, message)
