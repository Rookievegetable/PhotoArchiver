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

from PySide6.QtCore import QDateTime, QPointF, Qt

from photo_archiver.domain import MatchStatus, UNMATCHED
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.filter_state import ALL_STATUS_KEYS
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


def _check(bar: FilterBar, key: str, checked: bool = True) -> None:
    """Toggle one status checkbox（状态轴复选框 API 的测试入口；自选模式下用）."""
    bar._status_checks[key].setChecked(checked)


def _uncheck_all(bar: FilterBar) -> None:
    for check in bar._status_checks.values():
        check.setChecked(False)


def test_default_state_selects_all_and_emits_nothing(qtbot) -> None:
    """默认全选＝不限制照片状态；复选框恒启用；构造期零发射。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    assert all(check.isChecked() for check in bar._status_checks.values())
    assert all(check.isEnabled() for check in bar._status_checks.values())
    assert recorder.emissions == []  # 构造期零发射（状态先于信号连接）
    # 手动取消一项＝部分勾选（并集契约）——语义由勾选集直接驱动。
    _check(bar, "pending", False)
    state = recorder.last
    assert state.status_unrestricted is False
    assert state.selected_statuses == ("approved", "rejected", "unmatched")
    assert not state.zero_status


def test_select_all_button_restores_full_selection_with_single_emission(qtbot) -> None:
    """「全选」＝不限制照片状态；批量置位单次发射。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    bar._select_no_statuses_button.click()  # 先取消全选
    recorder.emissions.clear()
    bar._select_all_statuses_button.click()

    assert len(recorder.emissions) == 1  # 单次发射（勾选批量置位）
    state = recorder.last
    assert state.status_unrestricted is True
    assert state.selected_statuses == ALL_STATUS_KEYS
    assert all(check.isChecked() for check in bar._status_checks.values())


def test_deselect_all_button_emits_explicit_zero_state(qtbot) -> None:
    """「取消全选」＝显式零结果标记；绝不再发"无筛选"的 None。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    bar._select_no_statuses_button.click()

    state = recorder.last
    assert state.selected_statuses == ()
    assert state.zero_status is True  # 主窗口据此直接返回空集


def test_select_all_from_zero_restores_checks_and_clears_restriction(qtbot) -> None:
    """从零勾选点「全选」：恢复全勾选、清除状态限制（验收 4）。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    bar._select_no_statuses_button.click()
    assert recorder.last.zero_status
    bar._select_all_statuses_button.click()

    state = recorder.last
    assert state.status_unrestricted is True
    assert not state.zero_status
    assert all(check.isChecked() for check in bar._status_checks.values())


def test_select_all_statuses_keeps_other_axes(qtbot) -> None:
    """空态「显示全部状态」动作：恢复全选，人员/时间轴原样保留。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")
    bar.set_persons([alice])
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice（0＝未锁定项）

    _uncheck_all(bar)
    bar.select_all_statuses()

    state = recorder.last
    # 锁定态：可见两状态（待审核/已通过）恢复全勾＝该语境的全选。
    assert state.selected_statuses == ("pending", "approved")
    assert state.person_id == alice.id  # 人员轴保留
    assert state.zero_status is False


def test_single_status_emits_selected_state_criteria(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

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
    assert state.status_unrestricted  # 状态轴不设约束（默认全选）
    assert state.captured_from == datetime(2023, 1, 1, 12, 0, 0)
    assert state.captured_to == datetime(2023, 12, 31, 12, 0, 0)
    assert state.has_axis_constraints


def test_date_edits_hidden_until_custom_time(qtbot) -> None:
    """自定义时间显示带可见标签的起止编辑；全部时间全部隐藏."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.show()  # isVisible() 只有在窗口实际显示后才反映布局可见性

    assert not bar._from_label.isVisible() and not bar._from_edit.isVisible()
    assert not bar._to_label.isVisible() and not bar._to_edit.isVisible()
    bar._time_mode_combo.setCurrentIndex(1)
    assert bar._from_label.text() == text.FILTER_FROM_LABEL
    assert bar._to_label.text() == text.FILTER_TO_LABEL
    assert bar._from_label.isVisible() and bar._from_edit.isVisible()
    assert bar._to_label.isVisible() and bar._to_edit.isVisible()
    bar._time_mode_combo.setCurrentIndex(0)
    assert not bar._from_label.isVisible() and not bar._from_edit.isVisible()
    assert not bar._to_label.isVisible() and not bar._to_edit.isVisible()


def test_from_after_to_blocks_query_and_shows_hint(qtbot) -> None:
    """from > to never emits a state — the previous valid one stays in
    force and the inline hint appears until corrected (Batch 4 decision:
    never a silent empty result)."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.show()  # 内联提示的 isVisible() 断言需要窗口实际显示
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

    _uncheck_all(bar)
    _check(bar, "pending")
    bar._time_mode_combo.setCurrentIndex(1)
    _set(bar._from_edit, 2023, 1, 1)
    bar.clear()

    state = recorder.last
    assert state.status_unrestricted  # 清除后恢复全选＝不限制状态
    assert state.selected_statuses == ALL_STATUS_KEYS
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


def test_person_axis_starts_unlocked_no_constraint(qtbot) -> None:
    """人员轴初始＝「全部人员（未锁定）」项：未锁定＝不设人员约束。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    assert bar._person_combo.count() == 1
    assert bar._person_combo.currentIndex() == 0
    assert bar._person_combo.itemText(0) == text.FILTER_PERSON_UNLOCKED
    assert bar._person_combo.currentData() is None
    # Emitting through another axis must still carry person_id=None.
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

    assert bar._person_combo.count() == 3  # 未锁定项 + 真实人员
    assert bar._person_combo.itemText(0) == text.FILTER_PERSON_UNLOCKED
    assert bar._person_combo.itemText(1) == "Alice"
    # userData carries the id in string form (QVariant identity pitfall).
    from uuid import UUID

    assert UUID(str(bar._person_combo.itemData(1))) == alice.id
    bar._person_combo.setCurrentIndex(1)
    state = recorder.last
    assert state.person_id == alice.id
    # 锁定＝状态轴切到两态全选（非"不限制"）——2.9.26 语义。
    assert state.selected_statuses == ("pending", "approved")
    assert state.has_axis_constraints  # 人员轴带约束


def test_set_persons_empty_keeps_unlocked_no_constraint(qtbot) -> None:
    """Empty person catalog is honestly represented: no entries, no filter."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    bar.set_persons([])

    assert bar._person_combo.count() == 1  # 仅"全部人员（未锁定）"项
    assert bar._person_combo.currentIndex() == 0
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
    bar._person_combo.setCurrentIndex(2)  # Bob（0＝未锁定项，1＝Alice）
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
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice
    recorder.emissions.clear()

    bar.set_persons([_make_person("Bob")])  # Alice no longer exists

    # 回到「全部人员（未锁定）」项＝解除人员约束（占位语义已被未锁定项取代）。
    assert bar._person_combo.currentIndex() == 0
    assert recorder.last.person_id is None


def test_person_axis_combines_with_status_and_date(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")

    bar.set_persons([alice])
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice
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
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice
    _uncheck_all(bar)
    _check(bar, "pending")
    bar.clear()

    assert recorder.last.person_id is None
    assert bar._person_combo.currentIndex() == 0  # 回「全部人员（未锁定）」
    assert all(check.isChecked() for check in bar._status_checks.values())


def test_unmatched_option_emits_sentinel_criteria(qtbot) -> None:
    """ADR-036 D6：状态轴"未匹配"项发 UNMATCHED 哨兵（非 MatchStatus 枚举）。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    assert "unmatched" in bar._status_checks  # 未匹配复选框必须在面板中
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
    bar._person_combo.setCurrentIndex(1)  # 0＝未锁定项，新增 Alice 落在 1
    _uncheck_all(bar)
    _check(bar, "unmatched")

    criteria = recorder.last.status_criteria("unmatched")
    assert criteria.person_id == person_id
    assert criteria.match_status == UNMATCHED


def test_clear_resets_unmatched_back_to_unset(qtbot) -> None:
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _uncheck_all(bar)
    _check(bar, "unmatched")
    assert recorder.last.selected_statuses == ("unmatched",)
    bar.clear()
    assert recorder.last.status_unrestricted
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
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice
    _uncheck_all(bar)
    _check(bar, "pending")  # 待审核
    bar._time_mode_combo.setCurrentIndex(1)
    _set(bar._from_edit, 2023, 1, 1)
    _set(bar._to_edit, 2023, 12, 31)

    summary = bar._summary_label.text()
    assert text.FILTER_SUMMARY_PERSON.format(name="Alice") in summary
    assert text.FILTER_SUMMARY_STATUS.format(name="待审核") in summary
    # 2.9.29：时间两界合并为一段「拍摄时间：起 ~ 止」。
    assert text.FILTER_SUMMARY_TIME.format(start="2023-01-01", end="2023-12-31") in summary
    assert "拍摄自" not in summary and "拍摄至" not in summary  # 旧两段文案已撤
    assert recorder.last is not None  # 摘要与实际发出的状态快照同源


def test_summary_lists_multi_status_selection(qtbot) -> None:
    """多选状态时摘要列出全部勾选状态（与发射的状态快照同源）。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)

    _uncheck_all(bar)
    _check(bar, "approved")
    _check(bar, "rejected")

    summary = bar._summary_label.text()
    assert "已通过" in summary and "已拒绝" in summary
    assert recorder.last.selected_statuses == ("approved", "rejected")


def test_summary_all_mode_omits_status_part(qtbot) -> None:
    """解锁恢复全局全选＝不限制状态：摘要不得出现状态段（锁定态有状态段）."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    alice = _make_person("Alice")

    bar.set_persons([alice])
    bar._person_combo.setCurrentIndex(1)  # 锁定：两态全选≠不限制→有状态段
    assert "状态：" in bar._summary_label.text()

    bar._person_combo.setCurrentIndex(0)  # 解锁：恢复先前全局勾选（此处为全选）
    summary = bar._summary_label.text()
    assert "状态" not in summary  # 无状态段（不限制）
    assert text.FILTER_SUMMARY_PERSON.format(name="Alice") not in summary  # 未锁定＝无人员段


def test_summary_zero_status_declares_empty_result(qtbot) -> None:
    """自选零状态：摘要表明结果为空——不得显示"未启用筛选"。"""
    bar = FilterBar()
    qtbot.addWidget(bar)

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


def test_invalid_range_keeps_previous_summary_and_count(qtbot) -> None:
    """A blocked range never rewrites the summary to a condition it didn't apply."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.show()  # 内联提示的 isVisible() 断言需要窗口实际显示
    bar.set_result_count(3)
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


# ── 名单批次轴与人员锁定（2.9.26 语义＋2.9.29 空间适配）───────────────────────


def _import_batch(file_name: str):
    from datetime import datetime
    from uuid import uuid4

    from photo_archiver.domain.entities.import_batch import (
        BATCH_STATUS_CONFIRMED,
        ImportBatch,
    )
    from photo_archiver.application.dtos.people_admin import ImportBatchSummary

    batch = ImportBatch(
        file_name=file_name,
        file_hash=uuid4().hex,
        source_type="excel",
        status=BATCH_STATUS_CONFIRMED,
        created_at=datetime(2026, 11, 1, 9, 0, 0),
    )
    return ImportBatchSummary(batch=batch, person_count=2)


def test_roster_batch_narrows_person_options(qtbot) -> None:
    """选名单批次＝只收窄人员选项；锁定该批次人员后按人员筛选照片。"""
    from photo_archiver.domain import Person

    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    batch_a = _import_batch("第一批.xlsx")
    batch_b = _import_batch("第二批.xlsx")
    alice = Person(name="Alice", source_batch_id=batch_a.batch.id)
    bob = Person(name="Bob", source_batch_id=batch_b.batch.id)

    bar.set_roster([alice, bob], [batch_a, batch_b])

    assert bar._roster_batch_combo.count() == 3  # 全部批次 + 两个批次
    bar._roster_batch_combo.setCurrentIndex(1)  # 第一批
    assert [bar._person_combo.itemText(i) for i in range(bar._person_combo.count())] == [
        text.FILTER_PERSON_UNLOCKED,
        "Alice",
    ]
    # 名单批次只收窄人员选项——不单独过滤照片（未锁人＝无人员约束）。
    assert recorder.last.person_id is None
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice
    assert recorder.last.person_id == alice.id


def test_roster_batch_change_unlocks_previous_person(qtbot) -> None:
    """换名单批次＝解除上一批次人员的锁定（跨批次人员不可选）。"""
    from photo_archiver.domain import Person

    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    batch_a = _import_batch("第一批.xlsx")
    batch_b = _import_batch("第二批.xlsx")
    alice = Person(name="Alice", source_batch_id=batch_a.batch.id)
    bob = Person(name="Bob", source_batch_id=batch_b.batch.id)

    bar.set_roster([alice, bob], [batch_a, batch_b])
    bar._roster_batch_combo.setCurrentIndex(1)
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice
    assert recorder.last.person_id == alice.id

    bar._roster_batch_combo.setCurrentIndex(2)  # 换第二批

    assert bar._person_combo.currentIndex() == 0  # 回「全部人员（未锁定）」
    assert recorder.last.person_id is None


def test_locking_person_restricts_status_options_and_unlock_restores(qtbot) -> None:
    """锁定人员＝状态轴仅待审核/已通过；解锁＝恢复先前全局勾选（2.9.26）."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    recorder = _StateRecorder(bar)
    alice = _make_person("Alice")

    bar.set_persons([alice])
    _uncheck_all(bar)
    _check(bar, "pending")  # 全局勾选集＝（待审核）
    assert recorder.last.selected_statuses == ("pending",)

    bar._person_combo.setCurrentIndex(1)  # 锁定
    state = recorder.last
    assert state.selected_statuses == ("pending", "approved")  # 两状态全选
    assert not bar._status_checks["rejected"].isVisibleTo(bar._scroll_area.widget())
    assert not bar._status_checks["unmatched"].isVisibleTo(bar._scroll_area.widget())

    _uncheck_all(bar)  # 锁定态下取消两状态
    assert recorder.last.selected_statuses == ()

    bar._person_combo.setCurrentIndex(0)  # 解锁
    state = recorder.last
    assert state.selected_statuses == ("pending",)  # 恢复先前全局勾选
    assert all(
        check.isVisibleTo(bar._scroll_area.widget())
        for check in bar._status_checks.values()
    )


def test_summary_uses_distinct_batch_prefixes(qtbot) -> None:
    """摘要段前缀区分两类批次：人员名单批次／识别批次（2.9.29 文案）."""
    from photo_archiver.domain import Person

    bar = FilterBar()
    qtbot.addWidget(bar)
    batch = _import_batch("名单A.xlsx")
    alice = Person(name="Alice", source_batch_id=batch.batch.id)
    bar.set_roster([alice], [batch])

    bar._roster_batch_combo.setCurrentIndex(1)
    summary = bar._summary_label.text()
    assert text.FILTER_SUMMARY_ROSTER_BATCH.format(
        name=bar._roster_batch_combo.currentText(),
    ) in summary

    bar.set_run_filter_part(text.FILTER_SUMMARY_RUN.format(name="11-01 运行"))
    summary = bar._summary_label.text()
    assert "人员名单批次：" in summary
    assert text.FILTER_SUMMARY_RUN.format(name="11-01 运行") in summary
    assert "名单：" not in summary  # 旧无前缀文案撤除


def test_summary_tooltip_carries_full_text(qtbot) -> None:
    """摘要限行省略后，悬停提示＝完整条件文本（2.9.29 AC）。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    long_run = text.FILTER_SUMMARY_RUN.format(name="超长批次名称" * 20)
    bar.set_run_filter_part(long_run)

    assert bar._summary_label.toolTip() == bar._summary_label.text()
    assert long_run in bar._summary_label.toolTip()  # 全量可读


def test_panel_fixes_title_count_and_summary_outside_scroll_area(qtbot) -> None:
    """标题/结果数/摘要固定，面板无清除入口，筛选控件在滚动区."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.resize(260, 320)
    bar.show()
    bar.set_result_count(7)

    assert not hasattr(bar, "_clear_button")
    assert not hasattr(bar, "clear_requested")
    assert bar._panel_title.parent() is bar
    assert bar._summary_label.parent() is bar
    assert bar._count_label.parent() is bar
    assert bar._date_warning_label.parent() is bar
    # 标题与结果数同一固定首行。
    assert abs(
        bar._panel_title.geometry().center().y()
        - bar._count_label.geometry().center().y()
    ) <= 2
    assert bar._count_label.geometry().left() > bar._panel_title.geometry().left()
    # 筛选控件在滚动内容上（随面板高度滚动）。
    scroll_content = bar._scroll_area.widget()
    assert scroll_content is not None
    assert bar._person_combo.parent() is scroll_content
    assert bar._roster_batch_combo.parent() is scroll_content
    assert bar._status_grid.parent() is scroll_content
    assert bar._status_checks["pending"].parent() is bar._status_grid
    assert bar._scroll_area.widgetResizable() is True
    assert (
        bar._scroll_area.horizontalScrollBarPolicy()
        == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    )
    scrollbar = bar._scroll_area.verticalScrollBar()
    scrollbar.setValue(scrollbar.maximum())
    assert bar._panel_title.isVisible()
    assert bar._count_label.isVisible()
    assert bar._summary_label.isVisible()


def test_status_grid_reflows_between_two_columns_and_one(qtbot) -> None:
    """两列首选宽度超过可用宽度时改单列，状态名称与计数不截断."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    checks = list(bar._status_checks.values())
    grid = bar._status_grid
    first_column = max(checks[index].sizeHint().width() for index in (0, 2))
    second_column = max(checks[index].sizeHint().width() for index in (1, 3))
    two_column_width = first_column + second_column + 6
    single_column_width = max(check.sizeHint().width() for check in checks) + 8

    grid.resize(single_column_width, 140)
    grid.reflow()

    assert grid._columns == 1
    assert [check.geometry().x() for check in checks] == [0, 0, 0, 0]
    assert [check.geometry().y() for check in checks] == sorted(
        check.geometry().y() for check in checks
    )
    assert all(check.width() >= check.sizeHint().width() for check in checks)

    grid.resize(two_column_width + 24, 140)
    grid.reflow()

    assert grid._columns == 2
    assert checks[0].geometry().y() == checks[1].geometry().y()
    assert checks[2].geometry().y() == checks[3].geometry().y()
    assert checks[1].geometry().x() > checks[0].geometry().x()
    assert all(check.width() >= check.sizeHint().width() for check in checks)

    # 计数变长会重新度量；把测试网格设为恰好容得下新单列、容不下
    # 新两列的宽度（原两列宽度不再必然装得下变长后的计数）。
    bar.set_status_counts({"pending": 123456})
    grid.resize(checks[0].sizeHint().width() + 8, 140)
    grid.reflow()
    assert grid._columns == 1
    assert checks[0].width() >= checks[0].sizeHint().width()


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5])
def test_filter_panel_geometry_survives_font_scaling(qtbot, scale: float) -> None:
    """常规/125%/150% 字体下状态文字完整、时间字段不重叠、无横向滚动."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    font = bar.font()
    font.setPointSizeF(font.pointSizeF() * scale)
    bar.setFont(font)
    bar.resize(260, 320)
    bar.set_status_counts(
        {"pending": 812, "approved": 226, "rejected": 5, "unmatched": 210},
    )
    bar._time_mode_combo.setCurrentIndex(1)
    bar.show()
    qtbot.wait(0)

    visible_checks = [
        check for check in bar._status_checks.values() if not check.isHidden()
    ]
    assert all(check.width() >= check.sizeHint().width() for check in visible_checks)
    assert bar._scroll_area.horizontalScrollBar().maximum() == 0
    assert bar._from_label.geometry().bottom() < bar._from_edit.geometry().top()
    assert bar._from_edit.geometry().bottom() < bar._to_label.geometry().top()
    assert bar._to_label.geometry().bottom() < bar._to_edit.geometry().top()
    assert bar._panel_title.isVisible() and bar._summary_label.isVisible()


def test_scroll_area_expands_to_panel_height_with_fixed_header_and_summary(qtbot) -> None:
    """富余高度归中间滚动区，标题/结果数/摘要固定且控件不被拉高。"""
    from PySide6.QtWidgets import QSizePolicy

    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.resize(260, 700)
    bar.set_result_count(7)
    bar.show()
    qtbot.wait(0)

    assert (
        bar._scroll_area.sizePolicy().verticalPolicy()
        == QSizePolicy.Policy.Expanding
    )
    assert bar._scroll_area.height() >= 500
    assert bar._scroll_area.verticalScrollBar().maximum() == 0
    assert bar._panel_title.geometry().bottom() < bar._scroll_area.geometry().top()
    assert bar._scroll_area.geometry().bottom() < bar._summary_label.geometry().top()
    assert bar._summary_label.geometry().bottom() <= bar.height()
    # 复选框仍使用内容高度，不靠放大控件填充侧栏。
    for check in bar._status_checks.values():
        assert check.height() <= check.sizeHint().height() + 2


def test_elided_summary_caps_visible_lines(qtbot) -> None:
    """摘要高度按限行数封顶；文本本身保持全量（导出口径不失真）。"""
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.resize(260, 320)
    bar.show()
    bar.set_run_filter_part(text.FILTER_SUMMARY_RUN.format(name="长批次" * 40))

    metrics = bar._summary_label.fontMetrics()
    assert bar._summary_label.heightForWidth(200) <= (
        3 * metrics.lineSpacing() + 4  # 容差：行高取整
    )
    assert bar._summary_label.text().endswith(text.FILTER_SUMMARY_RUN.format(name="长批次" * 40))


def test_wheel_over_unfocused_combo_scrolls_panel_not_value(qtbot) -> None:
    """滚轮扫过未聚焦下拉＝不换值且可穿透给滚动区（2.9.29 AC7）.

    合成 sendEvent 不走原生 ignore→父级传播链（native 才传播，2.9.9 先例
    同理）——测试模拟 QWidgetWindow 原生循环：先投控件，未接受则转投滚动区
    viewport，分别钉住「不误换值」与「面板滚动」两半契约。
    """
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    from photo_archiver.domain import Person

    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.resize(260, 220)  # 内容高于视口→滚动区可滚
    bar.show()
    batch = _import_batch("名单A.xlsx")
    people = [
        Person(name=f"人员{i:02d}", source_batch_id=batch.batch.id) for i in range(6)
    ]
    bar.set_roster(people, [batch])
    bar._time_mode_combo.setCurrentIndex(1)  # 展开日期控件增加内容高度
    qtbot.wait(0)  # 沉降布局/绘制事件（pytest-qt 拆除竞态教训）

    combo = bar._roster_batch_combo
    assert not combo.hasFocus()
    scrollbar = bar._scroll_area.verticalScrollBar()
    assert scrollbar.maximum() > 0, "test needs scrollable content"
    before_index = combo.currentIndex()

    def wheel(target):
        event = QWheelEvent(
            QPointF(target.rect().center()),
            QPointF(target.mapToGlobal(target.rect().center())),
            QPoint(0, 0),
            QPoint(0, -120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        QApplication.sendEvent(target, event)
        return event

    event = wheel(combo)
    assert not event.isAccepted()  # 下拉未消费滚轮（未聚焦不换值）
    assert combo.currentIndex() == before_index
    wheel(bar._scroll_area.viewport())
    assert scrollbar.value() > 0  # 面板滚动了
