"""Filter panel widget for B2 搜索/筛选（照片库右侧筛选条件面板）.

落 B2 裁决：筛选栏归 Presentation 层，发 ``filter_changed`` 信号（持
:class:`FilterState`）由主窗口接收并翻译成查询。控件含名单批次/人员下拉、
状态复选框组（多选＋计数＋全选/取消全选双键）与时间模式。

状态轴 2.9.24（Owner：重构照片库状态筛选语义）＋ 2.9.25（Owner：只保留
全选键与取消全选键）：状态轴语义由**复选框勾选集**直接驱动——「全选」
＝不限制照片状态；「取消全选」＝明确零结果（FilterState.zero_status 显
式标记，绝不隐式回退全库）；部分勾选＝逐状态并集。``clear()`` 与批次下
拉复位由主窗口空态恢复入口统一协调，面板自身只复位人员/状态/日期三轴并
单次发射。

名单批次与人员选项经 ``set_roster`` 供给：先选名单导入批次以收窄人员列
表，再选择具体人员；“全部人员（未锁定）”明确解除人员约束。锁定人员时，
状态轴只显示待审核与已通过，并在解锁后恢复先前的全局状态勾选。

时间轴（Batch 4）：默认"全部时间"（无约束，起止控件隐藏）；仅当选择
"自定义时间"才展开起止 QDateTimeEdit。开始时间晚于结束时间时**阻止发
射**（保持上一个有效筛选生效）并显示内联修正提示——绝不静默渲染空结果。
摘要行显示已生效条件（含主窗口回填的批次段）与结果计数。

空间适配（2.9.29）：面板拆为**固定标题/结果数（顶）＋筛选控件滚动区
（中）＋固定摘要（底）**三段——矮窗口或高缩放下只滚动筛选控件，标题、
结果数与底部信息恒可见；摘要限行省略、悬停看全量；滚轮扫过未聚焦的
下拉/日期控件时穿透给滚动区（沿用 2.9.9 导入预览下拉的 ignore() 传播
先例），不误改条件。滚动区 AdjustToContents＋纵向 Maximum 策略：内容放得下
时面板按内容收高（Owner 2026-12-01 实机：卡片不再撑满列高，消除中部大片
空白），空间不足才出现滚动条。状态项按可用宽度使用两列或单列，时间起止
编辑框以可见标签区分。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from PySide6.QtCore import QDateTime, QPointF, QSize, Qt, Signal, QStringListModel
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPalette, QTextLayout, QTextLine
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDateTimeEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from photo_archiver.application.dtos.people_admin import ImportBatchSummary
from photo_archiver.domain import Person
from photo_archiver.presentation.filter_state import ALL_STATUS_KEYS, FilterState
from photo_archiver.presentation.person_name_ranker import rank_person_names
from photo_archiver.presentation.ui_text import (
    FILTER_ALL_PERSONS,
    FILTER_DATE_FORMAT,
    FILTER_DATE_RANGE_INVALID,
    FILTER_FROM_LABEL,
    FILTER_FROM_TOOLTIP,
    FILTER_PANEL_PEOPLE_TITLE,
    FILTER_PANEL_STATUS_TITLE,
    FILTER_PANEL_TIME_TITLE,
    FILTER_PANEL_TITLE,
    FILTER_PERSON_LABEL,
    FILTER_PERSON_TOOLTIP,
    FILTER_PERSON_UNLOCKED,
    FILTER_PERSON_UNLOCKED_TOOLTIP,
    FILTER_ROSTER_BATCH_ALL,
    FILTER_ROSTER_BATCH_LABEL,
    FILTER_ROSTER_BATCH_TOOLTIP,
    FILTER_RESULT_COUNT,
    FILTER_STATUS_APPROVED,
    FILTER_STATUS_COUNT_FORMAT,
    FILTER_STATUS_PENDING,
    FILTER_STATUS_PLACEHOLDER_TOOLTIP,
    FILTER_STATUS_REJECTED,
    FILTER_STATUS_SELECT_ALL,
    FILTER_STATUS_SELECT_ALL_TOOLTIP,
    FILTER_STATUS_SELECT_NONE,
    FILTER_STATUS_SELECT_NONE_TOOLTIP,
    FILTER_STATUS_SELECTION_HINT,
    FILTER_STATUS_UNMATCHED,
    FILTER_SUMMARY_NONE,
    FILTER_SUMMARY_PERSON,
    FILTER_SUMMARY_ROSTER_BATCH,
    FILTER_SUMMARY_SEPARATOR,
    FILTER_SUMMARY_STATUS,
    FILTER_SUMMARY_STATUS_NONE,
    FILTER_SUMMARY_TIME,
    FILTER_TIME_ALL,
    FILTER_TIME_CUSTOM,
    FILTER_TO_LABEL,
    FILTER_TO_TOOLTIP,
    filter_axis_tooltip,
    import_batch_entry_label,
)
from photo_archiver.presentation.visual_style import (
    ROLE_SECONDARY,
    assign_role,
    style_page_subtitle,
    style_section_title,
)

# 状态复选框顺序与契约键全集单源（filter_state.ALL_STATUS_KEYS），键序＝并
# 集查询顺序；key = criteria 状态值契约值。
_STATUS_LABELS: dict[str, str] = {
    "pending": FILTER_STATUS_PENDING,
    "approved": FILTER_STATUS_APPROVED,
    "rejected": FILTER_STATUS_REJECTED,
    "unmatched": FILTER_STATUS_UNMATCHED,
}
_STATUS_OPTIONS: tuple[tuple[str, str], ...] = tuple(
    (key, _STATUS_LABELS[key]) for key in ALL_STATUS_KEYS
)

# 2.9.29 空间适配：摘要最多展示行数——超出部分末行省略号，悬停看全量。
_SUMMARY_MAX_LINES = 3


class _NoWheelCombo(QComboBox):
    """滚轮穿透的下拉（2.9.29；先例＝2.9.9 导入预览 _NoWheelCombo）.

    面板出现滚动区后，指针悬停在闭合下拉上滚动会误换值（QComboBox 默认
    悬停即响应滚轮）。本类把滚轮事件 **ignore**——不消费即向父级传播，
    滚动区照常滚动；换值只允许点击聚焦后操作。
    """

    def wheelEvent(self, event) -> None:  # noqa: N802  # Qt 虚函数名
        event.ignore()


class _NoWheelDateEdit(QDateTimeEdit):
    """滚轮穿透的日期编辑（2.9.29，同 :class:`_NoWheelCombo` 的先例与理由）."""

    def wheelEvent(self, event) -> None:  # noqa: N802  # Qt 虚函数名
        event.ignore()


class _ResponsiveStatusGrid(QWidget):
    """按实际宽度排布状态项：优先两列，宽度不足时退为单列.

    两列宽度分别取该列可见复选框的首选宽度；两者与列间距超过可用宽度
    即改单列，避免长状态计数在高缩放下被截断。人员锁定、计数变化和视口
    resize 都由 ``FilterBar``/``resizeEvent`` 触发 ``reflow``。
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum,
        )
        policy = self.sizePolicy()
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setHorizontalSpacing(6)
        self._layout.setVerticalSpacing(6)
        self._checks: dict[str, QCheckBox] = {}
        self._columns = 1

    def set_checks(self, checks: dict[str, QCheckBox]) -> None:
        """Set the fixed status order once; visibility remains FilterBar-owned."""
        self._checks = dict(checks)
        self.reflow()

    def _columns_for_width(
        self, width: int, visible_items: list[tuple[str, QCheckBox]],
    ) -> int:
        margins = self._layout.contentsMargins()
        available = max(0, width - margins.left() - margins.right())
        column_widths = [0, 0]
        for index, (_key, check) in enumerate(visible_items):
            column = index % 2
            column_widths[column] = max(
                column_widths[column], check.sizeHint().width(),
            )
        two_column_width = (
            sum(column_widths) + self._layout.horizontalSpacing()
        )
        return 2 if len(visible_items) > 1 and two_column_width <= available else 1

    def heightForWidth(self, width: int) -> int:  # noqa: N802  # Qt 虚函数名
        """Give the parent the height for this width before it assigns geometry."""
        visible_items = [
            (key, check) for key, check in self._checks.items()
            if not check.isHidden()
        ]
        columns = self._columns_for_width(width, visible_items)
        if columns == 2:
            rows = [visible_items[index:index + 2] for index in range(0, len(visible_items), 2)]
            row_heights = [
                max(check.sizeHint().height() for _key, check in row) for row in rows
            ]
        else:
            row_heights = [check.sizeHint().height() for _key, check in visible_items]
        margins = self._layout.contentsMargins()
        gaps = self._layout.verticalSpacing() * max(0, len(row_heights) - 1)
        return sum(row_heights) + gaps + margins.top() + margins.bottom()

    def reflow(self) -> None:
        """Recompute geometry for width, visibility, count and column changes."""
        visible_items = [
            (key, check) for key, check in self._checks.items()
            if not check.isHidden()
        ]
        columns = self._columns_for_width(self.width(), visible_items)
        self._columns = columns
        for check in self._checks.values():
            self._layout.removeWidget(check)
        for index, (_key, check) in enumerate(visible_items):
            row, column = divmod(index, 2) if columns == 2 else (index, 0)
            self._layout.addWidget(check, row, column)
        # 清空两列模式留下的空第二列宽度；单列时第 0 列必须占满网格，
        # 否则计数变长后即使网格足够宽，复选框仍会被旧列分配截断。
        self._layout.setColumnStretch(0, 1)
        self._layout.setColumnStretch(1, 1 if columns == 2 else 0)
        self._layout.invalidate()
        self._layout.activate()
        self.updateGeometry()

    def resizeEvent(self, event) -> None:  # noqa: N802  # Qt 虚函数名
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self.reflow()


def _layout_summary_lines(
    text: str,
    font: QFont,
    width: int,
    max_lines: int,
) -> tuple[QTextLayout, list[QTextLine], bool]:
    """QTextLayout 限行排版：返回 (布局对象, 行对象列表, 是否截断).

    逐行按 ``width`` 断行，最多排 ``max_lines`` 行；最后一行未覆盖全部
    文本即判定截断（由调用方画省略号）。**布局对象必须随行一起返回并
    由调用方持有**——QTextLine 引用 layout 内部数据，layout 先亡则行
    对象悬垂（实测 access violation）。
    """
    layout = QTextLayout(text, font)
    layout.beginLayout()
    lines: list[QTextLine] = []
    for _ in range(max_lines):
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(max(1, width))
        lines.append(line)
    layout.endLayout()
    truncated = bool(lines) and (
        lines[-1].textStart() + lines[-1].textLength() < len(text)
    )
    return layout, lines, truncated


class _ElidedSummaryLabel(QLabel):
    """条件摘要标签：最多 ``max_lines`` 行，超出末行画省略号（2.9.29）.

    摘要固定在面板底部，过长时截断为限行数＋"…"，完整条件恒经 toolTip
    查看。``text()`` 恒返回完整文本（``summary_text`` 导出口径不因显示
    截断失真）。绘制取 ``self.palette()`` 窗口文字色——与本文件其余控件
    同源，不引入硬编码色值。
    """

    def __init__(self, max_lines: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._max_lines = max_lines
        self.setWordWrap(True)  # 走 heightForWidth 布局链路

    def setText(self, text: str) -> None:  # noqa: N802  # Qt 虚函数名
        super().setText(text)
        self.setToolTip(text)  # 悬停＝完整条件（AC：摘要过长时可看全量）
        self.updateGeometry()

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        layout, lines, _ = _layout_summary_lines(
            self.text(), self.font(), width, self._max_lines,
        )
        height = int(sum(line.height() for line in lines))
        del layout  # 行对象生命周期覆盖本表达式即可
        return max(height, self.fontMetrics().lineSpacing())

    def sizeHint(self) -> QSize:  # noqa: N802
        metrics = self.fontMetrics()
        return QSize(
            metrics.horizontalAdvance(self.text()),
            self.heightForWidth(metrics.horizontalAdvance(self.text())),
        )

    def paintEvent(self, event) -> None:  # noqa: N802  # Qt 虚函数名
        text = self.text()
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        metrics = QFontMetrics(self.font())
        layout, lines, truncated = _layout_summary_lines(
            text, self.font(), self.width(), self._max_lines,
        )
        y = 0.0
        last_index = len(lines) - 1
        for index, line in enumerate(lines):
            start = line.textStart()
            segment = text[start:start + line.textLength()]
            if truncated and index == last_index:
                segment = metrics.elidedText(
                    segment, Qt.TextElideMode.ElideRight, max(1, self.width()),
                )
            # 逐行 drawText 绘制——不用 QTextLine.draw：PySide6 6.11.1 下该
            # 绑定实测 access violation（行文本段绘制等价且稳定，探针验证）。
            painter.drawText(QPointF(0, y + metrics.ascent()), segment)
            y += line.height()
        del layout  # 绘制期间 layout 必须存活（行对象引用其内部数据）


class FilterBar(QWidget):
    """Right-hand filter panel emitting a FilterState snapshot per change.

    The panel is passive — it only emits ``filter_changed``（FilterState 快
    照）；the window translates it into queries（三态契约：全选＝不限、
    部分勾选＝并集、取消全选＝零结果）。

    Date semantics (Batch 4): the time-mode combo defaults to "全部时间"
    (no constraint, edits hidden). Picking "自定义时间" reveals both edits
    and contributes their values. ``from > to`` blocks the emission — the
    previous valid state stays in force and an inline hint explains the
    fix, so an invalid range never silently renders an empty result.
    """

    filter_changed = Signal(object)  # FilterState

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the filter panel: person combo, status checkboxes, time axis."""
        super().__init__(parent)
        self._last_state: FilterState | None = None
        self._run_summary_part: str | None = None
        self._roster_summary_part: str | None = None
        self._person_locked = False
        self._global_selected_statuses = ALL_STATUS_KEYS
        self._all_people: tuple[Person, ...] = ()
        self._roster_batches: tuple[ImportBatchSummary, ...] = ()
        self._build_ui()
        self._wire_signals()

    def _build_ui(self) -> None:
        """Lay out fixed title/count, grouped scrollable axes and fixed summary.

        标题与结果数固定在首行；人员范围、状态、时间三个分组进独立滚动区，
        日期修正提示与条件摘要固定在底部。滚动只发生在面板内：禁用横向滚动条
        （侧栏宽度恒定，长批次/人员名经悬停提示查看）。
        """
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 2, 4, 2)
        outer.setSpacing(6)

        # 固定标题＋结果数——不随筛选控件滚动。
        header_row = QHBoxLayout()
        self._panel_title = QLabel(FILTER_PANEL_TITLE, self)
        style_section_title(self._panel_title)
        header_row.addWidget(self._panel_title)
        header_row.addStretch(1)
        self._count_label = QLabel("", self)
        self._count_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        header_row.addWidget(self._count_label)
        outer.addLayout(header_row)
        self._last_result_count = 0

        # 滚动区：仅包裹筛选控件；内容放得下时不出现滚动条（AsNeeded）。
        # 纵向 Expanding 让卡片与照片墙共用页面可用高度；固定标题与摘要保持
        # 可见，只有中间控件区在空间不足时滚动。控件尺寸仍由各自 sizeHint
        # 决定，富余高度由滚动内容末尾的 stretch 吸收，而非拉大输入控件。
        self._scroll_area = QScrollArea(self)
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setSizeAdjustPolicy(
            QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored,
        )
        self._scroll_area.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding,
        )
        self._scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
        )
        self._scroll_area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded,
        )
        outer.addWidget(self._scroll_area, 1)
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        scroll_layout.setSpacing(6)
        self._scroll_area.setWidget(scroll_content)

        # 人员范围：字段标题与选项文案分离；名单批次只收窄人员选项。
        people_title = QLabel(FILTER_PANEL_PEOPLE_TITLE, scroll_content)
        style_page_subtitle(people_title)
        scroll_layout.addWidget(people_title)
        # AdjustToMinimumContentsLength：闭合框宽度不随最长选项增长（侧栏
        # 宽度恒定；长名经 toolTip 查看全量，见 _sync_axis_tooltips）。
        scroll_layout.addWidget(QLabel(FILTER_ROSTER_BATCH_LABEL, scroll_content))
        self._roster_batch_combo = _NoWheelCombo(scroll_content)
        self._roster_batch_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon,
        )
        self._roster_batch_combo.setMinimumContentsLength(10)
        self._roster_batch_combo.setToolTip(FILTER_ROSTER_BATCH_TOOLTIP)
        self._roster_batch_combo.addItem(FILTER_ROSTER_BATCH_ALL, None)
        scroll_layout.addWidget(self._roster_batch_combo)

        # Person axis — explicit unlocked option makes it possible to remove
        # only the person constraint while retaining date/status/batch context.
        scroll_layout.addWidget(QLabel(FILTER_PERSON_LABEL, scroll_content))
        self._person_combo = _NoWheelCombo(scroll_content)
        self._person_combo.setEditable(True)
        self._person_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        # 占位必须设在内部 lineEdit 上：Windows 样式下可编辑 QComboBox 不绘制
        # combo 级占位（2026-09-06 桌面实测），QLineEdit 占位渲染可靠。
        self._person_combo.setPlaceholderText(FILTER_ALL_PERSONS)
        # combo 已 setEditable(True)，lineEdit() 运行时恒非空——守卫仅满足可空注解。
        line_edit = self._person_combo.lineEdit()
        if line_edit is not None:
            line_edit.setPlaceholderText(FILTER_ALL_PERSONS)
        self._person_combo.setToolTip(FILTER_PERSON_TOOLTIP)
        self._person_combo.addItem(FILTER_PERSON_UNLOCKED, None)
        self._person_combo.setItemData(
            0, FILTER_PERSON_UNLOCKED_TOOLTIP, Qt.ItemDataRole.ToolTipRole,
        )
        self._person_combo.setCurrentIndex(0)
        scroll_layout.addWidget(self._person_combo)
        self._person_names: list[str] = []
        self._person_ids_by_name: dict[str, str] = {}
        self._person_completer = QCompleter(self._person_combo)
        self._person_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._person_completer.setCompletionMode(
            QCompleter.CompletionMode.UnfilteredPopupCompletion
        )
        self._person_completer_model = QStringListModel(self._person_completer)
        self._person_completer.setModel(self._person_completer_model)
        self._person_combo.setCompleter(self._person_completer)
        self._person_completer.activated.connect(self._on_person_completion_activated)
        self._person_combo.editTextChanged.connect(self._on_person_search_text_changed)

        divider = QFrame(scroll_content)
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFrameShadow(QFrame.Shadow.Plain)
        scroll_layout.addWidget(divider)

        # Status axis（2.9.25 按 Owner 指示改回双键）：全选/取消全选 +
        # 复选框多选＋实时计数（恒启用）。「全选」＝不限制照片状态；「取消
        # 全选」＝明确零结果；部分勾选＝并集（FilterState 勾选集驱动）。
        status_header = QHBoxLayout()
        status_title = QLabel(FILTER_PANEL_STATUS_TITLE, scroll_content)
        style_page_subtitle(status_title)
        status_header.addWidget(status_title)
        status_header.addStretch(1)
        self._select_all_statuses_button = QPushButton(
            FILTER_STATUS_SELECT_ALL, scroll_content,
        )
        self._select_no_statuses_button = QPushButton(
            FILTER_STATUS_SELECT_NONE, scroll_content,
        )
        for button, tooltip in (
            (self._select_all_statuses_button, FILTER_STATUS_SELECT_ALL_TOOLTIP),
            (self._select_no_statuses_button, FILTER_STATUS_SELECT_NONE_TOOLTIP),
        ):
            assign_role(button, ROLE_SECONDARY)
            button.setToolTip(tooltip)
            status_header.addWidget(button)
        scroll_layout.addLayout(status_header)
        self._status_grid = _ResponsiveStatusGrid(scroll_content)
        self._status_checks: dict[str, QCheckBox] = {}
        self._status_labels: dict[str, str] = {}
        self._status_counts: dict[str, int] = {}
        for key, label in _STATUS_OPTIONS:
            check = QCheckBox(label, self._status_grid)
            check.setToolTip(FILTER_STATUS_PLACEHOLDER_TOOLTIP)
            check.setChecked(True)  # 默认全选＝状态轴不设约束
            self._status_checks[key] = check
            self._status_labels[key] = label
        # 先按常规侧栏内容宽度做初始度量，避免 QScrollArea 缓存 QWidget 默认
        # 窄宽度下的单列高度；加入后仍由实际 viewport resize 驱动重排。
        self._status_grid.resize(240, 0)
        self._status_grid.set_checks(self._status_checks)
        scroll_layout.addWidget(self._status_grid)
        status_hint = QLabel(FILTER_STATUS_SELECTION_HINT, scroll_content)
        status_hint.setWordWrap(True)
        style_page_subtitle(status_hint)
        scroll_layout.addWidget(status_hint)

        divider = QFrame(scroll_content)
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFrameShadow(QFrame.Shadow.Plain)
        scroll_layout.addWidget(divider)

        # Time mode axis: title and mode share one row; custom time adds two
        # explicitly labelled edits so start/end never depend on tooltips.
        time_header = QHBoxLayout()
        time_title = QLabel(FILTER_PANEL_TIME_TITLE, scroll_content)
        style_page_subtitle(time_title)
        time_header.addWidget(time_title)
        time_header.addStretch(1)
        self._time_mode_combo = _NoWheelCombo(scroll_content)
        self._time_mode_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon,
        )
        # 只有「全部时间/自定义时间」两个短选项：不按名单下拉的 10 字符
        # 预留宽度，给高缩放下的同行标题留足空间。
        self._time_mode_combo.setMinimumContentsLength(6)
        self._time_mode_combo.addItem(FILTER_TIME_ALL)
        self._time_mode_combo.addItem(FILTER_TIME_CUSTOM)
        time_header.addWidget(self._time_mode_combo)
        scroll_layout.addLayout(time_header)

        self._from_label = QLabel(FILTER_FROM_LABEL, scroll_content)
        self._from_label.setVisible(False)
        scroll_layout.addWidget(self._from_label)
        self._from_edit = _NoWheelDateEdit(scroll_content)
        self._from_edit.setCalendarPopup(True)
        self._from_edit.setToolTip(FILTER_FROM_TOOLTIP)
        self._from_edit.setDateTime(QDateTime.currentDateTime().addYears(-1))
        self._from_edit.setVisible(False)
        self._from_label.setBuddy(self._from_edit)
        # P0-3 heritage: labels and edits MUST join the layout (unmanaged
        # children overlapped the Person axis in the Phase 9 gap).
        scroll_layout.addWidget(self._from_edit)

        self._to_label = QLabel(FILTER_TO_LABEL, scroll_content)
        self._to_label.setVisible(False)
        scroll_layout.addWidget(self._to_label)
        self._to_edit = _NoWheelDateEdit(scroll_content)
        self._to_edit.setCalendarPopup(True)
        self._to_edit.setToolTip(FILTER_TO_TOOLTIP)
        self._to_edit.setDateTime(QDateTime.currentDateTime())
        self._to_edit.setVisible(False)
        self._to_label.setBuddy(self._to_edit)
        scroll_layout.addWidget(self._to_edit)

        # QDateTimeEdit 的 minimumSizeHint 随字体/日历按钮显著增长；侧栏宽度
        # 固定时让水平布局忽略该提示，避免 125%/150% 缩放下撑出横向滚动。
        # 垂直尺寸与日期时间精度保持不变，完整值也可经日历弹窗编辑。
        for date_edit in (self._from_edit, self._to_edit):
            date_edit.setSizePolicy(
                QSizePolicy.Policy.Ignored,
                QSizePolicy.Policy.Fixed,
            )

        scroll_layout.addStretch(1)

        # 固定底部：日期修正提示 → 条件摘要（限行省略＋悬停全量）。非法区间
        # 绝不静默渲染空结果，用户必须看得到原因。
        self._date_warning_label = QLabel(FILTER_DATE_RANGE_INVALID, self)
        self._date_warning_label.setVisible(False)
        self._date_warning_label.setWordWrap(True)
        outer.addWidget(self._date_warning_label)

        self._summary_label = _ElidedSummaryLabel(_SUMMARY_MAX_LINES, self)
        outer.addWidget(self._summary_label)
        self._summary_label.setText(FILTER_SUMMARY_NONE)

        # 摘要固定在卡片底部；富余高度全部由上方滚动区吸收。

    def _wire_signals(self) -> None:
        """Connect control changes to emit filter_changed."""
        self._roster_batch_combo.currentIndexChanged.connect(self._on_roster_batch_changed)
        self._person_combo.currentIndexChanged.connect(self._on_person_changed)
        for check in self._status_checks.values():
            check.toggled.connect(self._on_status_toggled)
        self._time_mode_combo.currentIndexChanged.connect(self._on_time_mode_changed)
        self._from_edit.dateTimeChanged.connect(self._emit_state)
        self._to_edit.dateTimeChanged.connect(self._emit_state)
        self._select_all_statuses_button.clicked.connect(
            lambda: self._set_all_statuses(True),
        )
        self._select_no_statuses_button.clicked.connect(
            lambda: self._set_all_statuses(False),
        )

    def _on_time_mode_changed(self, index: int) -> None:
        """Custom time reveals both labelled edits; all-time hides/unsets them."""
        custom = index == 1
        self._from_label.setVisible(custom)
        self._from_edit.setVisible(custom)
        self._to_label.setVisible(custom)
        self._to_edit.setVisible(custom)
        self._emit_state()

    def _on_person_search_text_changed(self, text: str) -> None:
        """Rebuild the completion list with smart-ranked matches for ``text``.

        输入过程只影响补全列表——筛选仍仅由"选中某个人员"（下拉选择或
        补全激活，二者都会落到 currentIndex）驱动，见 _emit_state。
        """
        self._person_completer_model.setStringList(
            rank_person_names(text, self._person_names)
        )

    def _on_person_completion_activated(self, name: str) -> None:
        """Map a picked completion back to the person entry and select it.

        同名人员（不同部门）在补全中以名称呈现——激活时落到该名称的首个
        id，与下拉直接点选的既有限制一致。
        """
        person_id = self._person_ids_by_name.get(name)
        if person_id is None:
            return
        index = self._person_combo.findData(person_id)
        if index >= 0:
            self._person_combo.setCurrentIndex(index)

    def _on_roster_batch_changed(self, _index: int) -> None:
        """Changing roster scope unlocks a person from the previous scope."""
        self._populate_people_for_selected_batch(reset_person=True)
        self._roster_summary_part = self._selected_roster_summary()
        self._on_person_changed(0)

    def _on_person_changed(self, _index: int) -> None:
        """Switch the status axis to the two states valid for a locked person."""
        locked = bool(self._person_combo.currentData())
        if locked == self._person_locked:
            self._emit_state()
            return
        previous_statuses = self._checked_statuses()
        self._person_locked = locked
        if locked:
            self._global_selected_statuses = previous_statuses
            self._set_visible_status_keys(("pending", "approved"))
            self._set_status_selection(("pending", "approved"))
        else:
            self._set_visible_status_keys(ALL_STATUS_KEYS)
            self._set_status_selection(self._global_selected_statuses)
        self._emit_state()

    def _on_status_toggled(self, _checked: bool) -> None:
        if not self._person_locked:
            self._global_selected_statuses = self._checked_statuses()
        self._emit_state()

    def _set_visible_status_keys(self, keys: Sequence[str]) -> None:
        visible = set(keys)
        for key, check in self._status_checks.items():
            check.setVisible(key in visible)
        self._status_grid.reflow()

    def _set_status_selection(self, keys: Sequence[str]) -> None:
        selected = set(keys)
        previous = [check.blockSignals(True) for check in self._status_checks.values()]
        try:
            for key, check in self._status_checks.items():
                check.setChecked(key in selected)
        finally:
            for check, was_blocked in zip(
                self._status_checks.values(), previous, strict=True,
            ):
                check.blockSignals(was_blocked)

    def _populate_people_for_selected_batch(self, *, reset_person: bool) -> None:
        batch_id = self._roster_batch_combo.currentData()
        persons = self._all_people
        if batch_id:
            persons = tuple(
                person for person in self._all_people
                if person.source_batch_id is not None
                and str(person.source_batch_id) == str(batch_id)
            )
        names = _person_display_names(persons)
        previous_id = self._person_combo.currentData()
        self._person_combo.blockSignals(True)
        try:
            self._person_combo.clear()
            self._person_combo.addItem(FILTER_PERSON_UNLOCKED, None)
            self._person_combo.setItemData(
                0, FILTER_PERSON_UNLOCKED_TOOLTIP, Qt.ItemDataRole.ToolTipRole,
            )
            for person, display in zip(
                (person for person in persons if person.id is not None), names, strict=True,
            ):
                self._person_combo.addItem(display, str(person.id))
            restore_index = (
                0 if reset_person else self._person_combo.findData(previous_id)
            )
            self._person_combo.setCurrentIndex(max(0, restore_index))
        finally:
            self._person_combo.blockSignals(False)
        self._person_names = names
        self._person_ids_by_name = {
            display: str(person.id)
            for person, display in zip(
                (person for person in persons if person.id is not None), names, strict=True,
            )
        }
        self._person_completer_model.setStringList(names)

    def set_roster(
        self,
        persons: Sequence[Person],
        batches: Sequence[ImportBatchSummary],
    ) -> None:
        """Set people and import batches from one Application-layer roster."""
        selected_batch_id = self._roster_batch_combo.currentData()
        selected_person_id = self._person_combo.currentData()
        self._all_people = tuple(persons)
        self._roster_batches = tuple(batches)
        self._roster_batch_combo.blockSignals(True)
        try:
            self._roster_batch_combo.clear()
            self._roster_batch_combo.addItem(FILTER_ROSTER_BATCH_ALL, None)
            for summary in self._roster_batches:
                batch = summary.batch
                if batch.id is None:
                    continue
                self._roster_batch_combo.addItem(
                    import_batch_entry_label(
                        batch.file_name, batch.created_at, batch.status,
                        summary.person_count,
                    ),
                    str(batch.id),
                )
            batch_index = self._roster_batch_combo.findData(selected_batch_id)
            self._roster_batch_combo.setCurrentIndex(max(0, batch_index))
        finally:
            self._roster_batch_combo.blockSignals(False)
        self._populate_people_for_selected_batch(reset_person=False)
        person_index = self._person_combo.findData(selected_person_id)
        if person_index < 0:
            person_index = 0
        self._person_combo.blockSignals(True)
        try:
            self._person_combo.setCurrentIndex(person_index)
        finally:
            self._person_combo.blockSignals(False)
        locked = bool(self._person_combo.currentData())
        if locked != self._person_locked:
            was_locked = self._person_locked
            previous_statuses = self._checked_statuses()
            self._person_locked = locked
            self._set_visible_status_keys(
                ("pending", "approved") if locked else ALL_STATUS_KEYS,
            )
            if locked:
                self._global_selected_statuses = previous_statuses
                self._set_status_selection(("pending", "approved"))
            elif was_locked:
                self._set_status_selection(self._global_selected_statuses)
        self._roster_summary_part = self._selected_roster_summary()
        self._emit_state()

    def set_persons(self, persons: Sequence[Person]) -> None:
        """Populate the person combo from the Application layer (FEAT-P9-2).

        Repopulation blocks the combo's signals so loading never emits
        spurious state; a single ``_emit_state`` runs afterwards. The
        previously selected person is preserved when still present, otherwise
        the selection resets to the unselected placeholder state (index -1,
        displaying the "全部人员" hint).

        The combo's userData carries the person id in **string** form:
        QVariant compares wrapped Python objects by identity, so findData /
        currentData round-trips would silently miss equal-valued but distinct
        UUID instances. ``_emit_state`` converts back to UUID.
        """
        self.set_roster(persons, ())

    def _selected_roster_summary(self) -> str | None:
        batch_id = self._roster_batch_combo.currentData()
        if not batch_id:
            return None
        return self._roster_batch_combo.currentText()

    def set_result_count(self, count: int) -> None:
        """Backfill the live result count shown beside the conditions summary.

        The panel cannot know result sizes (it only emits state); the window
        calls this after each query so the count never lies about the list.
        """
        self._last_result_count = count
        self._count_label.setText(FILTER_RESULT_COUNT.format(count=count))

    def set_status_counts(self, counts: dict[str, int] | None) -> None:
        """Backfill per-status counts beside each checkbox（参考图 M8 口径）.

        ``counts`` 以契约值（pending/approved/rejected/unmatched）为键；缺键
        状态保持现文案。``None`` = 清除计数显示（仅状态文案）。
        """
        self._status_counts = dict(counts) if counts is not None else {}
        for key, check in self._status_checks.items():
            count = self._status_counts.get(key)
            label = self._status_labels[key]
            check.setText(
                FILTER_STATUS_COUNT_FORMAT.format(label=label, count=count)
                if count is not None else label
            )
        self._status_grid.reflow()

    def set_run_filter_part(self, part: str | None) -> None:
        """主窗口回填批次摘要段（批次下拉在工具栏，摘要由本面板统一呈现）。

        ``None``＝未选批次（摘要不含批次段）；重渲染复用最后一次
        :class:`FilterState`（不触发 filter_changed——摘要回填非筛选变化）。
        """
        if part == self._run_summary_part:
            return
        self._run_summary_part = part
        self._rerender_summary()

    @property
    def result_count(self) -> int:
        """Return the last backfilled query size (``0`` before any query)."""
        return self._last_result_count

    @property
    def summary_text(self) -> str:
        """Return the effective-conditions summary (for scope-honest exports)."""
        return self._summary_label.text()

    @property
    def last_state(self) -> FilterState | None:
        """Return the last emitted FilterState（``None``＝尚未发射过）."""
        return self._last_state

    def select_all_statuses(self) -> None:
        """全选（恢复不限制状态）with a single emission（空态动作入口）.

        复选框恢复全勾选；人员/时间轴原样保留（其余条件不丢）。
        """
        self._set_all_statuses(True)

    def _set_all_statuses(self, checked: bool) -> None:
        """全选/取消全选：一个动作、一次发射（勾选批量置位，单次刷新）.

        「全选」＝不限制照片状态；「取消全选」＝零结果（契约
        ``FilterState.zero_status``）。人员/时间轴不受影响。
        """
        active_keys = ("pending", "approved") if self._person_locked else ALL_STATUS_KEYS
        previous = [self._status_checks[key].blockSignals(True) for key in active_keys]
        try:
            for key in active_keys:
                self._status_checks[key].setChecked(checked)
        finally:
            for key, was_blocked in zip(active_keys, previous, strict=True):
                self._status_checks[key].blockSignals(was_blocked)
        if not self._person_locked:
            self._global_selected_statuses = self._checked_statuses()
        self._emit_state()

    def _checked_statuses(self) -> tuple[str, ...]:
        """Return the checked status keys in the fixed option order."""
        active_keys = ("pending", "approved") if self._person_locked else ALL_STATUS_KEYS
        return tuple(key for key in active_keys if self._status_checks[key].isChecked())

    def _sync_axis_tooltips(self) -> None:
        """下拉悬停提示补当前完整选项（2.9.29 AC：长名裁切时可看全量）.

        闭合框宽度恒定（AdjustToMinimumContentsLength）后，长批次/人员名
        在框内被裁切——toolTip 携带完整名称兜底。所有选择路径最终都经过
        :meth:`_emit_state`，在此单点同步。
        """
        self._roster_batch_combo.setToolTip(filter_axis_tooltip(
            FILTER_ROSTER_BATCH_TOOLTIP, self._roster_batch_combo.currentText(),
        ))
        self._person_combo.setToolTip(filter_axis_tooltip(
            FILTER_PERSON_TOOLTIP, self._person_combo.currentText(),
        ))

    def _emit_state(self) -> None:
        """Build the FilterState snapshot from current controls and emit.

        勾选集语义（2.9.25）：全选＝不限制（``status_unrestricted``）；取消
        全选＝零结果（显式标记于 ``FilterState.zero_status``，绝不隐式回退
        全库）；部分勾选＝并集。``from > to`` 阻止发射——保持上一有效筛选
        并显示内联提示，绝不静默渲染空结果。
        """
        self._sync_axis_tooltips()
        # Person ids travel the combo as strings (see set_persons); convert
        # back to the UUID the contract expects.
        person_data = self._person_combo.currentData()
        person_id = UUID(person_data) if person_data else None
        custom_time = self._time_mode_combo.currentIndex() == 1
        captured_from: datetime | None = (
            self._from_edit.dateTime().toPython()  # type: ignore[assignment]  # Qt opaquely returns object
            if custom_time
            else None
        )
        captured_to: datetime | None = (
            self._to_edit.dateTime().toPython()  # type: ignore[assignment]  # Qt opaquely returns object
            if custom_time
            else None
        )
        if custom_time and captured_from and captured_to and captured_from > captured_to:
            # Invalid range: keep the previous state in force, show why.
            self._date_warning_label.setVisible(True)
            return
        self._date_warning_label.setVisible(False)
        selected = self._checked_statuses()
        person_name = (
            self._person_combo.currentText()
            if person_id is not None
            else None
        )
        state = FilterState(
            person_id=person_id,
            captured_from=captured_from,
            captured_to=captured_to,
            selected_statuses=selected,
            person_name=person_name,
        )
        self._last_state = state
        self.filter_changed.emit(state)
        self._rerender_summary()

    def _rerender_summary(self) -> None:
        """Render the effective-conditions text（含主窗口回填的批次段）.

        段序＝人员名单批次 → 人员 → 状态 → 拍摄时间 → 识别批次（2.9.29：
        两类批次前缀区分，避免把名单批次与照片库识别批次混为一谈）。
        """
        state = self._last_state
        roster_part = (
            FILTER_SUMMARY_ROSTER_BATCH.format(name=self._roster_summary_part)
            if self._roster_summary_part
            else None
        )
        if state is None:
            # 尚无筛选交互（用户可能只选了批次）：仅有批次段时如实展示，
            # 否则保持"未启用筛选"。
            self._summary_label.setText(
                FILTER_SUMMARY_SEPARATOR.join(
                    part for part in (roster_part, self._run_summary_part) if part
                ) or FILTER_SUMMARY_NONE,
            )
            return
        parts: list[str] = []
        if roster_part:
            parts.append(roster_part)
        if state.person_name:
            parts.append(FILTER_SUMMARY_PERSON.format(name=state.person_name))
        if state.zero_status:
            # 零选状态：摘要必须表明结果为空——不得显示"未启用筛选"。
            parts.append(FILTER_SUMMARY_STATUS_NONE)
        elif not state.status_unrestricted:
            status_names = "、".join(
                self._status_labels[key] for key in state.selected_statuses
            )
            parts.append(FILTER_SUMMARY_STATUS.format(name=status_names))
        # 全选（status_unrestricted）＝不限制状态：摘要无状态段。
        if state.captured_from is not None and state.captured_to is not None:
            parts.append(FILTER_SUMMARY_TIME.format(
                start=state.captured_from.strftime(FILTER_DATE_FORMAT),
                end=state.captured_to.strftime(FILTER_DATE_FORMAT),
            ))
        if self._run_summary_part:
            parts.append(self._run_summary_part)
        self._summary_label.setText(
            FILTER_SUMMARY_SEPARATOR.join(parts) if parts else FILTER_SUMMARY_NONE,
        )

    def clear(self) -> None:
        """Reset the panel's three axes（状态恢复全选＝不限制）and emit ONCE.

        全部控件复位在 blockSignals 下静默完成，末尾单次 ``_emit_state``——
        统一清除路径绝不允许每个控件复位各触发一次查询/刷新（2.9.24 任务
        书：避免重复刷新）。识别批次下拉复位由主窗口空态恢复入口的
        ``_clear_all_filters`` 统一协调，不在本面板。
        """
        self._roster_batch_combo.blockSignals(True)
        try:
            self._roster_batch_combo.setCurrentIndex(0)
        finally:
            self._roster_batch_combo.blockSignals(False)
        self._populate_people_for_selected_batch(reset_person=True)
        self._roster_summary_part = None
        self._person_combo.blockSignals(True)
        try:
            self._person_combo.setCurrentIndex(0)
        finally:
            self._person_combo.blockSignals(False)
        # 状态勾选静默恢复全选（全选＝不限制状态）。
        self._person_locked = False
        self._set_visible_status_keys(ALL_STATUS_KEYS)
        self._set_status_selection(ALL_STATUS_KEYS)
        self._global_selected_statuses = ALL_STATUS_KEYS
        self._time_mode_combo.blockSignals(True)
        try:
            self._time_mode_combo.setCurrentIndex(0)  # 回"全部时间"（隐藏起止编辑）
        finally:
            self._time_mode_combo.blockSignals(False)
        self._from_label.setVisible(False)
        self._from_edit.setVisible(False)
        self._to_label.setVisible(False)
        self._to_edit.setVisible(False)
        self._from_edit.blockSignals(True)
        try:
            self._from_edit.setDateTime(QDateTime.currentDateTime().addYears(-1))
        finally:
            self._from_edit.blockSignals(False)
        self._to_edit.blockSignals(True)
        try:
            self._to_edit.setDateTime(QDateTime.currentDateTime())
        finally:
            self._to_edit.blockSignals(False)
        self._emit_state()


def _person_display_names(persons: Sequence[Person]) -> list[str]:
    """同名人员补全显示名去重（Owner 2026-11-23 交互审计）.

    姓名重名时附工号（无工号附部门，再缺附短 id）后缀区分——补全激活按显示名
    精确映射到各自 id，不再恒落到同名首个 id。返回顺序与 ``set_persons`` 供给
    顺序一致（roster 顺序），且与 ``_person_ids_by_name`` 的 zip 对齐。
    """
    counts: dict[str, int] = {}
    for person in persons:
        counts[person.name] = counts.get(person.name, 0) + 1
    names: list[str] = []
    for person in persons:
        if counts[person.name] <= 1:
            names.append(person.name)
            continue
        suffix = (
            person.identity.value if person.identity is not None
            else person.department or str(person.id)[:8]
        )
        names.append(f"{person.name}（{suffix}）")
    return names
