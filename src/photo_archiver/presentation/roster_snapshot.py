"""代际名单范围快照解析（2.9.26 识别与复核上下文整理）.

以 :class:`~photo_archiver.domain.FaceClusterRun.parameters` 为名单范围权威：
解析规则区分四种快照情况，绝不把未知范围隐式解释为「全部名单」——

==========================  =============================================
快照情况                    处理
==========================  =============================================
键存在且为 ``None``         明确表示该代际使用「全部名单」（锁定口径）
键存在且为有效批次 ID       使用该名单批次（锁定口径）
键不存在                    旧代际无可确认范围 → 要求显式选择
ID 无法解析/批次已不存在    显示明确提示 → 要求显式选择
==========================  =============================================

纯函数＋纯数据（Presentation 层），不持有 Qt 控件——页面/对话框负责把
解析结果渲染成锁定说明或显式覆盖选择器。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from loguru import logger

from photo_archiver.presentation.ui_text import (
    CLUSTER_REVIEW_SCOPE_BATCH_GONE,
    CLUSTER_REVIEW_SCOPE_INVALID,
    CLUSTER_REVIEW_SCOPE_MISSING,
)


class RosterSnapshotState(StrEnum):
    """代际名单快照三态：锁定全部名单／锁定批次／需显式选择."""

    ALL = "all"
    BATCH = "batch"
    REQUIRES_SELECTION = "requires_selection"


@dataclass(frozen=True, slots=True)
class RosterSnapshot:
    """一个聚类代际的名单范围解析结果（UI 渲染与建议口径的唯一来源）."""

    state: RosterSnapshotState
    batch_id: UUID | None = None  # 仅 BATCH 态携带；ALL/REQUIRES 恒 None
    batch_label: str = ""  # BATCH 态的批次展示名
    hint: str = ""  # REQUIRES 态的提示细节（缺失/无效/批次已删）


def resolve_roster_snapshot(
    parameters: dict | None,
    known_batches: Sequence[tuple[UUID | None, str]],
) -> RosterSnapshot:
    """按代际参数快照解析名单范围（绝不静默回落「全部名单」）.

    Args:
        parameters: 聚类代际的参数快照（``FaceClusterRun.parameters``）。
        known_batches: 当前可用名单批次 ``(batch_id, 展示名)``——「全部名单」
            由 ALL 态表达，不在此列。
    """
    if parameters is None or "roster_batch_id" not in parameters:
        return RosterSnapshot(
            RosterSnapshotState.REQUIRES_SELECTION, hint=CLUSTER_REVIEW_SCOPE_MISSING,
        )
    raw = parameters.get("roster_batch_id")
    if raw is None:
        return RosterSnapshot(RosterSnapshotState.ALL)
    try:
        batch_id = UUID(str(raw))
    except (ValueError, TypeError, AttributeError):
        logger.warning(
            "Ignoring malformed roster_batch_id in cluster run parameters: {!r}", raw,
        )
        return RosterSnapshot(
            RosterSnapshotState.REQUIRES_SELECTION,
            hint=CLUSTER_REVIEW_SCOPE_INVALID.format(value=raw),
        )
    for known_id, label in known_batches:
        if known_id is not None and known_id == batch_id:
            return RosterSnapshot(
                RosterSnapshotState.BATCH, batch_id=batch_id, batch_label=label,
            )
    return RosterSnapshot(
        RosterSnapshotState.REQUIRES_SELECTION, hint=CLUSTER_REVIEW_SCOPE_BATCH_GONE,
    )
