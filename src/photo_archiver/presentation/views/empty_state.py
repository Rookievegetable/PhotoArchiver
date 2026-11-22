"""Shared empty-state composition for page-sized and inline empty surfaces."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from photo_archiver.presentation.visual_style import (
    ROLE_PRIMARY,
    assign_label_icon,
    assign_role,
    style_empty_state_card,
    style_page_subtitle,
    style_section_title,
    token,
)


class EmptyState(QWidget):
    """Centered icon, concise explanation, and an optional recovery action."""

    action_requested = Signal()

    def __init__(
        self,
        title: str,
        detail: str = "",
        *,
        icon_name: str | None = None,
        action_text: str | None = None,
        action_role: str = ROLE_PRIMARY,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        style_empty_state_card(self)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(8)
        outer.addStretch(1)

        if icon_name:
            icon = QLabel(self)
            assign_label_icon(icon, icon_name, token("pa-accent-fg"), 32)
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            outer.addWidget(icon)

        title_label = QLabel(title, self)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setWordWrap(True)
        style_section_title(title_label)
        outer.addWidget(title_label)

        detail_row = QHBoxLayout()
        detail_row.addStretch(1)
        self._detail_label = QLabel(detail, self)
        self._detail_label.setMaximumWidth(560)
        self._detail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._detail_label.setWordWrap(True)
        self._detail_label.setVisible(bool(detail))
        style_page_subtitle(self._detail_label)
        detail_row.addWidget(self._detail_label)
        detail_row.addStretch(1)
        outer.addLayout(detail_row)

        self._action_button: QPushButton | None = None
        if action_text:
            self._action_button = QPushButton(action_text, self)
            assign_role(self._action_button, action_role)
            self._action_button.clicked.connect(self.action_requested.emit)
            outer.addSpacing(4)
            outer.addWidget(self._action_button, 0, Qt.AlignmentFlag.AlignCenter)
        outer.addStretch(1)

    def set_detail(self, detail: str) -> None:
        """Update recoverable detail text without rebuilding the empty surface."""
        self._detail_label.setText(detail)
        self._detail_label.setVisible(bool(detail))

    @property
    def action_button(self) -> QPushButton | None:
        """Expose the optional action for enabled-state and keyboard tests."""
        return self._action_button
