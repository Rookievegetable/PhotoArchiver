"""SettingsDialog — Step 13 user-facing preferences editor.

Modal ``QDialog`` presenting the six ``UserPreferences`` fields with inline
validation. The dialog holds NO business logic:

- load on construction via the injected ``SettingsController``;
- save on ``accept`` only after the candidate passes ``SettingsController.save``;
- validation errors surface as a non-blocking ``QMessageBox`` listing every
  offending field so the user fixes all issues in one pass.

Field layout:
    Theme          QComboBox (system / light / dark)
    Language       QComboBox (system / zh / en) — i18n placeholder
    Default import QFileDialog picker (folder)
    Default export QFileDialog picker (folder)
    Match level    QComboBox (strict / standard / lenient — Owner 2026-11-24
                   数值阈值改为「匹配强度」三档，有效阈值由档位映射产生)
    Max workers     QSpinBox (1 - 32)

The dialog is owned by the caller (passes ``parent``); on ``exec()`` it
returns ``QDialog.Accepted`` after a successful save or ``QDialog.Rejected``
on cancel / validation failure that the user chose to abandon.
"""

from pathlib import Path
import sys

from PySide6.QtCore import QProcess
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from photo_archiver.application.dtos.settings import (
    InvalidPreferencesError,
    MAX_MAX_WORKERS,
    MIN_MAX_WORKERS,
    UserPreferences,
    VALID_LANGUAGES,
    VALID_THEMES,
)
from photo_archiver.presentation.controllers.settings_controller import SettingsController
from photo_archiver.presentation.visual_style import (
    ROLE_PRIMARY,
    ROLE_SECONDARY,
    assign_role,
)
from photo_archiver.presentation.ui_text import (
    SETTINGS_APPEARANCE_GROUP,
    SETTINGS_BROWSE_BUTTON,
    SETTINGS_DIALOG_TITLE,
    SETTINGS_ARCHIVE_ROOT_LABEL,
    SETTINGS_EXPORT_PATH_LABEL,
    SETTINGS_IMPORT_PATH_LABEL,
    SETTINGS_SELECT_ARCHIVE_FOLDER,
    SETTINGS_INVALID_TITLE,
    SETTINGS_LANGUAGE_CHOICES,
    SETTINGS_LANGUAGE_LABEL,
    SETTINGS_MATCH_LEVEL_LABEL,
    SETTINGS_MATCH_LEVEL_LENIENT,
    SETTINGS_MATCH_LEVEL_STANDARD,
    SETTINGS_MATCH_LEVEL_STRICT,
    SETTINGS_MATCH_LEVEL_TOOLTIP,
    SETTINGS_MAX_WORKERS_LABEL,
    SETTINGS_PATHS_GROUP,
    SETTINGS_RECOGNITION_GROUP,
    SETTINGS_RESTART_LATER,
    SETTINGS_RESTART_MESSAGE,
    SETTINGS_RESTART_NOW,
    SETTINGS_RESTART_TITLE,
    SETTINGS_SELECT_EXPORT_FOLDER,
    SETTINGS_SELECT_IMPORT_FOLDER,
    SETTINGS_SAVE_HINT,
    SETTINGS_THEME_CHOICES,
    SETTINGS_THEME_LABEL,
    SETTINGS_USE_SYSTEM_DEFAULT,
    SETTINGS_LANGUAGE_HINT,
)


class SettingsDialog(QDialog):
    """Modal dialog for editing UserPreferences through a SettingsController."""

    def __init__(
        self,
        controller: SettingsController,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize the dialog, load current preferences, and lay out fields.

        Args:
            controller: Bridge to the Application-layer SettingsService. The
                dialog calls ``controller.load()`` once on construction so
                the form starts from the persisted values, not the defaults.
            parent: Optional Qt parent for ownership / cleanup.
        """
        super().__init__(parent)
        self.setWindowTitle(SETTINGS_DIALOG_TITLE)
        self._controller = controller
        self._preferences: UserPreferences | None = None  # lazy-loaded on first showEvent
        self._build_form()
        # Initial widget state uses dataclass defaults until showEvent loads
        # the persisted values, so the dialog is never shown with empty fields.
        self._populate_from_preferences(UserPreferences())

    def showEvent(self, event: QShowEvent) -> None:
        """Load persisted preferences on first show to keep construction cheap.

        Construction-time ``controller.load()`` would hit QSettings (registry /
        plist / conf) synchronously and may block the UI thread on cold reads
        or roaming profiles (review M-5). Deferring to first show keeps the
        constructor fast and only pays the load cost when the user actually
        opens the dialog.
        """
        if self._preferences is None:
            self._preferences = self._controller.load()
            self._populate_from_preferences(self._preferences)
        super().showEvent(event)

    def _build_form(self) -> None:
        """Lay out the six UserPreferences fields in a QFormLayout."""
        # 主题/语言下拉：显示中文标签，userData 携带契约值（system/light/
        # dark、system/zh/en）——持久化与校验契约不变，仅显示层中文化。
        self._theme_combo = QComboBox(self)
        for label, value in SETTINGS_THEME_CHOICES:
            self._theme_combo.addItem(label, value)

        self._language_combo = QComboBox(self)
        for label, value in SETTINGS_LANGUAGE_CHOICES:
            self._language_combo.addItem(label, value)
        self._language_combo.setEnabled(False)
        # ADR-036 D8'：语言占位控件保留但不实装——禁用并明示，避免
        # 用户误以为切换已经生效；原偏好值仍会随其他设置原样回写。
        self._language_hint = QLabel(SETTINGS_LANGUAGE_HINT, self)
        self._language_hint.setWordWrap(True)

        self._import_path_edit = QLineEdit(self)
        self._import_path_edit.setPlaceholderText(SETTINGS_USE_SYSTEM_DEFAULT)
        self._import_browse = QPushButton(SETTINGS_BROWSE_BUTTON, self)
        self._import_browse.clicked.connect(self._on_import_browse)

        self._export_path_edit = QLineEdit(self)
        self._export_path_edit.setPlaceholderText(SETTINGS_USE_SYSTEM_DEFAULT)
        self._export_browse = QPushButton(SETTINGS_BROWSE_BUTTON, self)
        self._export_browse.clicked.connect(self._on_export_browse)

        # G-2（FEAT-14 收尾）：归档根目录——None 时归档回落 AppSettings。
        self._archive_root_edit = QLineEdit(self)
        self._archive_root_edit.setPlaceholderText(SETTINGS_USE_SYSTEM_DEFAULT)
        self._archive_browse = QPushButton(SETTINGS_BROWSE_BUTTON, self)
        self._archive_browse.clicked.connect(self._on_archive_browse)

        # Owner 2026-11-24：数值阈值控件过于专业——改为「匹配强度」三档下拉
        # （严格/标准/宽松，文案含后果说明；有效阈值由档位映射产生，重启生效）。
        self._match_level_combo = QComboBox(self)
        for level, label in (
            ("strict", SETTINGS_MATCH_LEVEL_STRICT),
            ("standard", SETTINGS_MATCH_LEVEL_STANDARD),
            ("lenient", SETTINGS_MATCH_LEVEL_LENIENT),
        ):
            self._match_level_combo.addItem(label, level)
        self._match_level_combo.setToolTip(SETTINGS_MATCH_LEVEL_TOOLTIP)

        self._workers_spin = QSpinBox(self)
        self._workers_spin.setRange(MIN_MAX_WORKERS, MAX_MAX_WORKERS)

        self._appearance_group = QGroupBox(SETTINGS_APPEARANCE_GROUP, self)
        appearance_form = QFormLayout(self._appearance_group)
        appearance_form.addRow(SETTINGS_THEME_LABEL, self._theme_combo)
        appearance_form.addRow(SETTINGS_LANGUAGE_LABEL, self._language_combo)
        appearance_form.addRow(self._language_hint)

        self._paths_group = QGroupBox(SETTINGS_PATHS_GROUP, self)
        paths_form = QFormLayout(self._paths_group)
        paths_form.addRow(SETTINGS_IMPORT_PATH_LABEL, self._import_path_layout())
        paths_form.addRow(SETTINGS_EXPORT_PATH_LABEL, self._export_path_layout())
        paths_form.addRow(SETTINGS_ARCHIVE_ROOT_LABEL, self._archive_root_layout())

        self._recognition_group = QGroupBox(SETTINGS_RECOGNITION_GROUP, self)
        recognition_form = QFormLayout(self._recognition_group)
        recognition_form.addRow(SETTINGS_MATCH_LEVEL_LABEL, self._match_level_combo)
        recognition_form.addRow(SETTINGS_MAX_WORKERS_LABEL, self._workers_spin)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if save_button is not None:
            assign_role(save_button, ROLE_PRIMARY)
        if cancel_button is not None:
            assign_role(cancel_button, ROLE_SECONDARY)

        layout = QVBoxLayout(self)
        layout.addWidget(self._appearance_group)
        layout.addWidget(self._paths_group)
        layout.addWidget(self._recognition_group)
        layout.addStretch(1)
        layout.addWidget(QLabel(SETTINGS_SAVE_HINT))
        layout.addWidget(buttons)

    def _import_path_layout(self) -> QWidget:
        """Wrap the import path edit + browse button in a single horizontal row."""
        wrapper = QWidget(self)
        row = QHBoxLayout(wrapper)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self._import_path_edit, 1)
        row.addWidget(self._import_browse, 0)
        return wrapper

    def _export_path_layout(self) -> QWidget:
        """Wrap the export path edit + browse button in a single horizontal row."""
        wrapper = QWidget(self)
        row = QHBoxLayout(wrapper)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self._export_path_edit, 1)
        row.addWidget(self._export_browse, 0)
        return wrapper

    def _archive_root_layout(self) -> QWidget:
        """Wrap the archive-root edit + browse button in a single horizontal row."""
        wrapper = QWidget(self)
        row = QHBoxLayout(wrapper)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self._archive_root_edit, 1)
        row.addWidget(self._archive_browse, 0)
        return wrapper

    def _populate_from_preferences(self, preferences: UserPreferences) -> None:
        """Set each widget value from the loaded UserPreferences."""
        # findData 按 userData（契约值）回填；值不在选项域时回退首项——
        # 持久化值本应经 validate_preferences 校验，此处仅为防御。
        theme_index = self._theme_combo.findData(preferences.theme)
        self._theme_combo.setCurrentIndex(theme_index if theme_index >= 0 else 0)
        language_index = self._language_combo.findData(preferences.language)
        self._language_combo.setCurrentIndex(language_index if language_index >= 0 else 0)
        self._import_path_edit.setText(
            str(preferences.default_import_path) if preferences.default_import_path is not None else ""
        )
        self._export_path_edit.setText(
            str(preferences.default_export_path) if preferences.default_export_path is not None else ""
        )
        self._archive_root_edit.setText(
            str(preferences.archive_root) if preferences.archive_root is not None else ""
        )
        # 档位恢复用值扫描（QVariant 对字符串枚举比较可靠；未知档位回落标准）。
        level_index = self._match_level_combo.findData(preferences.match_level)
        self._match_level_combo.setCurrentIndex(level_index if level_index >= 0 else 1)
        self._workers_spin.setValue(preferences.max_workers)

    def _on_import_browse(self) -> None:
        """Open a folder picker and write the selected path into the import edit."""
        folder = QFileDialog.getExistingDirectory(self, SETTINGS_SELECT_IMPORT_FOLDER)
        if folder:
            self._import_path_edit.setText(folder)

    def _on_export_browse(self) -> None:
        """Open a folder picker and write the selected path into the export edit."""
        folder = QFileDialog.getExistingDirectory(self, SETTINGS_SELECT_EXPORT_FOLDER)
        if folder:
            self._export_path_edit.setText(folder)

    def _on_archive_browse(self) -> None:
        """Open a folder picker and write the selected path into the archive edit."""
        folder = QFileDialog.getExistingDirectory(self, SETTINGS_SELECT_ARCHIVE_FOLDER)
        if folder:
            self._archive_root_edit.setText(folder)

    def _collect_preferences(self) -> UserPreferences:
        """Read every widget value into a fresh UserPreferences value object."""
        import_text = self._import_path_edit.text().strip()
        export_text = self._export_path_edit.text().strip()
        # 下拉以 userData 携带契约值；回填守卫保证 index >= 0，currentData
        # 恒为 str——isinstance 分支仅类型收窄防御。
        theme_data = self._theme_combo.currentData()
        language_data = self._language_combo.currentData()
        return UserPreferences(
            theme=theme_data if isinstance(theme_data, str) else VALID_THEMES[0],
            language=language_data if isinstance(language_data, str) else VALID_LANGUAGES[0],
            default_import_path=Path(import_text) if import_text else None,
            default_export_path=Path(export_text) if export_text else None,
            archive_root=Path(self._archive_root_edit.text().strip()) if self._archive_root_edit.text().strip() else None,
            match_level=self._match_level_combo.currentData(),
            max_workers=self._workers_spin.value(),
        )

    def _on_save(self) -> None:
        """Validate + persist via the controller, surfacing violations inline.

        ``InvalidPreferencesError`` carries a combined ``; ``-joined message
        from ``validate_preferences``; we display it verbatim so the user
        sees every field that needs fixing in one dialog. The SettingsDialog
        stays open on validation failure (does NOT call ``accept``) so the
        user keeps their edits.
        """
        candidate = self._collect_preferences()
        try:
            self._controller.save(candidate)
        except InvalidPreferencesError as exc:
            QMessageBox.warning(
                self,
                SETTINGS_INVALID_TITLE,
                self._controller.format_validation_error(exc),
            )
            return
        changes = self._restart_required_changes(self._preferences, candidate)
        if changes and self._prompt_restart(changes):
            self._relaunch_application()
            return
        self._preferences = candidate
        self.accept()

    @staticmethod
    def _restart_required_changes(
        old: UserPreferences | None,
        new: UserPreferences,
    ) -> list[str]:
        """返回重启生效字段（主题/匹配强度/最大工作线程数）的变更标签列表.

        Owner 2026-11-25：仅当这些字段相对加载快照发生真实变化时才弹重启
        弹窗——未变更或仅路径类变更不打扰用户。
        """
        if old is None:
            return []
        labels: list[str] = []
        if old.theme != new.theme:
            labels.append(SETTINGS_THEME_LABEL)
        if old.match_level != new.match_level:
            labels.append(SETTINGS_MATCH_LEVEL_LABEL)
        if old.max_workers != new.max_workers:
            labels.append(SETTINGS_MAX_WORKERS_LABEL)
        return labels

    def _prompt_restart(self, changes: list[str]) -> bool:
        """弹出「立即重启/稍后重启」选择；返回是否选择立即重启。"""
        dialog = _RestartPromptDialog(changes, parent=self)
        dialog.exec()
        return dialog.restart_now

    @staticmethod
    def _relaunch_application() -> None:
        """以同一可执行文件与参数重启应用（开发态 python main.py / 打包 exe 同构）。"""
        QProcess.startDetached(sys.executable, sys.argv)
        QApplication.exit(0)


class _RestartPromptDialog(QDialog):
    """「立即重启/稍后重启」选择弹窗（Owner 2026-11-25 重启生效设置项）.

    仅呈现选择，不执行重启——``restart_now`` 记录用户选择，由调用方
    （SettingsDialog._on_save）据此重启或接受。默认焦点在「稍后重启」
    （非破坏性默认，防止误触立即重启丢失在飞工作）。
    """

    def __init__(self, changes: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.restart_now = False
        self.setWindowTitle(SETTINGS_RESTART_TITLE)
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        message = QLabel(
            SETTINGS_RESTART_MESSAGE.format(changes="、".join(changes)), self,
        )
        message.setWordWrap(True)
        layout.addWidget(message)
        buttons = QDialogButtonBox(self)
        now_button = buttons.addButton(
            SETTINGS_RESTART_NOW, QDialogButtonBox.ButtonRole.YesRole,
        )
        later_button = buttons.addButton(
            SETTINGS_RESTART_LATER, QDialogButtonBox.ButtonRole.NoRole,
        )
        later_button.setDefault(True)
        later_button.setFocus()
        now_button.clicked.connect(self._on_restart_now)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_restart_now(self) -> None:
        self.restart_now = True
        self.accept()
