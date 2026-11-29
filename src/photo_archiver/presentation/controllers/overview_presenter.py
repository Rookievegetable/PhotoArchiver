"""Derive the five-step workbench checklist, status area and the single CTA.

Batch 3 (UI/UX 收口) information-architecture presenter: pure presentation
logic that translates the cached :class:`WorkspaceStatus` snapshot (Batch 2)
into a five-step archive checklist, a workspace status area and one primary
call-to-action. No Qt widgets here — the view (:mod:`overview_page`) only
renders the resulting model, and workspace facts are never queried from a
widget (DEP-003/004).

2.9.23（Owner 任务书：工作台升级为可操作任务首页）：
- 步骤状态三分（:class:`StepState`）——「已完成」仅在可证实完成时给出；
  「暂无任务」表示当前没有可处理的数据/结果，绝不冒充完成（快照无法区分
  "均已处理"与"尚无结果"，文案如实呈现两种可能）。
- 新增工作区状态区（:class:`OverviewStatusItem` 五项，全部来自既有快照
  字段，不新增人员/照片总数查询）与 ``loaded`` 标志（快照未加载时 view
  显示明确说明、不渲染无效按钮）。
- 主 CTA 优先级保持既有规则（空库/缺特征→扫描、模型缺失→说明、
  有待复核→前往识别与复核、可归档→归档、缺归档根→设置）；跳转类入口
  文案由 ui_text 纠偏（「前往识别与复核」）。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal, Protocol

from photo_archiver.presentation import ui_text as text

PrimaryActionId = Literal[
    "import", "scan", "review", "archive", "settings", "model",
]


class StepState(StrEnum):
    """One checklist step's verifiable state（已完成/待处理/暂无任务三分）.

    「暂无」≠「已完成」：count 为 0 时快照无法区分"已处理完毕"与"尚无
    结果"，只有存在正向证据（如已批准成果）才允许报「已完成」。
    """

    DONE = "done"
    PENDING = "pending"
    NONE = "none"


class _WorkspaceSnapshot(Protocol):
    """Minimal read-side port the presenter needs from WorkspaceController."""

    @property
    def status(self):  # noqa: ANN202 - Protocol returns WorkspaceStatus | None
        """Return the cached workspace snapshot (or None before first refresh)."""
        ...

    def feature_guidance(self):  # noqa: ANN202
        """Return feature-extraction availability + first unmet prerequisite."""
        ...

    def archive_guidance(self):  # noqa: ANN202
        """Return archive availability + first unmet prerequisite."""
        ...

    def review_guidance(self):  # noqa: ANN202
        """Return the review-queue guidance (empty state or pending count)."""
        ...


@dataclass(frozen=True, slots=True)
class OverviewStep:
    """One checklist row: step label, verifiable state and the live facts."""

    label: str
    state: StepState
    detail: str


@dataclass(frozen=True, slots=True)
class OverviewStatusItem:
    """One workspace status cell: fixed label plus a fact value（纯文本）."""

    label: str
    value: str


@dataclass(frozen=True, slots=True)
class OverviewModel:
    """Render-ready workbench: steps, status cells and at most one action."""

    steps: tuple[OverviewStep, ...]
    primary: PrimaryActionId | None
    primary_label: str
    primary_tooltip: str
    status_items: tuple[OverviewStatusItem, ...] = ()
    loaded: bool = True


_PRIMARY_LABELS = {
    "import": text.OVERVIEW_PRIMARY_IMPORT,
    "scan": text.OVERVIEW_PRIMARY_SCAN,
    "review": text.OVERVIEW_PRIMARY_REVIEW,
    "archive": text.OVERVIEW_PRIMARY_ARCHIVE,
    "settings": text.OVERVIEW_PRIMARY_SETTINGS,
    "model": text.OVERVIEW_PRIMARY_MODEL,
}


class OverviewPresenter:
    """Translate the cached workspace snapshot into workbench guidance."""

    def __init__(self, workspace: _WorkspaceSnapshot) -> None:
        """Hold the WorkspaceController-like collaborator (read-only use)."""
        self._workspace = workspace

    def build(self) -> OverviewModel:
        """Compose the checklist, status area and the single next step.

        任务书 §3：特征提取随扫描自动进行——第 3 步按"缺特征照片数"判定，
        缺特征时的主 CTA 指向扫描（增量补齐）；流程主链为
        导入 → 扫描（登记+特征）→ 识别与复核 → 归档。``None`` 主操作 +
        ``loaded=False`` 表示快照尚未加载（view 显示说明、不渲染按钮）。
        """
        status = self._workspace.status
        if status is None:
            return OverviewModel(
                steps=(), primary=None, primary_label="",
                primary_tooltip=text.OVERVIEW_STATUS_NONE,
                status_items=(), loaded=False,
            )
        feature_guidance = self._workspace.feature_guidance()
        archive_guidance = self._workspace.archive_guidance()
        review_guidance = self._workspace.review_guidance()
        # 步骤状态三分（状态规则唯一来源；view 只渲染，不从文案反推）：
        # 1/2 步＝数据存在性；第 3 步＝缺特征数；第 4 步＝待复核数（为 0 且
        # 存在已批准成果才报完成）；第 5 步＝可归档数（为 0 一律「暂无」——
        # 快照无"已归档数"，无法证实归档链路已完成）。
        if status.has_photos:
            features_state = (
                StepState.DONE if status.pending_match_count == 0
                else StepState.PENDING
            )
        else:
            features_state = StepState.NONE
        if status.pending_review_count:
            review_state = StepState.PENDING
        elif status.archivable_count:
            review_state = StepState.DONE  # 队列已清且存在已批准成果
        else:
            review_state = StepState.NONE
        archive_state = (
            StepState.PENDING if status.archivable_count else StepState.NONE
        )
        steps = (
            OverviewStep(
                text.OVERVIEW_STEP_IMPORT,
                StepState.DONE if status.has_persons else StepState.PENDING,
                text.OVERVIEW_STEP_IMPORT_DONE if status.has_persons
                else text.OVERVIEW_STEP_IMPORT_TODO,
            ),
            OverviewStep(
                text.OVERVIEW_STEP_SCAN,
                StepState.DONE if status.has_photos else StepState.PENDING,
                text.OVERVIEW_STEP_SCAN_DONE if status.has_photos
                else text.OVERVIEW_STEP_SCAN_TODO,
            ),
            OverviewStep(
                text.OVERVIEW_STEP_FEATURES, features_state,
                feature_guidance.tooltip,
            ),
            OverviewStep(
                text.OVERVIEW_STEP_REVIEW, review_state,
                text.OVERVIEW_STEP_REVIEW_NONE if review_state is StepState.NONE
                else review_guidance.tooltip,
            ),
            OverviewStep(
                text.OVERVIEW_STEP_ARCHIVE, archive_state,
                text.OVERVIEW_STEP_ARCHIVE_NONE if archive_state is StepState.NONE
                else (
                    archive_guidance.tooltip if archive_guidance.tooltip
                    else text.OVERVIEW_STEP_ARCHIVE_NOTE
                ),
            ),
        )
        status_items = (
            OverviewStatusItem(
                text.OVERVIEW_STATUS_LABEL_PERSONS,
                text.OVERVIEW_STATUS_PERSONS_OK if status.has_persons
                else text.OVERVIEW_STATUS_PERSONS_NONE,
            ),
            OverviewStatusItem(
                text.OVERVIEW_STATUS_LABEL_PHOTOS,
                text.OVERVIEW_STATUS_PHOTOS_OK if status.has_photos
                else text.OVERVIEW_STATUS_PHOTOS_NONE,
            ),
            OverviewStatusItem(
                text.OVERVIEW_STATUS_LABEL_FEATURES,
                text.OVERVIEW_STATUS_FEATURES_READY
                if status.has_photos and status.pending_match_count == 0
                else (
                    text.OVERVIEW_STATUS_COUNT_PHOTOS.format(
                        count=status.pending_match_count,
                    )
                    if status.pending_match_count
                    else text.OVERVIEW_STATUS_NONE_VALUE
                ),
            ),
            OverviewStatusItem(
                text.OVERVIEW_STATUS_LABEL_REVIEW,
                text.OVERVIEW_STATUS_COUNT_ITEMS.format(
                    count=status.pending_review_count,
                )
                if status.pending_review_count
                else text.OVERVIEW_STATUS_NONE_VALUE,
            ),
            OverviewStatusItem(
                text.OVERVIEW_STATUS_LABEL_ARCHIVE,
                text.OVERVIEW_STATUS_COUNT_PHOTOS.format(
                    count=status.archivable_count,
                )
                if status.archivable_count
                else text.OVERVIEW_STATUS_NONE_VALUE,
            ),
        )
        if not status.has_photos:
            # 扫描（登记+特征）在无模型时也可登记——先扫后装模型可增量补齐。
            primary: PrimaryActionId = "scan"
        elif feature_guidance.next_action == "model":
            primary = "model"
        elif status.pending_match_count:
            # 缺特征照片由下一次扫描按增量规则补齐——CTA 指向扫描。
            primary = "scan"
        elif status.pending_review_count:
            primary = "review"
        elif archive_guidance.enabled:
            primary = "archive"
        elif archive_guidance.next_action == "settings":
            primary = "settings"
        else:
            primary = "scan"
        tooltip = {
            "model": feature_guidance.tooltip,
            "scan": feature_guidance.tooltip if (
                status.pending_match_count or not status.has_photos
            ) else text.OVERVIEW_STEP_SCAN_TODO,
            "archive": archive_guidance.tooltip,
            "settings": archive_guidance.tooltip,
            "review": review_guidance.tooltip,
        }.get(primary, "")
        return OverviewModel(
            steps=steps,
            primary=primary,
            primary_label=_PRIMARY_LABELS.get(primary, ""),
            primary_tooltip=tooltip,
            status_items=status_items,
            loaded=True,
        )
