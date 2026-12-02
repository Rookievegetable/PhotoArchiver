"""P0-3 regression: FilterBar person axis must stay usable after repopulation.

Manual desktop smoke feedback (Phase A P0-3): after a real Excel import, the
"人员：" label was seen painting over the person combo and the combo stopped
responding to clicks. These tests pin the widget contract through the exact
production sequence — construction-time fill, then a post-import refill —
asserting geometry (no overlap), usability, and content.
"""

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QLabel

from photo_archiver.domain import Person
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.views.filter_bar import FilterBar

def _persons() -> list[Person]:
    """Two real person aggregates (ids are set by Person.__post_init__)."""
    return [Person(name="Alice", identity="A001"), Person(name="Bob", identity="B002")]


def _person_axis_label(bar: FilterBar) -> QLabel:
    """人员轴标签（2.9.29 后控件在滚动内容上——按文案定位保证同坐标系）."""
    labels = [label for label in bar.findChildren(QLabel) if label.text() == "人员："]
    assert labels, "person axis label must exist"
    return labels[0]


def test_person_label_and_combo_do_not_overlap_after_repopulation(qtbot) -> None:
    """The exact production sequence: initial fill, then post-import refill."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.resize(1200, 240)  # 2.9.29：面板含滚动区——给足高度让布局真实展开
    bar.show()

    bar.set_persons(_persons())  # construction-time fill
    bar.set_persons(_persons())  # post-import refill (_on_completed path)

    label = _person_axis_label(bar)
    combo = bar._person_combo
    assert label is not None and combo is not None
    assert not label.geometry().intersects(combo.geometry()), (
        f"label {label.geometry()} overlaps combo {combo.geometry()}"
    )
    # M8 右侧面板化（DEC-06 按图推翻）：纵向布局——人员下拉在标签下方。
    assert combo.geometry().top() >= label.geometry().bottom(), (
        f"combo {combo.geometry()} must sit below label {label.geometry()}"
    )


def test_person_combo_stays_usable_after_repopulation(qtbot) -> None:
    """After refills the combo is enabled, correct, and reset to no-constraint."""
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.resize(1200, 240)  # 2.9.29：面板含滚动区——给足高度让布局真实展开
    bar.show()

    bar.set_persons(_persons())
    bar.set_persons(_persons())

    combo = bar._person_combo
    assert combo.isEnabled()
    assert [combo.itemText(i) for i in range(combo.count())] == [
        text.FILTER_PERSON_UNLOCKED,
        "Alice",
        "Bob",
    ]
    assert combo.placeholderText() == "全部人员"
    assert combo.currentIndex() == 0  # 回「全部人员（未锁定）」＝无人员约束


def test_date_edits_are_managed_by_the_layout_in_custom_time(qtbot) -> None:
    """P0-3 heritage (Batch 4): the date edits stay layout-managed.

    Regression for the Phase 9 gap (an unmanaged date edit floated over the
    Person axis and swallowed its clicks) — re-checked in the custom-time
    mode where the edits are actually visible, against both axis widgets.
    """
    bar = FilterBar()
    qtbot.addWidget(bar)
    bar.resize(1200, 240)  # 2.9.29：面板含滚动区——给足高度让布局真实展开
    bar.show()

    bar._time_mode_combo.setCurrentIndex(1)  # 自定义时间：显示起止编辑
    person_combo = bar._person_combo
    to_edit = bar._to_edit
    from_edit = bar._from_edit

    assert to_edit.isVisible() and from_edit.isVisible()
    assert not to_edit.geometry().intersects(person_combo.geometry()), (
        f"to_edit {to_edit.geometry()} overlaps person combo {person_combo.geometry()}"
    )
    assert not from_edit.geometry().intersects(person_combo.geometry()), (
        f"from_edit {from_edit.geometry()} overlaps person combo {person_combo.geometry()}"
    )
