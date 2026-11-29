"""Filter panel widget for B2 搜索/筛选（照片库右侧筛选条件面板）.

落 B2 裁决：筛选栏归 Presentation 层，发 ``filter_changed`` 信号（持
:class:`FilterState`）由主窗口接收并翻译成查询。控件含人员下拉 + **状态
模式二态控件（全部状态／按所选状态）** + 状态复选框组（多选＋计数） +
时间模式 + 清除按钮。

状态轴 2.9.24（Owner：重构照片库状态筛选语义）：状态轴改为**互斥二态
模式**——「全部状态」＝不限制照片状态（复选框全部勾选并禁用）；「按所
选状态」＝只显示勾选状态照片（复选框启用，多选为并集）。**自选模式零
勾选＝明确零结果**（FilterState.zero_status 显式标记），绝不隐式回退全库
——旧"全不选仍显示全部"的双义契约随之退役。``clear()`` 与批次下拉复位
由主窗口统一协调（``clear_requested`` → ``_clear_all_filters``），面板自
身只复位人员/状态/日期三轴并单次发射。

人员轴经 ``set_persons`` 供给（FEAT-P9-2）。两轴均为占位语义：下拉列表只
含真实选项，未选中（currentIndex == -1）时闭合框内灰色占位（"全部人员"）
= 该轴不设约束。

时间轴（Batch 4）：默认"全部时间"（无约束，起止控件隐藏）；仅当选择
"自定义时间"才展开起止 QDateTimeEdit。开始时间晚于结束时间时**阻止发
射**（保持上一个有效筛选生效）并显示内联修正提示——绝不静默渲染空结果。
摘要行显示已生效条件（含主窗口回填的批次段）与结果计数。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from PySide6.QtCore import QDateTime, Qt, Signal, QStringListModel
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDateTimeEdit,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from photo_archiver.domain import Person
from photo_archiver.presentation.filter_state import FilterState, StatusFilterMode
from photo_archiver.presentation.person_name_ranker import rank_person_names
from photo_archiver.presentation.ui_text import (
    FILTER_ALL_PERSONS,
    FILTER_CLEAR_BUTTON,
    FILTER_DATE_FORMAT,
    FILTER_DATE_RANGE_INVALID,
    FILTER_FROM_TOOLTIP,
    FILTER_PANEL_STATUS_TITLE,
    FILTER_PANEL_TIME_TITLE,
    FILTER_PANEL_TITLE,
    FILTER_PERSON_LABEL,
    FILTER_PERSON_TOOLTIP,
    FILTER_RESULT_COUNT,
    FILTER_STATUS_APPROVED,
    FILTER_STATUS_COUNT_FORMAT,
    FILTER_STATUS_MODE_ALL,
    FILTER_STATUS_MODE_ALL_TOOLTIP,
    FILTER_STATUS_MODE_SELECTED,
    FILTER_STATUS_MODE_SELECTED_TOOLTIP,
    FILTER_STATUS_PENDING,
    FILTER_STATUS_PLACEHOLDER_TOOLTIP,
    FILTER_STATUS_REJECTED,
    FILTER_STATUS_SELECTION_HINT,
    FILTER_STATUS_UNMATCHED,
    FILTER_SUMMARY_NONE,
    FILTER_SUMMARY_PERSON,
    FILTER_SUMMARY_SEPARATOR,
    FILTER_SUMMARY_STATUS,
    FILTER_SUMMARY_STATUS_NONE,
    FILTER_SUMMARY_TIME_FROM,
    FILTER_SUMMARY_TIME_TO,
    FILTER_TIME_ALL,
    FILTER_TIME_CUSTOM,
    FILTER_TO_TOOLTIP,
)
from photo_archiver.presentation.visual_style import (
    ROLE_SECONDARY,
    assign_role,
    style_page_subtitle,
    style_section_title,
)

# 状态复选框顺序（即并集查询顺序；key = criteria 状态值契约值）。
_STATUS_OPTIONS: tuple[tuple[str, str], ...] = (
    ("pending", FILTER_STATUS_PENDING),
    ("approved", FILTER_STATUS_APPROVED),
    ("rejected", FILTER_STATUS_REJECTED),
    ("unmatched", FILTER_STATUS_UNMATCHED),
)


class FilterBar(QWidget):
    """Right-hand filter panel emitting a FilterState snapshot per change.

    The panel is passive — it only emits ``filter_changed``（FilterState 快
    照）；the window translates it into queries（三态契约：全部状态＝不限、
    自选 1..N＝并集、自选 0＝零结果）。

    Date semantics (Batch 4): the time-mode combo defaults to "全部时间"
    (no constraint, edits hidden). Picking "自定义时间" reveals both edits
    and contributes their values. ``from > to`` blocks the emission — the
    previous valid state stays in force and an inline hint explains the
    fix, so an invalid range never silently renders an empty result.
    """

    filter_changed = Signal(object)  # FilterState
    clear_requested = Signal()  # 清除按钮 → 主窗口统一清除（含批次复位）

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the filter panel: person combo, status mode, checkboxes, time axis."""
        super().__init__(parent)
        self._status_mode = StatusFilterMode.ALL
        self._last_state: FilterState | None = None
        self._run_summary_part: str | None = None
        self._build_ui()
        self._wire_signals()

    def _build_ui(self) -> None:
        """Lay out the vertical filter panel: title, axes, summary rows."""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 2, 4, 2)
        outer.setSpacing(6)

        # 参考图 M8：面板标题「筛选条件」（参考图语义；SectionTitle 挂点）。
        self._panel_title = QLabel(FILTER_PANEL_TITLE, self)
        style_section_title(self._panel_title)
        outer.addWidget(self._panel_title)

        # Person axis — populated via set_persons(). 占位语义：下拉列表只含
        # 真实人员；未选中（currentIndex == -1）时闭合框内显示灰色占位
        # "全部人员"= 该轴不设约束。可编辑 + 智能搜索补全（2026-09-05）。
        outer.addWidget(QLabel(FILTER_PERSON_LABEL, self))
        self._person_combo = QComboBox(self)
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
        self._person_combo.setCurrentIndex(-1)
        outer.addWidget(self._person_combo)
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

        # Status axis（2.9.24 模式化）：互斥二态控件 + 复选框多选＋实时计数。
        # 「全部状态」＝复选框全勾选并禁用（不限制）；「按所选状态」＝启用，
        # 勾选并集，零勾选＝零结果。
        status_header = QHBoxLayout()
        status_header.addWidget(QLabel(FILTER_PANEL_STATUS_TITLE, self))
        status_header.addStretch(1)
        self._status_mode_all_button = QPushButton(FILTER_STATUS_MODE_ALL, self)
        self._status_mode_selected_button = QPushButton(
            FILTER_STATUS_MODE_SELECTED, self,
        )
        for button, tooltip in (
            (self._status_mode_all_button, FILTER_STATUS_MODE_ALL_TOOLTIP),
            (self._status_mode_selected_button, FILTER_STATUS_MODE_SELECTED_TOOLTIP),
        ):
            button.setCheckable(True)
            assign_role(button, ROLE_SECONDARY)
            button.setToolTip(tooltip)
            status_header.addWidget(button)
        # 互斥二态：QButtonGroup exclusive——恒有一模式被选中（默认全部状态）。
        self._status_mode_group = QButtonGroup(self)
        self._status_mode_group.setExclusive(True)
        self._status_mode_group.addButton(self._status_mode_all_button)
        self._status_mode_group.addButton(self._status_mode_selected_button)
        self._status_mode_all_button.setChecked(True)
        outer.addLayout(status_header)
        self._status_checks: dict[str, QCheckBox] = {}
        self._status_labels: dict[str, str] = {}
        self._status_counts: dict[str, int] = {}
        for key, label in _STATUS_OPTIONS:
            check = QCheckBox(label, self)
            check.setToolTip(FILTER_STATUS_PLACEHOLDER_TOOLTIP)
            check.setChecked(True)  # 全部状态模式：全勾选（恢复语义见 _apply_status_mode）
            check.setEnabled(False)  # 默认全部状态模式：禁用（模式语义）
            outer.addWidget(check)
            self._status_checks[key] = check
            self._status_labels[key] = label
        status_hint = QLabel(FILTER_STATUS_SELECTION_HINT, self)
        status_hint.setWordWrap(True)
        style_page_subtitle(status_hint)
        outer.addWidget(status_hint)

        # Time mode axis (Batch 4): "全部时间" is the default — the from/to
        # edits only appear (and only constrain) after picking "自定义时间".
        outer.addWidget(QLabel(FILTER_PANEL_TIME_TITLE, self))
        self._time_mode_combo = QComboBox(self)
        self._time_mode_combo.addItem(FILTER_TIME_ALL)
        self._time_mode_combo.addItem(FILTER_TIME_CUSTOM)
        outer.addWidget(self._time_mode_combo)

        self._from_edit = QDateTimeEdit(self)
        self._from_edit.setCalendarPopup(True)
        self._from_edit.setToolTip(FILTER_FROM_TOOLTIP)
        self._from_edit.setDateTime(QDateTime.currentDateTime().addYears(-1))
        self._from_edit.setVisible(False)
        outer.addWidget(self._from_edit)

        self._to_edit = QDateTimeEdit(self)
        self._to_edit.setCalendarPopup(True)
        self._to_edit.setToolTip(FILTER_TO_TOOLTIP)
        self._to_edit.setDateTime(QDateTime.currentDateTime())
        self._to_edit.setVisible(False)
        # P0-3 heritage: both edits MUST join the layout (unmanaged children
        # overlapped the Person axis in the Phase 9 gap — never regress).
        outer.addWidget(self._to_edit)

        outer.addStretch(1)

        self._clear_button = QPushButton(FILTER_CLEAR_BUTTON, self)
        outer.addWidget(self._clear_button, 0, Qt.AlignmentFlag.AlignLeft)

        # Summary row (Batch 4): effective conditions + live result count.
        self._summary_label = QLabel(FILTER_SUMMARY_NONE, self)
        self._summary_label.setWordWrap(True)
        outer.addWidget(self._summary_label)
        self._count_label = QLabel("", self)
        outer.addWidget(self._count_label)
        self._last_result_count = 0

        # Inline validation (Batch 4): from > to blocks the query — the hint
        # stays visible until corrected; never a silent empty result.
        self._date_warning_label = QLabel(FILTER_DATE_RANGE_INVALID, self)
        self._date_warning_label.setVisible(False)
        self._date_warning_label.setWordWrap(True)
        outer.addWidget(self._date_warning_label)

    def _wire_signals(self) -> None:
        """Connect control changes to emit filter_changed."""
        self._person_combo.currentIndexChanged.connect(self._emit_state)
        for check in self._status_checks.values():
            check.toggled.connect(self._emit_state)
        self._time_mode_combo.currentIndexChanged.connect(self._on_time_mode_changed)
        self._from_edit.dateTimeChanged.connect(self._emit_state)
        self._to_edit.dateTimeChanged.connect(self._emit_state)
        # 清除按钮 → 主窗口统一清除（含识别批次复位；单次刷新协调）。
        self._clear_button.clicked.connect(self.clear_requested.emit)
        self._status_mode_all_button.clicked.connect(
            lambda: self._apply_status_mode(StatusFilterMode.ALL),
        )
        self._status_mode_selected_button.clicked.connect(
            lambda: self._apply_status_mode(StatusFilterMode.SELECTED),
        )

    def _on_time_mode_changed(self, index: int) -> None:
        """Custom time reveals both edits; all-time hides and unsets them."""
        custom = index == 1
        self._from_edit.setVisible(custom)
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
        selected_id = self._person_combo.currentData()
        self._person_combo.blockSignals(True)
        try:
            self._person_combo.clear()
            for person in persons:
                if person.id is not None:
                    self._person_combo.addItem(person.name, str(person.id))
        finally:
            self._person_combo.blockSignals(False)
        # 搜索补全的数据源与名称→id 映射同步重建。
        # Owner 2026-11-23 交互审计：同名人员补全激活曾恒落到首个 id（setdefault
        # 覆盖）——重名时补全显示名附工号/部门后缀区分，映射同名不同人各归各 id。
        self._person_names = _person_display_names(persons)
        self._person_ids_by_name = {}
        for display, person in zip(
            self._person_names,
            (person for person in persons if person.id is not None),
            strict=True,
        ):
            self._person_ids_by_name[display] = str(person.id)
        self._person_completer_model.setStringList(self._person_names)
        restore_index = self._person_combo.findData(selected_id)
        # 找不回原选择（含此前本就未选中）→ 回落未选中占位态（-1）。
        self._person_combo.setCurrentIndex(restore_index)
        self._emit_state()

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
    def status_mode(self) -> StatusFilterMode:
        """Return the current status-filter mode（主窗口/测试读契约用）."""
        return self._status_mode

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

    def set_status_mode_all(self) -> None:
        """Switch back to 全部状态 mode with a single emission（空态动作入口）.

        仅切模式并恢复全勾选；人员/时间轴原样保留（其余条件不丢）。
        """
        self._status_mode_all_button.setChecked(True)
        self._apply_status_mode(StatusFilterMode.ALL)

    def _apply_status_mode(self, mode: StatusFilterMode) -> None:
        """Apply one status mode as a single action with a single emission.

        「全部状态」：复选框全部勾选并禁用（恢复语义）；「按所选状态」：
        复选框启用（勾选保持）。模式未变时不重复发射。
        """
        if self._status_mode is mode:
            return
        self._status_mode = mode
        selected_mode = mode is StatusFilterMode.SELECTED
        previous = [check.blockSignals(True) for check in self._status_checks.values()]
        try:
            for check in self._status_checks.values():
                check.setEnabled(selected_mode)
                if not selected_mode:
                    check.setChecked(True)  # 点击全部状态 = 恢复全勾选、清除状态限制
        finally:
            for check, was_blocked in zip(
                self._status_checks.values(), previous, strict=True,
            ):
                check.blockSignals(was_blocked)
        self._emit_state()

    def _checked_statuses(self) -> tuple[str, ...]:
        """Return the checked status keys in the fixed option order."""
        return tuple(
            key for key, _label in _STATUS_OPTIONS if self._status_checks[key].isChecked()
        )

    def _emit_state(self) -> None:
        """Build the FilterState snapshot from current controls and emit.

        模式语义（2.9.24）：全部状态 → ``selected_statuses`` 恒空（状态轴不
        设约束）；按所选状态 → 勾选键元组（可空＝零结果，显式标记于
        ``FilterState.zero_status``，绝不隐式回退全库）。``from > to`` 阻止
        发射——保持上一有效筛选并显示内联提示，绝不静默渲染空结果。
        """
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
        selected = (
            self._checked_statuses()
            if self._status_mode is StatusFilterMode.SELECTED else ()
        )
        person_name = (
            self._person_combo.currentText()
            if self._person_combo.currentIndex() >= 0
            else None
        )
        state = FilterState(
            person_id=person_id,
            captured_from=captured_from,
            captured_to=captured_to,
            status_mode=self._status_mode,
            selected_statuses=selected,
            person_name=person_name,
        )
        self._last_state = state
        self.filter_changed.emit(state)
        self._rerender_summary()

    def _rerender_summary(self) -> None:
        """Render the effective-conditions text（含主窗口回填的批次段）."""
        state = self._last_state
        if state is None:
            # 尚无筛选交互（用户可能只选了批次）：仅有批次段时如实展示，
            # 否则保持"未启用筛选"。
            self._summary_label.setText(
                self._run_summary_part or FILTER_SUMMARY_NONE,
            )
            return
        parts: list[str] = []
        if state.person_name:
            parts.append(FILTER_SUMMARY_PERSON.format(name=state.person_name))
        if state.status_mode is StatusFilterMode.SELECTED:
            if state.zero_status:
                # 零选状态：摘要必须表明结果为空——不得显示"未启用筛选"。
                parts.append(FILTER_SUMMARY_STATUS_NONE)
            elif state.selected_statuses:
                status_names = "、".join(
                    self._status_labels[key] for key in state.selected_statuses
                )
                parts.append(FILTER_SUMMARY_STATUS.format(name=status_names))
        if state.captured_from is not None:
            parts.append(FILTER_SUMMARY_TIME_FROM.format(
                date=state.captured_from.strftime(FILTER_DATE_FORMAT),
            ))
        if state.captured_to is not None:
            parts.append(FILTER_SUMMARY_TIME_TO.format(
                date=state.captured_to.strftime(FILTER_DATE_FORMAT),
            ))
        if self._run_summary_part:
            parts.append(self._run_summary_part)
        self._summary_label.setText(
            FILTER_SUMMARY_SEPARATOR.join(parts) if parts else FILTER_SUMMARY_NONE,
        )

    def clear(self) -> None:
        """Reset the panel's three axes（含状态模式回全部状态）and emit ONCE.

        全部控件复位在 blockSignals 下静默完成，末尾单次 ``_emit_state``——
        统一清除路径绝不允许每个控件复位各触发一次查询/刷新（2.9.24 任务
        书：避免重复刷新）。识别批次下拉复位由主窗口统一协调
        （``clear_requested`` → ``_clear_all_filters``），不在本面板。
        """
        self._person_combo.blockSignals(True)
        try:
            self._person_combo.setCurrentIndex(-1)
        finally:
            self._person_combo.blockSignals(False)
        # combo 已 setEditable(True)，lineEdit() 运行时恒非空——守卫仅满足可空注解。
        line_edit = self._person_combo.lineEdit()
        if line_edit is not None:
            line_edit.clear()
        # 状态模式静默复位（不走 _apply_status_mode——那会发射一次）。
        self._status_mode = StatusFilterMode.ALL
        self._status_mode_all_button.setChecked(True)
        previous = [check.blockSignals(True) for check in self._status_checks.values()]
        try:
            for check in self._status_checks.values():
                check.setEnabled(False)
                check.setChecked(True)  # 全部状态＝恢复全勾选
        finally:
            for check, was_blocked in zip(
                self._status_checks.values(), previous, strict=True,
            ):
                check.blockSignals(was_blocked)
        self._time_mode_combo.blockSignals(True)
        try:
            self._time_mode_combo.setCurrentIndex(0)  # 回"全部时间"（隐藏起止编辑）
        finally:
            self._time_mode_combo.blockSignals(False)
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
