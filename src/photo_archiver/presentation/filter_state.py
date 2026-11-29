"""照片库筛选状态契约（2.9.24）.

显式表达「全部状态／按所选状态」二态与「自选零勾选＝零结果」标记，替代
旧契约里"空元组或 ``None`` 既代表全部结果又代表匹配为空"的双义（旧实现
中"全不选"隐式回退全库）。主窗口查询分支只读本契约的显式字段，绝不再从
元组形状反推业务含义。

纯数据对象（Presentation 层），不持有 Qt 控件引用——FilterBar 负责从控件
状态构建本对象并经 ``filter_changed`` 发射；主窗口负责把本对象翻译成查询
（人员/日期/状态 AND，被选状态之间 OR，识别批次交集在主窗口叠加）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from photo_archiver.domain import MatchStatus, PhotoSearchCriteria, UNMATCHED


class StatusFilterMode(StrEnum):
    """状态筛选模式：全部状态（不限制）／按所选状态（勾选并集）."""

    ALL = "all"
    SELECTED = "selected"


@dataclass(frozen=True, slots=True)
class FilterState:
    """FilterBar → 主窗口的完整筛选快照（人员/日期/状态三轴 + 状态模式）.

    ``selected_statuses`` 为契约键（``pending/approved/rejected/unmatched``）
    按复选框固定顺序排列；仅在 ``status_mode`` 为 :attr:`StatusFilterMode.SELECTED`
    时参与查询语义。
    """

    person_id: UUID | None
    captured_from: datetime | None
    captured_to: datetime | None
    status_mode: StatusFilterMode
    selected_statuses: tuple[str, ...]
    person_name: str | None = None

    @property
    def zero_status(self) -> bool:
        """自选模式零勾选：明确匹配零项——绝不回退全库查询."""
        return (
            self.status_mode is StatusFilterMode.SELECTED
            and not self.selected_statuses
        )

    @property
    def has_axis_constraints(self) -> bool:
        """人员/日期轴是否带约束（决定"全部状态"模式走查询还是 list_all）."""
        return bool(self.person_id or self.captured_from or self.captured_to)

    @property
    def axes(self) -> PhotoSearchCriteria:
        """人员+日期轴条件（状态计数用；零选状态时同样保留这些轴）."""
        return PhotoSearchCriteria(
            person_id=self.person_id,
            match_status=None,
            captured_from=self.captured_from,
            captured_to=self.captured_to,
        )

    def status_criteria(self, key: str) -> PhotoSearchCriteria:
        """单状态 criteria（人员/日期轴 AND 单状态；"unmatched"＝哨兵）."""
        match_status = UNMATCHED if key == "unmatched" else MatchStatus(key)
        return PhotoSearchCriteria(
            person_id=self.person_id,
            match_status=match_status,  # type: ignore[arg-type]
            captured_from=self.captured_from,
            captured_to=self.captured_to,
        )
