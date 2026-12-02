"""FilterBar 人员搜索接线测试（人员下拉智能搜索，2026-09-05 UI 轮）.

验证补全链路的数据流：输入 → 补全列表按智能排名刷新；补全激活 → 落到
对应人员并发出筛选状态（2.9.24：``filter_changed`` 持 :class:`FilterState`）；
输入过程本身不改变筛选；清除复位「全部人员（未锁定）」项（2.9.26 语义）。
"""

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from photo_archiver.domain import Person
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.views.filter_bar import FilterBar


def _make_person(name: str) -> Person:
    return Person(name=name)


def _make_bar(qtbot) -> tuple[FilterBar, list]:
    bar = FilterBar()
    qtbot.addWidget(bar)
    emissions: list[object] = []
    bar.filter_changed.connect(emissions.append)
    return bar, emissions


def test_completer_lists_all_persons_and_ranks_on_input(qtbot) -> None:
    bar, _ = _make_bar(qtbot)
    bar.set_persons([_make_person("陈1号"), _make_person("陈10号"), _make_person("王五")])

    bar._person_combo.lineEdit().setText("10")

    assert list(bar._person_completer_model.stringList()) == ["陈10号"]

    bar._person_combo.lineEdit().setText("陈")
    # 陈1号/陈10号同层（连续包含、首现位置相同）→ 层内按名称字典序；王五不含"陈"被排除。
    assert list(bar._person_completer_model.stringList()) == ["陈10号", "陈1号"]


def test_typing_alone_does_not_change_criteria(qtbot) -> None:
    bar, emissions = _make_bar(qtbot)
    bar.set_persons([_make_person("Alice"), _make_person("Bob")])
    emissions.clear()

    bar._person_combo.lineEdit().setText("Ali")

    # 2.9.26：未选中＝停在「全部人员（未锁定）」项（0），非占位 -1。
    assert bar._person_combo.currentIndex() == 0
    assert bar._person_combo.currentData() is None
    # 只有无约束的复位发过"无筛选"状态（全部状态模式、无轴约束）。
    assert all(
        e.status_unrestricted and not e.has_axis_constraints
        for e in emissions
    )


def test_completion_activation_selects_person_and_emits_criteria(qtbot) -> None:
    bar, emissions = _make_bar(qtbot)
    alice = _make_person("Alice")
    bar.set_persons([alice, _make_person("Bob")])
    emissions.clear()

    bar._on_person_completion_activated("Alice")

    assert bar._person_combo.currentData() == str(alice.id)
    assert emissions[-1].person_id == alice.id


def test_clear_resets_search_text_and_selection(qtbot) -> None:
    bar, emissions = _make_bar(qtbot)
    bar.set_persons([_make_person("Alice"), _make_person("Bob")])
    bar._person_combo.lineEdit().setText("Ali")
    bar._person_combo.setCurrentIndex(1)  # 锁定 Alice（0＝未锁定项）
    emissions.clear()

    bar.clear()

    # 2.9.26：复位＝回「全部人员（未锁定）」项；可编辑框镜像该项文本。
    assert bar._person_combo.lineEdit().text() == text.FILTER_PERSON_UNLOCKED
    assert bar._person_combo.currentIndex() == 0
    assert bar._person_combo.placeholderText() == "全部人员"
    assert emissions[-1].person_id is None
    assert emissions[-1].status_unrestricted


def test_set_persons_refreshes_search_source(qtbot) -> None:
    bar, _ = _make_bar(qtbot)
    bar.set_persons([_make_person("陈1号")])

    bar._person_combo.lineEdit().setText("陈2")

    assert list(bar._person_completer_model.stringList()) == []
    bar.set_persons([_make_person("陈2号")])
    bar._person_combo.lineEdit().setText("陈2")
    assert list(bar._person_completer_model.stringList()) == ["陈2号"]
