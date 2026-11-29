"""OverviewPresenter state matrix (Batch 3 IA) — pure logic, no Qt.

The presenter consumes the cached WorkspaceStatus snapshot via the real
WorkspaceController guidance translation; no repository, no widget, no
worker is involved. 2.9.23（任务首页升级）：步骤状态三分（已完成/待处理/
暂无任务）、状态区五项事实与 loaded 标志一并在此核对面。
"""

from dataclasses import replace
from unittest.mock import Mock

import pytest

from photo_archiver.application.dtos.workspace import (
    ModelAvailability, WorkspaceStatus,
)
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.controllers.overview_presenter import (
    OverviewPresenter, StepState,
)
from photo_archiver.presentation.controllers.workspace_controller import (
    WorkspaceController,
)

READY = WorkspaceStatus(
    has_persons=True, has_photos=True, pending_match_count=3,
    pending_review_count=2, archivable_count=1, archive_root_available=True,
    model_availability=ModelAvailability.AVAILABLE,
)
EMPTY = replace(
    READY, has_persons=False, has_photos=False, pending_match_count=0,
    pending_review_count=0, archivable_count=0, archive_root_available=False,
)
DONE, PENDING, NONE = StepState.DONE, StepState.PENDING, StepState.NONE


def _presenter(status: WorkspaceStatus | None) -> OverviewPresenter:
    """Build the presenter over a real controller with a pre-cached snapshot."""
    controller = WorkspaceController(Mock())  # query never reached below.
    controller.status = status
    return OverviewPresenter(controller)


def test_missing_snapshot_renders_nothing_and_no_primary() -> None:
    model = _presenter(None).build()
    assert model.steps == ()
    assert model.primary is None
    assert model.primary_label == ""
    assert model.primary_tooltip == text.OVERVIEW_STATUS_NONE
    assert model.status_items == ()
    assert model.loaded is False  # view 据此显示未加载说明、不渲染按钮


def test_ready_state_lists_five_steps_with_flow_semantics() -> None:
    model = _presenter(READY).build()
    assert [step.label for step in model.steps] == [
        text.OVERVIEW_STEP_IMPORT, text.OVERVIEW_STEP_SCAN,
        text.OVERVIEW_STEP_FEATURES, text.OVERVIEW_STEP_REVIEW,
        text.OVERVIEW_STEP_ARCHIVE,
    ]
    # 3 缺特征 / 2 待复核 / 1 可归档：前两步完成、后三步待处理。
    assert [step.state for step in model.steps] == [
        DONE, DONE, PENDING, PENDING, PENDING,
    ]
    assert model.steps[2].detail == text.WORKSPACE_MATCH_READY.format(count=3)
    assert model.loaded is True


def test_ready_state_area_carries_the_five_snapshot_facts() -> None:
    model = _presenter(READY).build()
    assert [(item.label, item.value) for item in model.status_items] == [
        (text.OVERVIEW_STATUS_LABEL_PERSONS, text.OVERVIEW_STATUS_PERSONS_OK),
        (text.OVERVIEW_STATUS_LABEL_PHOTOS, text.OVERVIEW_STATUS_PHOTOS_OK),
        (text.OVERVIEW_STATUS_LABEL_FEATURES,
         text.OVERVIEW_STATUS_COUNT_PHOTOS.format(count=3)),
        (text.OVERVIEW_STATUS_LABEL_REVIEW,
         text.OVERVIEW_STATUS_COUNT_ITEMS.format(count=2)),
        (text.OVERVIEW_STATUS_LABEL_ARCHIVE,
         text.OVERVIEW_STATUS_COUNT_PHOTOS.format(count=1)),
    ]


def test_empty_library_primary_is_scan() -> None:
    # 任务书 §3：扫描（登记+特征）不再要求名单——空库主 CTA 指向扫描。
    model = _presenter(EMPTY).build()
    assert model.primary == "scan"
    assert model.primary_label == text.OVERVIEW_PRIMARY_SCAN
    assert model.primary_tooltip == text.REFUSAL_NO_PHOTOS
    # 空库：第 3/4/5 步＝「暂无」（无数据可处理），绝不冒充已完成。
    assert [step.state for step in model.steps] == [
        PENDING, PENDING, NONE, NONE, NONE,
    ]
    assert model.steps[3].detail == text.OVERVIEW_STEP_REVIEW_NONE
    assert model.steps[4].detail == text.OVERVIEW_STEP_ARCHIVE_NONE
    assert [(item.label, item.value) for item in model.status_items] == [
        (text.OVERVIEW_STATUS_LABEL_PERSONS, text.OVERVIEW_STATUS_PERSONS_NONE),
        (text.OVERVIEW_STATUS_LABEL_PHOTOS, text.OVERVIEW_STATUS_PHOTOS_NONE),
        (text.OVERVIEW_STATUS_LABEL_FEATURES, text.OVERVIEW_STATUS_NONE_VALUE),
        (text.OVERVIEW_STATUS_LABEL_REVIEW, text.OVERVIEW_STATUS_NONE_VALUE),
        (text.OVERVIEW_STATUS_LABEL_ARCHIVE, text.OVERVIEW_STATUS_NONE_VALUE),
    ]


def test_persons_without_photos_primary_is_scan() -> None:
    model = _presenter(replace(EMPTY, has_persons=True)).build()
    assert model.primary == "scan"
    assert model.primary_label == text.OVERVIEW_PRIMARY_SCAN
    assert [step.state for step in model.steps][0] is DONE


def test_photos_without_persons_feature_complete_follows_archive_chain() -> None:
    # 任务书 §3：特征提取不依赖名单；无缺特征、无待审时走归档链——此处
    # 归档根未配置，主 CTA 指向设置（与全处理库路由一致）。
    model = _presenter(replace(EMPTY, has_photos=True)).build()
    assert model.primary == "settings"
    assert model.primary_label == text.OVERVIEW_PRIMARY_SETTINGS
    # 有照片且缺特征 0＝特征步「已完成」（可证实）；复核/归档仍「暂无」。
    assert [step.state for step in model.steps] == [
        PENDING, DONE, DONE, NONE, NONE,
    ]


def test_pending_match_routes_to_scan_for_delta_extraction() -> None:
    # 任务书 §3：缺特征照片由下一次扫描按增量规则补齐——CTA 指向扫描。
    model = _presenter(READY).build()
    assert model.primary == "scan"
    assert model.primary_label == text.OVERVIEW_PRIMARY_SCAN
    assert model.primary_tooltip == text.WORKSPACE_MATCH_READY.format(count=3)
    assert model.status_items[2].value == text.OVERVIEW_STATUS_COUNT_PHOTOS.format(count=3)


@pytest.mark.parametrize("availability", [
    ModelAvailability.MISSING, ModelAvailability.UNKNOWN,
])
def test_unavailable_model_routes_to_model_help(availability: ModelAvailability) -> None:
    model = _presenter(replace(READY, model_availability=availability)).build()
    assert model.primary == "model"
    assert model.primary_label == text.OVERVIEW_PRIMARY_MODEL


def test_fully_recognized_pending_review_primary_is_review() -> None:
    status = replace(READY, pending_match_count=0)
    model = _presenter(status).build()
    assert model.primary == "review"
    assert model.primary_label == text.OVERVIEW_PRIMARY_REVIEW
    assert model.steps[3].state is PENDING
    assert model.steps[2].state is DONE


def test_archivable_photos_primary_is_archive() -> None:
    status = replace(READY, pending_match_count=0, pending_review_count=0)
    model = _presenter(status).build()
    assert model.primary == "archive"
    assert model.primary_label == text.OVERVIEW_PRIMARY_ARCHIVE
    assert model.steps[4].state is PENDING
    # 队列已清 + 存在已批准成果（archivable>0）＝复核步可证实的「已完成」。
    assert model.steps[3].state is DONE


def test_unavailable_archive_root_routes_to_settings() -> None:
    status = replace(
        READY, pending_match_count=0, pending_review_count=0,
        archivable_count=0, archive_root_available=False,
    )
    model = _presenter(status).build()
    assert model.primary == "settings"
    assert model.primary_label == text.OVERVIEW_PRIMARY_SETTINGS
    assert model.steps[4].state is NONE  # 暂无可归档（根目录也缺）


def test_fully_processed_library_reports_none_not_done_for_review_and_archive() -> None:
    """2.9.23 任务书核心语义：待复核=0 且可归档=0 ≠「已完成」——快照无法
    区分"均已处理"与"尚无结果"，复核/归档步报「暂无」并如实说明。"""
    status = replace(
        READY, pending_match_count=0, pending_review_count=0,
        archivable_count=0,
    )
    model = _presenter(status).build()
    assert model.primary == "scan"
    assert [step.state for step in model.steps] == [
        DONE, DONE, DONE, NONE, NONE,
    ]
    assert model.steps[3].detail == text.OVERVIEW_STEP_REVIEW_NONE
    assert model.steps[4].detail == text.OVERVIEW_STEP_ARCHIVE_NONE
