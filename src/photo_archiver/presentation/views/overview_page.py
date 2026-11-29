"""Overview page: welcome banner, next-action card, status area, five steps.

Batch 3 (UI/UX 收口) flow-driven workbench home. The widget renders an
:class:`OverviewModel` produced by :class:`OverviewPresenter` and re-emits
the chosen primary action; it performs no queries and holds no business
rules (Widget 不访问 Repository/SQLite, DEP-003/DEP-004).

2.9.23（Owner 任务书：工作台升级为可操作任务首页）：
- 主 CTA 恢复显示（推翻 2026-10-30「概览页不显示 CTA」裁决）——本页成为
  全局唯一下一步入口（照片库页头通用「下一步」按钮随本轮退役）。
- 布局＝标题/欢迎横幅 → 下一步操作卡（按钮＋推荐原因）→ 工作区状态卡
  （五项快照事实）→ 五步流程卡（状态徽章＝符号＋文字，非仅色）。
- 步骤状态三分由模型 :class:`StepState` 明确表达，view 只渲染徽章与文案，
  不从字符串反推业务状态；快照未加载（``loaded=False``）时显示明确说明、
  不渲染无效按钮。
- ``render_model``/``set_busy``/``primary_clicked``/``_primary_button``/
  ``_model`` 签名与属性名不变；任务期经 :func:`set_busy` 禁用。
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation.controllers.overview_presenter import (
    OverviewModel,
    StepState,
)
from photo_archiver.presentation.visual_style import (
    ROLE_PRIMARY,
    assign_label_icon,
    assign_role,
    set_badge_severity,
    style_badge,
    style_banner,
    style_card,
    style_page_subtitle,
    style_page_title,
    style_section_title,
    style_stat_value,
    token,
)

from loguru import logger

_STEP_COUNT = 5


def _badge_spec(state: StepState) -> tuple[str, str]:
    """Map a step state to its badge severity and text（符号＋文字，非仅色）."""
    if state is StepState.DONE:
        return "success", f"{text.OVERVIEW_STEP_DONE_MARK} {text.OVERVIEW_STEP_DONE}"
    if state is StepState.PENDING:
        return "warning", f"{text.OVERVIEW_STEP_TODO_MARK} {text.OVERVIEW_STEP_TODO}"
    return "neutral", f"{text.OVERVIEW_STEP_NONE_MARK} {text.OVERVIEW_STEP_NONE}"


class OverviewPage(QWidget):
    """Checklist of the archival flow with a single guided next action."""

    primary_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the static frame: title, welcome banner, CTA card, status
        card, the five-step strip and the privacy note."""
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        # 参考图基线（Owner 2026-10-30）：页头＝品牌蓝图标 + 大标题。
        header = QWidget(self)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(12)
        page_icon = QLabel(header)
        assign_label_icon(page_icon, "home", token("pa-accent-fg"), 22)
        title = QLabel(text.OVERVIEW_TITLE, header)
        style_page_title(title)
        header_layout.addWidget(page_icon)
        header_layout.addWidget(title)
        header_layout.addStretch()
        layout.addWidget(header)

        # 欢迎横幅（P0-4 Banner 构建块；QSS padding 8px 12px 提供内边距）。
        banner = QFrame(self)
        style_banner(banner, "info")
        banner_layout = QVBoxLayout(banner)
        banner_layout.setContentsMargins(0, 0, 0, 0)
        welcome = QLabel(text.OVERVIEW_WELCOME, banner)
        welcome.setWordWrap(True)
        banner_layout.addWidget(welcome)
        layout.addWidget(banner)

        # 2.9.23 下一步操作卡：全局唯一下一步入口——主按钮（实际动作文案）
        # + 推荐原因说明（来自呈现模型 primary_tooltip，非仅 tooltip）。
        cta_card = QFrame(self)
        style_card(cta_card)
        cta_layout = QVBoxLayout(cta_card)
        cta_layout.setContentsMargins(14, 12, 14, 12)
        cta_layout.setSpacing(8)
        cta_caption = QLabel(text.OVERVIEW_NEXT_CAPTION, cta_card)
        style_section_title(cta_caption)
        cta_layout.addWidget(cta_caption)
        cta_row = QHBoxLayout()
        cta_row.setSpacing(12)
        self._primary_button = QPushButton(cta_card)
        assign_role(self._primary_button, ROLE_PRIMARY)
        self._primary_button.clicked.connect(self._emit_primary)
        cta_row.addWidget(self._primary_button)
        cta_row.addStretch(1)
        cta_layout.addLayout(cta_row)
        self._cta_reason = QLabel(cta_card)
        self._cta_reason.setWordWrap(True)
        style_page_subtitle(self._cta_reason)
        cta_layout.addWidget(self._cta_reason)
        self._cta_card = cta_card
        layout.addWidget(cta_card)

        # 2.9.23 工作区状态卡：五项快照事实（label＋value 纯文本列）；
        # 快照未加载时整卡替换为明确说明（无业务推断，模型 loaded 驱动）。
        status_card = QFrame(self)
        style_card(status_card)
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(14, 12, 14, 12)
        status_layout.setSpacing(8)
        status_caption = QLabel(text.OVERVIEW_STATUS_CAPTION, status_card)
        style_section_title(status_caption)
        status_layout.addWidget(status_caption)
        self._status_cells = QWidget(status_card)
        cells_row = QHBoxLayout(self._status_cells)
        cells_row.setContentsMargins(0, 0, 0, 0)
        cells_row.setSpacing(12)
        self._status_labels: list[QLabel] = []
        self._status_values: list[QLabel] = []
        for _ in range(_STEP_COUNT):
            column = QWidget(self._status_cells)
            column_layout = QVBoxLayout(column)
            column_layout.setContentsMargins(0, 0, 0, 0)
            column_layout.setSpacing(2)
            cell_label = QLabel(column)
            style_page_subtitle(cell_label)
            cell_value = QLabel(column)
            style_stat_value(cell_value)
            column_layout.addWidget(cell_label)
            column_layout.addWidget(cell_value)
            cells_row.addWidget(column, 1)
            self._status_labels.append(cell_label)
            self._status_values.append(cell_value)
        status_layout.addWidget(self._status_cells)
        self._status_unloaded = QLabel(text.OVERVIEW_STATUS_NONE, status_card)
        self._status_unloaded.setWordWrap(True)
        style_page_subtitle(self._status_unloaded)
        self._status_unloaded.setVisible(False)
        status_layout.addWidget(self._status_unloaded)
        self._status_card = status_card
        layout.addWidget(status_card)

        # 五步紧凑横排（阶段 2 §4-B）——五张等宽 QFrame#Card 一行排布，每
        # 卡＝序号 + 标题 + 状态徽章 + 说明；2.9.23 恢复状态徽章（追加轮 23
        # 的「只做指引不做状态」随 CTA 恢复一并推翻），徽章＝符号＋文字。
        self._step_cards: list[QFrame] = []
        self._step_numbers: list[QLabel] = []
        self._step_titles: list[QLabel] = []
        self._step_badges: list[QLabel] = []
        self._step_details: list[QLabel] = []
        steps_row = QHBoxLayout()
        steps_row.setSpacing(12)
        for index in range(_STEP_COUNT):
            card = QFrame(self)
            style_card(card)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 10, 12, 10)
            card_layout.setSpacing(6)
            title_row = QHBoxLayout()
            title_row.setSpacing(8)
            number = QLabel(str(index + 1), card)
            bold_number = number.font()
            bold_number.setBold(True)
            number.setFont(bold_number)
            # 序号与步骤标题顶对齐（步骤条观感：序号锚定卡首）。
            number.setAlignment(Qt.AlignmentFlag.AlignTop)
            step_title = QLabel(card)
            bold = step_title.font()
            bold.setBold(True)
            step_title.setFont(bold)
            step_title.setWordWrap(True)
            badge = QLabel(card)
            style_badge(badge, "neutral")
            title_row.addWidget(number)
            title_row.addWidget(step_title, 1)
            title_row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
            step_detail = QLabel(card)
            step_detail.setWordWrap(True)
            card_layout.addLayout(title_row)
            card_layout.addWidget(step_detail)
            steps_row.addWidget(card, 1)
            self._step_cards.append(card)
            self._step_numbers.append(number)
            self._step_titles.append(step_title)
            self._step_badges.append(badge)
            self._step_details.append(step_detail)
        layout.addLayout(steps_row)

        layout.addStretch()

        privacy = QLabel(text.OVERVIEW_PRIVACY_NOTE, self)
        privacy.setWordWrap(True)
        style_page_subtitle(privacy)
        layout.addWidget(privacy)
        self._model = OverviewModel((), None, "", "")

    @Slot()
    def _emit_primary(self) -> None:
        """Re-emit the rendered primary action id for the window to dispatch."""
        if self._model.primary is not None:
            logger.debug("Overview primary action {} requested", self._model.primary)
            self.primary_clicked.emit(self._model.primary)

    def render_model(self, model: OverviewModel) -> None:
        """Render CTA card, status area and the step strip from the model.

        2.9.23：CTA 恢复显示（有主操作才显示——未加载快照无主操作，不渲染
        无效按钮）；状态区由 ``loaded`` 驱动（未加载＝明确说明，不推断）；
        步骤徽章直接渲染模型三分状态。模型步数不足时多余卡片隐藏（空快照
        → 五卡全隐）。
        """
        self._model = model
        loaded = model.loaded
        self._cta_card.setVisible(loaded and model.primary is not None)
        self._status_card.setVisible(True)
        self._status_cells.setVisible(loaded)
        self._status_unloaded.setVisible(not loaded)
        for index, item in enumerate(model.status_items[:_STEP_COUNT]):
            self._status_labels[index].setText(item.label)
            self._status_values[index].setText(item.value)
        for index, card in enumerate(self._step_cards):
            if index >= len(model.steps):
                card.setVisible(False)
                continue
            card.setVisible(True)
            step = model.steps[index]
            self._step_titles[index].setText(step.label)
            self._step_details[index].setText(step.detail)
            severity, badge_text = _badge_spec(step.state)
            self._step_badges[index].setText(badge_text)
            set_badge_severity(self._step_badges[index], severity)
        has_primary = loaded and model.primary is not None
        self._primary_button.setVisible(has_primary)
        self._primary_button.setText(model.primary_label)
        self._primary_button.setToolTip(model.primary_tooltip)
        self._primary_button.setEnabled(has_primary)
        self._cta_reason.setText(model.primary_tooltip)
        self._cta_reason.setVisible(bool(model.primary_tooltip))

    def set_busy(self, busy: bool, label: str) -> None:
        """Keep the CTA unusable while another long task owns the window."""
        if busy:
            self._primary_button.setEnabled(False)
            self._primary_button.setToolTip(
                text.OVERVIEW_PRIMARY_BUSY.format(label=label),
            )
        elif self._model.primary is not None:
            self._primary_button.setEnabled(True)
            self._primary_button.setToolTip(self._model.primary_tooltip)
