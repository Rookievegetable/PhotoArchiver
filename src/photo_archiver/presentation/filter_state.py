"""照片库筛选状态契约（2.9.24 引入；2.9.25 按 Owner 指示改为勾选集驱动）.

显式表达状态轴三态语义，替代旧契约里"空元组或 ``None`` 既代表全部结果又
代表匹配为空"的双义。2.9.25（Owner：只保留全选键与取消全选键）：状态轴
不再有显式模式控件——语义由复选框勾选集直接驱动：

- **全选**（勾选集 = 全部契约键）＝不限制照片状态（状态轴无约束）；
- **取消全选**（勾选集为空）＝明确匹配零项（:attr:`FilterState.zero_status`），
  绝不隐式回退全库——2.9.24 核心语义保留；
- **部分勾选**＝逐状态并集（主窗口按出现序去重合并）。

纯数据对象（Presentation 层），不持有 Qt 控件引用——FilterBar 负责从控件
状态构建本对象并经 ``filter_changed`` 发射；主窗口负责把本对象翻译成查询
（人员/日期/状态 AND，被选状态之间 OR，识别批次交集在主窗口叠加）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from photo_archiver.domain import MatchStatus, PhotoSearchCriteria, UNMATCHED

# 状态契约键全集（复选框固定顺序；FilterBar 与本契约共用单源）。
ALL_STATUS_KEYS: tuple[str, ...] = ("pending", "approved", "rejected", "unmatched")


@dataclass(frozen=True, slots=True)
class FilterState:
    """FilterBar → 主窗口的完整筛选快照（人员/日期/状态三轴）.

    ``selected_statuses`` 为勾选状态契约键（按复选框固定顺序）：空集＝零
    结果（显式标记）、全集＝状态轴不设约束、部分集＝并集查询。
    """

    person_id: UUID | None
    captured_from: datetime | None
    captured_to: datetime | None
    selected_statuses: tuple[str, ...]
    person_name: str | None = None

    @property
    def zero_status(self) -> bool:
        """取消全选（勾选集为空）：明确匹配零项——绝不回退全库查询."""
        return not self.selected_statuses

    @property
    def status_unrestricted(self) -> bool:
        """全选（勾选集 = 全部契约键）＝不限制照片状态（状态轴无约束）."""
        return self.selected_statuses == ALL_STATUS_KEYS

    @property
    def has_axis_constraints(self) -> bool:
        """人员/日期轴是否带约束（决定"不限制状态"时走查询还是 list_all）."""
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
