"""FilterBar unit tests — date-range / person / status axes (Batch 4 + M8).

Covers the gated date-range semantics, the person axis placeholder semantics,
the status-axis mode contract（2.9.24：互斥二态「全部状态／按所选状态」；
``filter_changed`` 发 :class:`FilterState` 快照——自选零勾选＝显式零结果，
绝不隐式回退全库）, combinations keep AND semantics across axes, and
``clear()`` returns every panel axis to unset.

Pure widget-level tests over the real ``FilterBar``; no repository is
involved (state emission is the contract under test).
"""

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from datetime import datetime

from PySide6.QtCore import QDateTime

from photo_archiver.domain import MatchStatus, UNMATCHED
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.filter_state import StatusFilterMode
from photo_archiver.presentation.views.filter_bar import FilterBar


class _StateRecorder:
    """Collect filter_changed emissions for assertions."""

    def __init__(self, bar: FilterBar) -> None:
        self.emissions: list[object] = []
        bar.filter_changed.connect(self.emissions.append)

    @property
    def last(self):
        assert self.emissions, "expected at least one filter emission"
        return self.emissions[-1]


def _set(edit, year: int, month: int, day: int) -> None:
    edit.setDateTime(QDateTime(year, month, day, 12, 0, 0))


def _selected_mode(bar: FilterBar) -> None:
    """Switch to 按所选状态 mode（复选框启用，可逐项勾选）."""
    bar._status_mode_selected_button.click()


def _check(bar: FilterBar, key: str, checked: bool = True) -> None:
    """Toggle one status checkbox（状态轴复选框 API 的测试入口；自选模式下用）."""
    bar._status_checks[key].setChecked(checked)


def _uncheck_all(bar: FilterBar) -> None:
    for check in bar._status_checks.values():
        check.setChecked(False)


def test_default_state_is_all_mode_no_constraint(qtbot) -> None:
    """默认「全部状态」模式＝不限制照片状态；复选框全勾选并禁用。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    assert bar.status_mode is StatusFilterMode.ALL
    assert bar._status_mode_all_button.isChecked()
    assert not bar._status_mode_selected_button.isChecked()
    assert all(check.isChecked() for check in bar._status_checks.values())
    assert all(not check.isEnabled() for check in bar._status_checks.values())
    assert recorder.emissions == []  # 构造期零发射（状态先于信号连接）
    # 全部状态模式下勾选状态不参与语义（复选框仅 UI 禁用保护）。
    _check(bar, "pending", False)
    state = recorder.last
    assert state.status_mode is StatusFilterMode.ALL
    assert state.selected_statuses == ()
    assert not state.zero_status


def test_switching_to_selected_mode_enables_checkboxes_and_emits_union(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _selected_mode(bar)

    assert bar.status_mode is StatusFilterMode.SELECTED
    assert bar._status_mode_selected_button.isChecked()
    assert not bar._status_mode_all_button.isChecked()
    assert all(check.isEnabled() for check in bar._status_checks.values())
    # 切入自选模式继承全勾选＝四状态并集（显式契约，非"不限制"）。
    state = recorder.last
    assert state.status_mode is StatusFilterMode.SELECTED
    assert state.selected_statuses == ("pending", "approved", "rejected", "unmatched")
    assert not state.zero_status


def test_selected_mode_zero_check_emits_explicit_zero_state(qtbot) -> None:
    """自选模式零勾选＝显式零结果标记；绝不再发"无筛选"的 None。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _selected_mode(bar)
    _uncheck_all(bar)

    state = recorder.last
    assert state.status_mode is StatusFilterMode.SELECTED
    assert state.selected_statuses == ()
    assert state.zero_status is True  # 主窗口据此直接返回空集


def test_switching_back_to_all_restores_checks_and_clears_restriction(qtbot) -> None:
    """从零勾选切回「全部状态」：恢复全勾选+禁用、清除状态限制（验收 4）。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _selected_mode(bar)
    _uncheck_all(bar)
    assert recorder.last.zero_status
    bar._status_mode_all_button.click()

    state = recorder.last
    assert state.status_mode is StatusFilterMode.ALL
    assert not state.zero_status
    assert all(check.isChecked() for check in bar._status_checks.values())
    assert all(not check.isEnabled() for check in bar._status_checks.values())


def test_set_status_mode_all_keeps_other_axes(qtbot) -> None:
    """空态「显示全部状态」动作：只切模式，人员/时间轴原样保留。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")
    bar.set_persons([alice])
    bar._person_combo.setCurrentIndex(0)

    _selected_mode(bar)
    _uncheck_all(bar)
    bar.set_status_mode_all()

    state = recorder.last
    assert state.status_mode is StatusFilterMode.ALL
    assert state.person_id == alice.id  # 人员轴保留
    assert state.zero_status is False


def test_single_status_emits_selected_state_criteria(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "pending")
    state = recorder.last
    assert state.selected_statuses == ("pending",)
    criteria = state.status_criteria("pending")
    assert criteria.match_status is MatchStatus.PENDING
    assert criteria.captured_from is None and criteria.captured_to is None
    assert state.axes.match_status is None  # 轴条件与状态条件分离


def test_custom_time_mode_emits_both_bounds(qtbot) -> None:
    """Picking 自定义时间 reveals the edits; both datetimes then constrain."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    bar._time_mode_combo.setCurrentIndex(1)
    _set(bar._from_edit, 2023, 1, 1)
    _set(bar._to_edit, 2023, 12, 31)

    state = recorder.last
    assert state.status_mode is StatusFilterMode.ALL  # 状态轴不设约束
    assert state.captured_from == datetime(2023, 1, 1, 12, 0, 0)
    assert state.captured_to == datetime(2023, 12, 31, 12, 0, 0)
    assert state.has_axis_constraints


def test_date_edits_hidden_until_custom_time(qtbot) -> None:
    """The from/to edits only appear on screen in the custom-time mode."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.show()  # isVisible() 只有在窗口实际显示后才反映布局可见性

    assert not bar._from_edit.isVisible()
    assert not bar._to_edit.isVisible()
    bar._time_mode_combo.setCurrentIndex(1)
    assert bar._from_edit.isVisible() and bar._to_edit.isVisible()
    bar._time_mode_combo.setCurrentIndex(0)
    assert not bar._from_edit.isVisible() and not bar._to_edit.isVisible()


def test_from_after_to_blocks_query_and_shows_hint(qtbot) -> None:
    """from > to never emits a state — the previous valid one stays in
    force and the inline hint appears until corrected (Batch 4 decision:
    never a silent empty result)."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.show()  # 内联提示的 isVisible() 断言需要窗口实际显示
    _selected_mode(bar)
    recorder = _StateRecorder(bar)

    bar._time_mode_combo.setCurrentIndex(1)  # valid default range emits once
    _set(bar._from_edit, 2024, 6, 30)        # still valid against "now"
    recorder.emissions.clear()

    _set(bar._to_edit, 2023, 1, 1)  # invalid: from > to

    assert bar._date_warning_label.isVisible()
    assert recorder.emissions == []  # the invalid range was never emitted

    _set(bar._to_edit, 2024, 12, 31)  # corrected
    assert not bar._date_warning_label.isVisible()
    state = recorder.last
    assert state.captured_from == datetime(2024, 6, 30, 12, 0, 0)
    assert state.captured_to == datetime(2024, 12, 31, 12, 0, 0)


def test_date_axis_combines_with_status_axis(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "pending")
    bar._time_mode_combo.setCurrentIndex(1)
    recorder.emissions.clear()
    _set(bar._from_edit, 2023, 5, 1)

    state = recorder.last
    criteria = state.status_criteria("pending")
    assert criteria.match_status is MatchStatus.PENDING
    assert criteria.captured_from == datetime(2023, 5, 1, 12, 0, 0)


def test_multi_status_keeps_fixed_order_and_sentinel(qtbot) -> None:
    """多选状态＝并集（契约键按固定顺序）；"未匹配"为哨兵而非枚举值。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "approved")
    _check(bar, "unmatched")

    state = recorder.last
    assert state.selected_statuses == ("approved", "unmatched")
    assert state.status_criteria("approved").match_status is MatchStatus.APPROVED
    assert state.status_criteria("unmatched").match_status == UNMATCHED
    assert not isinstance(state.status_criteria("unmatched").match_status, MatchStatus)


def test_clear_resets_every_axis_to_unset(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "pending")
    bar._time_mode_combo.setCurrentIndex(1)
    _set(bar._from_edit, 2023, 1, 1)
    bar.clear()

    state = recorder.last
    assert state.status_mode is StatusFilterMode.ALL  # 状态模式回「全部状态」
    assert state.selected_statuses == ()
    assert state.has_axis_constraints is False
    assert all(check.isChecked() for check in bar._status_checks.values())
    assert bar._time_mode_combo.currentIndex() == 0  # back to "全部时间"
    assert not bar._from_edit.isVisible() and not bar._to_edit.isVisible()


def test_changing_date_value_while_custom_reemits(qtbot) -> None:
    """Editing a custom-time date re-emits with the updated value (live)."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    bar._time_mode_combo.setCurrentIndex(1)
    recorder.emissions.clear()
    _set(bar._from_edit, 2023, 5, 1)
    _set(bar._from_edit, 2023, 6, 1)

    state = recorder.last
    assert state.captured_from == datetime(2023, 6, 1, 12, 0, 0)


# ── Person axis (Phase 9, FEAT-P9-2) ─────────────────────────────────────────


def _make_person(name: str):
    from photo_archiver.domain import Person

    return Person(name=name)


def test_person_axis_starts_on_placeholder_no_constraint(qtbot) -> None:
    """未选中人员轴 = 占位态：空列表、currentIndex -1、"全部人员"灰色提示。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    assert bar._person_combo.count() == 0
    assert bar._person_combo.currentIndex() == -1
    assert bar._person_combo.placeholderText() == "全部人员"
    assert bar._person_combo.currentData() is None
    # Emitting through another axis must still carry person_id=None.
    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "pending")
    state = recorder.last
    assert state.person_id is None
    assert state.selected_statuses == ("pending",)


def test_set_persons_populates_combo_and_selection_filters(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")
    bob = _make_person("Bob")

    bar.set_persons([alice, bob])

    assert bar._person_combo.count() == 2  # real entries only — no placeholder item
    assert bar._person_combo.itemText(0) == "Alice"
    # userData carries the id in string form (QVariant identity pitfall).
    from uuid import UUID

    assert UUID(str(bar._person_combo.itemData(0))) == alice.id
    bar._person_combo.setCurrentIndex(0)
    state = recorder.last
    assert state.person_id == alice.id
    assert state.status_mode is StatusFilterMode.ALL  # other axes unaffected
    assert state.has_axis_constraints  # 人员轴带约束


def test_set_persons_empty_keeps_placeholder_no_constraint(qtbot) -> None:
    """Empty person catalog is honestly represented: no entries, no filter."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    bar.set_persons([])

    assert bar._person_combo.count() == 0
    assert bar._person_combo.currentIndex() == -1
    state = recorder.last
    assert state.person_id is None
    assert not state.has_axis_constraints


def test_set_persons_emits_exactly_once(qtbot) -> None:
    """Repopulation never emits spurious per-item states (signals blocked)."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    bar.set_persons([_make_person("Alice"), _make_person("Bob"), _make_person("Carol")])

    assert len(recorder.emissions) == 1  # one final emit, nothing per item
    assert recorder.last.person_id is None  # selection preserved as "All persons"


def test_set_persons_preserves_current_selection(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")
    bob = _make_person("Bob")

    bar.set_persons([alice, bob])
    bar._person_combo.setCurrentIndex(1)  # Bob
    recorder.emissions.clear()

    bar.set_persons([_make_person("Carol"), bob])  # Bob still present

    assert bar._person_combo.currentData() == str(bob.id)
    # findData-set triggers currentIndexChanged → one re-emit, still Bob.
    assert recorder.last.person_id == bob.id


def test_set_persons_resets_selection_when_person_gone(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")

    bar.set_persons([alice])
    bar._person_combo.setCurrentIndex(0)
    recorder.emissions.clear()

    bar.set_persons([_make_person("Bob")])  # Alice no longer exists

    assert bar._person_combo.currentIndex() == -1  # reset to the placeholder state
    assert recorder.last.person_id is None


def test_person_axis_combines_with_status_and_date(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")

    bar.set_persons([alice])
    bar._person_combo.setCurrentIndex(0)
    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "approved")
    bar._time_mode_combo.setCurrentIndex(1)
    recorder.emissions.clear()
    _set(bar._from_edit, 2024, 1, 1)  # 默认 from=一年前，晚于 to 会触发非法区间拦截
    _set(bar._to_edit, 2024, 12, 31)

    state = recorder.last
    criteria = state.status_criteria("approved")
    assert criteria.person_id == alice.id
    assert criteria.match_status is MatchStatus.APPROVED
    assert criteria.captured_to == datetime(2024, 12, 31, 12, 0, 0)


def test_clear_resets_person_axis_too(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")

    bar.set_persons([alice])
    bar._person_combo.setCurrentIndex(0)
    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "pending")
    bar.clear()

    assert recorder.last.person_id is None
    assert bar._person_combo.currentIndex() == -1
    assert all(check.isChecked() for check in bar._status_checks.values())


def test_unmatched_option_emits_sentinel_criteria(qtbot) -> None:
    """ADR-036 D6：状态轴"未匹配"项发 UNMATCHED 哨兵（非 MatchStatus 枚举）。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    assert "unmatched" in bar._status_checks  # 未匹配复选框必须在面板中
    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "unmatched")

    criteria = recorder.last.status_criteria("unmatched")
    assert criteria.match_status == UNMATCHED
    assert not isinstance(criteria.match_status, MatchStatus)


def test_unmatched_combines_with_person_axis(qtbot) -> None:
    """哨兵与人员轴 AND 组合（语义上恒空，但组合本身合法透传）。"""
    from uuid import uuid4

    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    person_id = uuid4()
    bar.set_persons([])
    bar._person_combo.addItem("Alice", str(person_id))
    bar._person_combo.setCurrentIndex(0)
    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "unmatched")

    criteria = recorder.last.status_criteria("unmatched")
    assert criteria.person_id == person_id
    assert criteria.match_status == UNMATCHED


def test_clear_resets_unmatched_back_to_unset(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "unmatched")
    assert recorder.last.selected_statuses == ("unmatched",)
    bar.clear()
    assert recorder.last.status_mode is StatusFilterMode.ALL
    assert not recorder.last.zero_status


# ── Status counts（参考图 M8：复选框带计数）─────────────────────────────────


def test_set_status_counts_renders_counts_beside_labels(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)

    bar.set_status_counts({"pending": 812, "approved": 226, "rejected": 5, "unmatched": 210})

    assert text.FILTER_STATUS_COUNT_FORMAT.format(label="待审核", count=812) \
        == bar._status_checks["pending"].text()
    assert "（226）" in bar._status_checks["approved"].text()
    bar.set_status_counts(None)
    assert bar._status_checks["pending"].text() == "待审核"  # 计数清除


def test_set_status_counts_partial_keys_keep_other_labels(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)

    bar.set_status_counts({"approved": 3})

    assert bar._status_checks["pending"].text() == "待审核"  # 缺键状态保持文案
    assert "（3）" in bar._status_checks["approved"].text()


# ── Summary row + result count (Batch 4 + 2.9.24 模式/批次段) ─────────────────


def test_summary_starts_at_no_filter(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    assert bar._summary_label.text() == text.FILTER_SUMMARY_NONE


def test_set_result_count_updates_the_count_label(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.set_result_count(7)
    assert bar._count_label.text() == text.FILTER_RESULT_COUNT.format(count=7)


def test_summary_lists_all_active_conditions(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")

    bar.set_persons([alice])
    bar._person_combo.setCurrentIndex(0)
    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "pending")  # 待审核
    bar._time_mode_combo.setCurrentIndex(1)
    _set(bar._from_edit, 2023, 1, 1)
    _set(bar._to_edit, 2023, 12, 31)

    summary = bar._summary_label.text()
    assert text.FILTER_SUMMARY_PERSON.format(name="Alice") in summary
    assert text.FILTER_SUMMARY_STATUS.format(name="待审核") in summary
    assert text.FILTER_SUMMARY_TIME_FROM.format(date="2023-01-01") in summary
    assert text.FILTER_SUMMARY_TIME_TO.format(date="2023-12-31") in summary
    assert recorder.last is not None  # 摘要与实际发出的状态快照同源


def test_summary_lists_multi_status_selection(qtbot) -> None:
    """多选状态时摘要列出全部勾选状态（与发射的状态快照同源）。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "approved")
    _check(bar, "rejected")

    summary = bar._summary_label.text()
    assert "已通过" in summary and "已拒绝" in summary
    assert recorder.last.selected_statuses == ("approved", "rejected")


def test_summary_all_mode_omits_status_part(qtbot) -> None:
    """全部状态模式＝不限制状态：摘要不得出现状态段。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    alice = _make_person("Alice")

    bar.set_persons([alice])
    bar._person_combo.setCurrentIndex(0)

    summary = bar._summary_label.text()
    assert text.FILTER_SUMMARY_PERSON.format(name="Alice") in summary
    assert "状态" not in summary  # 无状态段（不限制）


def test_summary_zero_status_declares_empty_result(qtbot) -> None:
    """自选零状态：摘要表明结果为空——不得显示"未启用筛选"。"""
    bar = FilterBar()
    qtbot.addWidget(bar)

    _selected_mode(bar)
    _uncheck_all(bar)

    summary = bar._summary_label.text()
    assert text.FILTER_SUMMARY_STATUS_NONE in summary
    assert summary != text.FILTER_SUMMARY_NONE  # 不是"未启用筛选"


def test_run_filter_part_appends_to_summary_without_emitting(qtbot) -> None:
    """批次段由主窗口回填：进摘要、None 移除，均不触发 filter_changed。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")
    bar.set_persons([alice])
    bar._person_combo.setCurrentIndex(0)
    recorder.emissions.clear()

    bar.set_run_filter_part(text.FILTER_SUMMARY_RUN.format(name="2026-01-01 批次"))

    assert text.FILTER_SUMMARY_RUN.format(name="2026-01-01 批次") in bar.summary_text
    assert recorder.emissions == []  # 摘要回填非筛选变化
    bar.set_run_filter_part(None)
    assert text.FILTER_SUMMARY_RUN.format(name="2026-01-01 批次") not in bar.summary_text


def test_clear_button_requests_window_level_clear(qtbot) -> None:
    """清除按钮不再自清面板——发 clear_requested 由主窗口统一协调（含批次）。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    requested: list[bool] = []
    bar.clear_requested.connect(lambda: requested.append(True))

    bar._clear_button.click()

    assert requested == [True]
    assert recorder.emissions == []  # 按钮本身不触发查询（统一入口单次刷新）


def test_invalid_range_keeps_previous_summary_and_count(qtbot) -> None:
    """A blocked range never rewrites the summary to a condition it didn't apply."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.show()  # 内联提示的 isVisible() 断言需要窗口实际显示
    bar.set_result_count(3)
    _selected_mode(bar)
    _uncheck_all(bar)
    _check(bar, "pending")  # 有效：待审核

    bar._time_mode_combo.setCurrentIndex(1)
    _set(bar._from_edit, 2024, 6, 30)
    # 摘要基线取自最近一次"合法"应用（含自定义模式的默认区间 emission）；
    # 拦截只应阻止非法区间的重写，不应回滚已生效条件。
    summary_before = bar._summary_label.text()
    _set(bar._to_edit, 2023, 1, 1)  # invalid

    assert bar._date_warning_label.isVisible()
    assert bar._summary_label.text() == summary_before  # 仍反映生效筛选
    assert bar._count_label.text() == text.FILTER_RESULT_COUNT.format(count=3)


def test_person_completion_distinguishes_duplicate_names(qtbot) -> None:
    """Owner 2026-11-23 交互审计：同名人员补全显示名附工号/部门后缀区分，
    激活落到各自 id（不再恒落首个 id）。"""
    from photo_archiver.domain import Person
    from photo_archiver.domain.value_objects import PersonIdentity

    bar = FilterBar()
    qtbot.addWidget(bar)
    first = Person(name="张三", identity=PersonIdentity("E001"))
    second = Person(name="张三", identity=PersonIdentity("E002"))
    bar.set_persons([first, second])

    assert len(bar._person_ids_by_name) == 2  # 不再被 setdefault 覆盖成一条
    displays = set(bar._person_ids_by_name)
    assert "张三（E001）" in displays
    assert "张三（E002）" in displays

    bar._on_person_completion_activated("张三（E002）")
    assert bar._person_combo.currentData() == str(second.id)


def test_person_completion_unique_names_unchanged(qtbot) -> None:
    """无重名时补全显示名保持原姓名（行为不回归）。"""
    from photo_archiver.domain import Person

    bar = FilterBar()
    qtbot.addWidget(bar)
    person = Person(name="李四")
    bar.set_persons([person])

    assert list(bar._person_ids_by_name) == ["李四"]
    bar._on_person_completion_activated("李四")
    assert bar._person_combo.currentData() == str(person.id)
