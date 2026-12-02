"""Main application window — Batch 3 flow-driven workbench.

Layout: left sidebar (brand header / five page navigation entries /
bottom settings button) beside a QStackedWidget of reusable pages; a
window-level plugin toolbar keeps plugin actions visible on every page,
and the status bar keeps the task panel (progress, message, cancel)
permanently visible. Maintenance entries (export, duplicate detection,
person deletion) live on the data-tools page; settings opens its dialog
from the sidebar bottom without leaving the current page.

每个页面动作接对应 controller，长耗时走 QtWorkerExecutor，短耗时
（已终审簇查询、archive preview）同步调。所有动作经
TaskCoordinator 全局准入（Batch 1）。
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from pathlib import Path
from uuid import UUID
from typing import TYPE_CHECKING

from PySide6.QtCore import (
    QEvent,
    QObject,
    QSignalBlocker,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Slot,
)
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QCommandLinkButton,
    QFileDialog,
    QFrame,
    QLabel,
    QHBoxLayout,
    QMenu,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QStackedWidget,
    QStatusBar,
    QStyle,
    QStyleOptionViewItem,
    QStyledItemDelegate,
    QToolBar,
    QToolButton,
    QListView,
    QVBoxLayout,
    QWidget,
)

from loguru import logger

if TYPE_CHECKING:
    from photo_archiver.app.context import ApplicationContext
from photo_archiver.application.dtos.export import ExportScope  # noqa: F401  (导出控制器装配契约)
from photo_archiver.application.dtos.plugin_action_result import ActionResult
from photo_archiver.application.services.cluster_folder_export_service import (
    FolderExportResult,
)
from photo_archiver.application.dtos.scan_and_register_photos import (
    ScanRegisterAnalyzeResult,
)
from photo_archiver.domain import (
    UNMATCHED,
    FaceClusterRun,
    MatchStatus,
    Photo,
    PhotoSearchCriteria,
    RecognitionRun,
)
from photo_archiver.presentation.controllers import (
    ArchiveController,
    ClusterFacesController,
    ImportPeopleController,
    RecognitionRunController,
    ScanController,
)
from photo_archiver.presentation.controllers.overview_presenter import (
    OverviewPresenter,
)
from photo_archiver.presentation.controllers.workspace_controller import (
    ActionGuidance, WorkspaceController,
)
from photo_archiver.presentation import ui_text as text
from photo_archiver.presentation import visual_style
from photo_archiver.presentation.filter_state import FilterState
from photo_archiver.presentation.task_coordinator import TaskCoordinator
from photo_archiver.presentation.views.overview_page import OverviewPage
from photo_archiver.presentation.ui_text import (
    STATUS_OPERATION_FAILED,
    STATUS_REFRESH_FAILED,
    STATUS_PROGRESS_UNKNOWN,
    STATUS_TASK_BUSY,
    STATUS_TASK_CANCEL_PROGRESS,
    STATUS_TASK_PREPARING,
    STATUS_TASK_PROGRESS,
    ACTION_ARCHIVE,
    ACTION_CANCEL_TASK,
    ACTION_DELETE_PERSON,
    ACTION_DELETE_PHOTOS,
    ACTION_DETECT_DUPLICATES,
    ACTION_EXPORT_DATA,
    ACTION_IMPORT_PEOPLE,
    ACTION_REANALYZE_ALL,
    ACTION_SCAN_FOLDER,
    ACTION_SETTINGS,
    ARCHIVE_DIALOG_TITLE,
    ARCHIVE_NOTHING_TO_ARCHIVE,
    ARCHIVE_ROOT_SETUP_BUTTON,
    ARCHIVE_ROOT_SETUP_CANCEL,
    ARCHIVE_ROOT_SETUP_PROMPT,
    DELETE_FAILED_MESSAGE,
    DELETE_FAILED_TITLE,
    DELETE_PHOTOS_DONE,
    DELETE_PHOTOS_DONE_TITLE,
    DELETE_PHOTOS_NO_SELECTION,
    DELETE_PHOTOS_NO_SELECTION_TITLE,
    DIALOG_SELECT_PEOPLE_FILE,
    DIALOG_SELECT_PHOTO_FOLDER,
    MAIN_WINDOW_TITLE,
    PEOPLE_FILE_FILTER,
    PERSON_DELETE_DONE,
    PERSON_DELETE_DIALOG_TITLE,
    PLUGIN_ACTION_FAILED,
    PLUGIN_ERROR_TITLE,
    PLUGIN_FAILURE_NO_DETAIL,
    PLUGIN_RESULT_TITLE,
    STATUS_ARCHIVING,
    STATUS_CANCELLING,
    STATUS_CANCEL_FAILED,
    STATUS_EXPORTING,  # noqa: F401  (保留通用导出状态文案给 CLI/旧链)
    STATUS_IMPORT_CONFIRMED,
    STATUS_IMPORT_CONFIRM_ERRORS,
    STATUS_IMPORT_CONFIRM_WORKER,
    STATUS_IMPORT_DRAFT_PARSED,
    IMPORT_PREVIEW_TITLE,
    IMPORT_PREVIEW_EMPTY_FILE,
    LIBRARY_PAGE_TITLE,
    LIBRARY_PAGE_STATS,
    STATUS_MATCH_SUMMARY,
    STATUS_MATCH_UNAVAILABLE,
    STATUS_MATCH_UNREADABLE,
    STATUS_READY,
    STATUS_CLUSTER_SUMMARY,
    STATUS_RUN_SCOPE_SUMMARY,
    STATUS_RUN_SUMMARY,
    STATUS_SCAN_UNAVAILABLE,
    STATUS_SCANNING_FOLDER,
    STATUS_TASK_CANCELLED,
    STATUS_TASK_COMPLETED,
    STATUS_TASK_FAILED,
    STATUS_TASK_STARTED,
    task_label,
)
from photo_archiver.presentation.views.archive_preview_dialog import ArchivePreviewDialog
from photo_archiver.application.commands import (
    ConfirmImportCommand,
    DeletePersonCommand,
    DeletePhotosCommand,
    ParseImportDraftCommand,
    StartSuggestPairingsCommand,
)
from photo_archiver.presentation.views.cluster_export_dialog import ClusterExportDialog
from photo_archiver.presentation.views.filter_bar import FilterBar
from photo_archiver.presentation.views.import_preview_dialog import (
    CONFIRM_SYNC_LIMIT,
    ImportPreviewDialog,
)
from photo_archiver.presentation.views.manual_attribution_dialog import (
    ManualAttributionDialog,
)
from photo_archiver.presentation.views.person_deletion_dialog import PersonDeletionDialog
from photo_archiver.presentation.views.run_deletion_dialog import RunPhotosDeletionDialog
from photo_archiver.presentation.views.people_admin_page import PeopleAdminPage
from photo_archiver.presentation.views.photo_deletion_confirm_dialog import (
    PhotoDeletionConfirmDialog,
)
from photo_archiver.presentation.views.photo_list_delegate import PhotoThumbnailDelegate
from photo_archiver.presentation.views.photo_detail_dialog import PhotoDetailDialog
from photo_archiver.presentation.visual_style import (
    ACTION_CARD_OBJECT_NAME,
    NAV_BRAND_OBJECT_NAME,
    NAV_DIVIDER_OBJECT_NAME,
    NAV_RAIL_OBJECT_NAME,
    NAV_SETTINGS_BUTTON_OBJECT_NAME,
    NAV_SIDEBAR_OBJECT_NAME,
    ROLE_DANGER,
    ROLE_PRIMARY,
    ROLE_SECONDARY,
    ROLE_SUCCESS,
    assign_label_icon,
    assign_role,
    fluent_icon,
    style_banner,
    style_card,
    style_empty_state_card,
    style_page_subtitle,
    style_page_title,
    token,
)
from photo_archiver.presentation.views.plugin_report_dialog import PluginReportDialog
from photo_archiver.presentation.views.cluster_results_dialog import ClusterResultsDialog
from photo_archiver.presentation.views.cluster_range_dialog import ClusterRangeDialog
from photo_archiver.presentation.views.photo_list_model import (
    PHOTO_ID_ROLE, PhotoListModel, STATUS_BADGE_ROLE, THUMBNAIL_ROLE,
)
from photo_archiver.presentation.views.data_processing_page import DataProcessingPage
from photo_archiver.presentation.views.settings_dialog import SettingsDialog
from photo_archiver.plugins import PluginRegistry
from photo_archiver.workers import ConfirmImportTask, QtWorkerRunnable
from photo_archiver.workers.qt_executor import QtWorkerExecutor
from photo_archiver.workers.events import (
    TaskCancelled,
    TaskCompleted,
    TaskFailed,
    TaskProgress,
    TaskStarted,
)

DEFAULT_WINDOW_WIDTH = 1200
DEFAULT_WINDOW_HEIGHT = 800
_PROGRESS_RESOLUTION = 100

# 页面栈索引（SSOT）：0 工作台（概览）/ 1 照片库 / 2 人员名单 / 3 识别与复核
# （数据处理中心）/ 4 数据工具。2.9.16（Owner 2026-11-03）行 3 审核中心退役
# → 数据处理中心；2.9.22（Owner 主导航栏改版）侧栏重组为「品牌区 + 五个
# 页面导航项 + 底部独立设置按钮」——页面导航行与页面栈一一对应（行号即
# 栈索引），设置不再是导航行（按钮触发既有 _settings_action，不切页）。
# 程序化跳转一律引用这些常量，不再散落数字行号。
_PAGE_WORKBENCH = 0
_PAGE_PHOTO_LIBRARY = 1
_PAGE_PEOPLE_ROSTER = 2
_PAGE_RECOGNITION_REVIEW = 3
_PAGE_DATA_TOOLS = 4
# 导航行 ↔ 页面映射（集中定义；当前恒等，页面顺序调整时只改此处）。
_NAV_ROW_TO_PAGE = {
    _PAGE_WORKBENCH: _PAGE_WORKBENCH,
    _PAGE_PHOTO_LIBRARY: _PAGE_PHOTO_LIBRARY,
    _PAGE_PEOPLE_ROSTER: _PAGE_PEOPLE_ROSTER,
    _PAGE_RECOGNITION_REVIEW: _PAGE_RECOGNITION_REVIEW,
    _PAGE_DATA_TOOLS: _PAGE_DATA_TOOLS,
}
_PAGE_TO_NAV_ROW = {page: row for row, page in _NAV_ROW_TO_PAGE.items()}
_NAV_LABELS = (
    text.NAV_WORKBENCH, text.NAV_PHOTO_LIBRARY, text.NAV_PEOPLE_ROSTER,
    text.NAV_RECOGNITION_REVIEW, text.NAV_DATA_TOOLS,
)
# 参考图导航 rail 图标（Owner 2026-10-30 裁决：DEC-10=A 按图推翻）；
# Fluent 系统图标字体离线渲染，缺失时优雅降级为纯文字（visual_style）。
_NAV_ICON_NAMES = ("home", "photo", "people", "folder", "data")
# 侧栏宽度：品牌区 + 五字导航（识别与复核）在 100–150% 缩放均不裁切。
_NAV_RAIL_WIDTH = 200


def _exclusive(label: str) -> Callable:
    """Reserve admission before modal dialogs, queries or nested GUI dispatch."""
    def decorate(method: Callable) -> Callable:
        @wraps(method)
        def guarded(self: "MainWindow", *args: object, **kwargs: object) -> None:
            reservation = self._task_coordinator.reserve(label)
            if reservation is None:
                self._status.showMessage(
                    STATUS_TASK_BUSY.format(label=self._task_coordinator.label)
                )
                return
            try:
                method(self, *args, **kwargs)
            except Exception as exc:  # noqa: BLE001 - GUI boundary
                logger.exception("GUI operation {} failed", label)
                self._status_label.setText(STATUS_OPERATION_FAILED.format(detail=exc))
                QMessageBox.warning(self, label, STATUS_OPERATION_FAILED.format(detail=exc))
            finally:
                self._task_coordinator.release(reservation)
        return guarded
    return decorate


class _NavigationItemDelegate(QStyledItemDelegate):
    """Suppress only the native per-item focus rectangle on the nav rail."""

    def paint(self, painter, option, index) -> None:  # noqa: ANN001  # Qt signature
        option = QStyleOptionViewItem(option)
        option.state &= ~QStyle.StateFlag.State_HasFocus
        super().paint(painter, option, index)


class MainWindow(QMainWindow):
    """Main window for the PhotoArchiver desktop application.

    The window owns no business logic; it delegates button actions to controllers
    and reflects worker task events in widgets. The toolbar (2.9.16 现状) hosts
    plugin actions only; the flow entries live on their pages
    (import → people, scan/archive → photo library, export → data center).
    """

    def __init__(self, context: ApplicationContext) -> None:
        """Initialize the main window with the runtime application context.

        Args:
            context: Assembled runtime context providing services, worker executor,
                and the controllers assembled in :meth:`_build_controllers`.
        """
        super().__init__()
        self.setWindowTitle(MAIN_WINDOW_TITLE)
        self.resize(DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT)
        self._context = context
        self._task_coordinator = TaskCoordinator(self)
        self._current_criteria: PhotoSearchCriteria | None = None
        # 2.9.24 筛选契约：FilterBar 发 FilterState 快照（显式三态——全部
        # 状态/自选 1..N 并集/自选零选＝零结果），替代旧"空元组/None 双义"。
        # 单条镜像语义保留（导出范围 hold point 兼容）。
        self._filter_state: FilterState | None = None
        self._photos_by_id: dict[UUID, Photo] = {}
        self._action_states: dict[QAction, tuple[bool, str]] = {}
        self._workspace_controller = WorkspaceController(context.services.workspace_readiness)
        self._overview_presenter = OverviewPresenter(self._workspace_controller)
        self._build_controllers()
        self._build_actions()
        self._build_toolbar()
        self._load_plugins()
        self._build_central()
        self._build_status()
        self._task_coordinator.changed.connect(self._on_task_state_changed)
        self._task_coordinator.started.connect(self._on_started)
        self._task_coordinator.progress.connect(self._on_progress)
        self._task_coordinator.terminal.connect(self._on_terminal)
        self._refresh_workspace_state()
        self._on_task_state_changed()

    def _build_controllers(self) -> None:
        """Assemble the four controllers from context services + worker executor."""
        # Owner 2026-10-31「卡住 0%」根因修复：批量终审用**专用单线程池**——
        # 照片墙缩略图管线直接占全局线程池（每次刷新重新排队数百个缩略图
        # 任务），批量 runnable 排在队尾永远轮不到（0%、无日志、协调器被
        # 占、后续点击全被拒）。专用池与缩略图饥饿彻底隔离。
        self._pairing_batch_executor = QtWorkerExecutor(
            thread_pool=QThreadPool(), max_workers=1,
        )
        # 任务书 §3 A1：扫描入口提交组合任务（登记 + 增量特征提取）。
        self._scan_controller = ScanController(
            self._context.services.scan_register_analyze,
            self._context.worker_executor,
            parent=self,
        )
        self._import_controller = ImportPeopleController(
            self._context.services.import_people,
            self._context.worker_executor,
            parent=self,
        )
        # review M-3 fix: ArchiveController holds the UseCase only; preview()
        # delegates through the UseCase Protocol so no _planner reflection.
        self._archive_controller = ArchiveController(
            self._context.services.archive_photos,
            self._context.worker_executor,
            parent=self,
        )
        # 阶段 C Commit 3: the recognition entry runs the traceable
        # RecognitionRun flow (RunRecognitionUseCase on the worker); the old
        # MatchPersonsController is no longer wired into any UI entry.
        # The model pack is optional at bootstrap — run_recognition is None
        # then, and the controller refuses submissions with a clear reason.
        self._recognition_run_controller = RecognitionRunController(
            photos=self._context.repositories.photos,
            use_case=self._context.services.run_recognition,
            executor=self._context.worker_executor,
            parent=self,
        )
        # D-4: clustering entry — same worker/single-flight pipeline; the use
        # case is always assembled (clustering reads persisted observations).
        self._cluster_controller = ClusterFacesController(
            use_case=self._context.services.cluster_faces,
            executor=self._context.worker_executor,
            parent=self,
        )
        self._data_center_controller = self._context.data_center_controller
        self._photo_list_controller = self._context.photo_list_controller  # set by bootstrap
        self._settings_controller = self._context.settings_controller  # set by bootstrap (Step 13)
        self._export_controller = self._context.export_controller  # already assembled in ui_assembly (ISSUE-016 fixed)

    def _build_actions(self) -> None:
        """Create every window action once; placement happens per page.

        Instances stay on ``self`` so tests and pages address stable handles;
        the five primary flow actions land on the window-level ``Main``
        toolbar, maintenance actions on the data-tools page, delete-selection
        on the photo-library page, settings on the sidebar bottom, and cancel
        in the status bar (Batch 3 information architecture).
        """
        # 流程序主操作：导入 → 扫描（登记+特征） → 审核 → 归档。
        # 任务书 D1：识别并入扫描，「运行人脸识别」主入口移除；全库重分析
        # 降级为数据工具维护入口（_reanalyze_all_action）。
        self._import_action = QAction(ACTION_IMPORT_PEOPLE, self)
        self._import_action.triggered.connect(self._on_import_clicked)
        self._scan_action = QAction(ACTION_SCAN_FOLDER, self)
        self._scan_action.triggered.connect(self._on_scan_clicked)
        self._archive_action = QAction(ACTION_ARCHIVE, self)
        self._archive_action.triggered.connect(self._on_archive_clicked)
        # 维护操作（数据工具页）。
        self._export_action = QAction(ACTION_EXPORT_DATA, self)
        self._export_action.triggered.connect(self._on_export_clicked)
        self._detect_duplicates_action = QAction(ACTION_DETECT_DUPLICATES, self)
        self._detect_duplicates_action.triggered.connect(
            self._on_detect_duplicates_clicked,
        )
        self._reanalyze_all_action = QAction(ACTION_REANALYZE_ALL, self)
        self._reanalyze_all_action.triggered.connect(self._on_reanalyze_all_clicked)
        self._delete_person_action = QAction(ACTION_DELETE_PERSON, self)
        self._delete_person_action.triggered.connect(self._on_delete_person_clicked)
        # 照片库选择态操作（照片库页）。
        self._delete_photos_action = QAction(ACTION_DELETE_PHOTOS, self)
        self._delete_photos_action.triggered.connect(self._on_delete_photos_clicked)
        # 设置（2.9.22：侧栏底部按钮触发；保留 Ctrl+, 快捷键，需挂到窗口）。
        self._settings_action = QAction(ACTION_SETTINGS, self)
        self._settings_action.setShortcut(QKeySequence("Ctrl+,"))
        self._settings_action.triggered.connect(self._on_settings_clicked)
        # 图标挂到动作——侧栏底部按钮经 defaultAction 自动获得（字体缺失时
        # 优雅降级为纯文字）。
        self._settings_action.setIcon(
            fluent_icon("settings", token("pa-text-secondary")),
        )
        self.addAction(self._settings_action)
        # 取消（状态栏常驻按钮持有）。
        self._cancel_action = QAction(ACTION_CANCEL_TASK, self)
        self._cancel_action.setEnabled(False)
        self._cancel_action.triggered.connect(self._on_cancel_clicked)
        # 任务运行时置灰的冲突入口全集（Batch 1 语义：置灰 + 原因说明）。
        self._plugin_actions: list[QAction] = []
        self._conflicting_actions = [
            self._import_action, self._scan_action,
            self._archive_action, self._export_action,
            self._detect_duplicates_action, self._delete_photos_action,
            self._delete_person_action, self._settings_action,
            self._reanalyze_all_action,
        ]

    def _build_toolbar(self) -> None:
        """Create the plugin-action host bar（Owner 2026-10-30：固定入口栏撤除）.

        四个固定流程动作不再占用此栏：导入人员移入人员与分组页内按钮；
        扫描/审核/归档仍可经照片库页「下一步」按钮与导航页面触达。QToolBar
        对象保留是因为 ADR-038 按 objectName ``Main`` 解析插件挂点——插件
        动作在 :meth:`_add_plugin_actions` 挂载。无插件动作时此栏隐藏（默认
        零插件＝界面上完全不出现），挂载出动作后自动显示。
        """
        toolbar = QToolBar("Main", self)
        # P0-1: the constructor string above is the toolbar's windowTitle, not
        # its objectName — _add_plugin_actions' findChild(QToolBar, "Main")
        # contract only resolves with an explicit objectName. Without this,
        # plugin actions were silently dropped even once discovery worked.
        toolbar.setObjectName("Main")
        # 参考图基线：带图标时显式保持「图标 + 文字」形态（插件动作后续挂载）。
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toolbar.setVisible(False)
        self.addToolBar(toolbar)
        # 图标仍挂到 QAction（任何宿主该动作的控件都获得 Fluent 图标；字体
        # 缺失时优雅降级为纯文字）。QAction 实例与触发链零变化。
        for action, icon_name in (
            (self._import_action, "people"),
            (self._scan_action, "sync"),
            (self._archive_action, "save"),
        ):
            action.setIcon(fluent_icon(icon_name, token("pa-text-secondary")))

    def _load_plugins(self) -> None:
        """Construct the plugin registry and load the configured plugin directory.

        ADR-038（ISSUE-020 裁决①，恢复对外承诺）：设置 ``PLUGINS_DIRECTORY``
        指向插件目录时，启动即 ``load_from_path → enable_all →
        _add_plugin_actions``，插件动作挂载到主工具栏；未配置（默认）则保持
        零加载——示例插件（``examples/plugins/``）仍不自动加载，它们是
        plugin-guide / ADR-026 / ADR-028 的演示代码。加载/启用失败由
        PluginRegistry 错误隔离兜底（坏插件跳过、宿主续运行，ADR-026），
        本方法自身不抛异常。
        """
        self._plugin_registry = PluginRegistry(self._context.plugin_context)
        plugins_directory = self._context.settings.plugins_directory
        if plugins_directory is None:
            logger.info("No PLUGINS_DIRECTORY configured — plugins not loaded")
            return
        self._plugin_registry.load_from_path(plugins_directory)
        self._plugin_registry.enable_all()
        self._add_plugin_actions()
        enabled = len(self._plugin_registry.enabled_plugins)
        errors = len(self._plugin_registry.errors)
        logger.info(
            "Plugins loaded from {}: {} enabled, {} error(s), {} toolbar action(s)",
            plugins_directory,
            enabled,
            errors,
            len(self._plugin_actions),
        )

    def _add_plugin_actions(self) -> None:
        """Add one QAction per plugin action item to the main toolbar.

        Owner 2026-10-30：固定入口栏撤除后此栏只承载插件动作——挂出任何
        动作即显示（插件动作保持用户可见，ADR-038 挂点不变）。
        """
        toolbar = self.findChild(QToolBar, "Main")  # type: ignore[union-attr]
        if toolbar is None:
            return
        for plugin in self._plugin_registry.enabled_plugins.values():
            for action_def in plugin.actions():
                qaction = QAction(action_def.label, self)
                if action_def.tooltip:
                    qaction.setToolTip(action_def.tooltip)
                pid = action_def.id
                qaction.triggered.connect(lambda checked=False, pid=pid: self._on_plugin_action(pid))
                toolbar.addAction(qaction)
                self._plugin_actions.append(qaction)
                self._conflicting_actions.append(qaction)
        if self._plugin_actions:
            toolbar.setVisible(True)

    @_exclusive(PLUGIN_RESULT_TITLE.format(action_id="…"))
    def _on_plugin_action(self, action_id: str) -> None:
        """Dispatch a plugin action click to the owning plugin and render the result.

        B5 v2 收敛：宿主渲染动作结果——plugin.execute_action 返 ActionResult，
        宿主据 status 渲染：success → information 对话框 + payload、failure → warning、
        noop → 续查下一个插件（不应出现因 _add_plugin_actions 已按 id 路由）。
        """
        for plugin in self._plugin_registry.enabled_plugins.values():
            ids_in_plugin = {a.id for a in plugin.actions()}
            if action_id not in ids_in_plugin:
                continue
            try:
                result: ActionResult = plugin.execute_action(action_id)
            except Exception:
                logger.exception("Plugin action {} failed", action_id)
                QMessageBox.warning(
                    self,
                    PLUGIN_ERROR_TITLE,
                    PLUGIN_ACTION_FAILED.format(action_id=action_id),
                )
                return
            self._render_plugin_action_result(action_id, result)
            return

    def _render_plugin_action_result(self, action_id: str, result: object) -> None:
        """Render a plugin ActionResult to the user via report dialog or QMessageBox.

        阶段 1 加固（ADR-026）：``payload: Any`` 改为 ``report: PluginReport | None``——
        ``success + report`` → PluginReportDialog 通用只读报告对话框；
        ``success 无 report`` → 信息提示；``failure`` → 警告提示；``noop`` → 续查。
        """
        if not isinstance(result, ActionResult):
            return  # unexpected shape — silently ignore (defensive)
        title = PLUGIN_RESULT_TITLE.format(action_id=action_id)
        if result.status == "success":
            if result.report is not None:
                dialog = PluginReportDialog(result.report, self)
                dialog.exec()  # type: ignore[attr-defined]
            else:
                QMessageBox.information(self, title, result.message)
        elif result.status == "failure":
            body = result.message or PLUGIN_FAILURE_NO_DETAIL
            QMessageBox.warning(self, title, body)
        # noop → 不渲染（_add_plugin_actions 已按 id 路由，不应走到）

    def _build_central(self) -> None:
        """Assemble the left sidebar and the five stacked pages.

        2.9.22（Owner 主导航栏改版）：侧栏容器自上而下＝品牌区（产品名）
        + 五个页面导航项 + 弹性留白 + 分隔线 + 底部「设置」按钮。设置按钮
        经 ``defaultAction`` 镜像既有 ``_settings_action``——点击即触发该
        动作（打开模态对话框，不切页、不改导航选中态），忙碌置灰随动作
        联动（_conflicting_actions 语义零变化）。
        """
        sidebar = QWidget(self)
        sidebar.setObjectName(NAV_SIDEBAR_OBJECT_NAME)
        # WA_StyledBackground：普通 QWidget 需要它能真正涂出 QSS 背景/边框
        # （与 style_empty_state_card 同一教训）。容器与 rail 同宽固定——
        # 品牌标签的字形回退字体可能比 rail 更宽，容器宽度必须由布局钉死。
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setFixedWidth(_NAV_RAIL_WIDTH)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)

        brand = QLabel(text.NAV_BRAND, sidebar)
        brand.setObjectName(NAV_BRAND_OBJECT_NAME)
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sidebar_layout.addWidget(brand)

        self._nav_list = QListWidget(sidebar)
        # 阶段 2 chrome：导航 rail 的 objectName 挂点（QSS 单源选择器
        # QListWidget#NavRail 用）。仅加 objectName，导航映射/切页行为不变。
        self._nav_list.setObjectName(NAV_RAIL_OBJECT_NAME)
        # 参考图基线（Owner 2026-10-30）：选中项图标用品牌蓝、未选中用次要
        # 文本色——图标按行缓存两套，切换时仅换 QIcon（零导航语义变化）。
        secondary_color = token("pa-text-secondary")
        accent_color = token("pa-accent-fg")
        self._nav_icons_normal: list[object] = []
        self._nav_icons_selected: list[object] = []
        for label, icon_name in zip(_NAV_LABELS, _NAV_ICON_NAMES, strict=True):
            normal_icon = visual_style.fluent_icon(icon_name, secondary_color, 16)
            selected_icon = visual_style.fluent_icon(icon_name, accent_color, 16)
            self._nav_icons_normal.append(normal_icon)
            self._nav_icons_selected.append(selected_icon)
            self._nav_list.addItem(QListWidgetItem(normal_icon, label))
        self._nav_list.setIconSize(QSize(16, 16))
        self._nav_list.setFixedWidth(_NAV_RAIL_WIDTH)
        # Keyboard navigation stays available. QSS outline:none alone does not
        # suppress the Windows 11 per-item focus rectangle, so the delegate
        # clears State_HasFocus while preserving selection and the list ring.
        self._nav_list.setItemDelegate(_NavigationItemDelegate(self._nav_list))
        self._nav_list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._nav_list.currentRowChanged.connect(self._on_nav_changed)
        # stretch=1：rail 吃满品牌区与底部设置之间的剩余高度（条目顶部对齐）
        # ——否则 rail 只有 sizeHint 高（≈192px），五个 44px 条目放不下会出
        # 滚动条/裁切（旧布局 rail 直挂 QHBoxLayout 自然占满整列）。
        sidebar_layout.addWidget(self._nav_list, 1)

        # 底部独立设置入口（与页面导航留白 + 分隔线区分；工具入口不参与
        # 页面选中图标逻辑）。
        divider = QFrame(sidebar)
        divider.setObjectName(NAV_DIVIDER_OBJECT_NAME)
        divider.setFrameShape(QFrame.Shape.HLine)
        sidebar_layout.addWidget(divider)
        self._settings_button = QToolButton(sidebar)
        self._settings_button.setObjectName(NAV_SETTINGS_BUTTON_OBJECT_NAME)
        self._settings_button.setDefaultAction(self._settings_action)
        self._settings_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon,
        )
        self._settings_button.setAccessibleName(ACTION_SETTINGS)
        sidebar_layout.addWidget(self._settings_button)

        self._pages = QStackedWidget(self)
        self._overview_page = OverviewPage(self)
        self._overview_page.primary_clicked.connect(self._on_overview_primary)
        self._pages.addWidget(self._overview_page)  # index 0: 概览
        self._pages.addWidget(self._build_photo_library_page())  # index 1: 照片库
        self._pages.addWidget(self._build_people_page())  # index 2: 人员与分组
        # 2.9.16（Owner 2026-11-03 裁决）：审核中心退役；Owner 2026-11-22
        # （聚类与终审迁移主线）：本页升级为聚类与终审工作台——人脸聚类卡
        # （特征数据+人员名单选择）+ 聚类结果两级浏览；簇导出并入数据工具。
        self._data_processing_page = DataProcessingPage(
            self._data_center_controller,
            self._photo_list_controller,
            delete_run_record=self._context.services.delete_run_record,
            parent=self,
        )
        self._data_processing_page.cluster_run_requested.connect(
            self._on_cluster_run_clicked,
        )
        self._data_processing_page.cluster_results_requested.connect(
            self._on_cluster_results_clicked,
        )
        self._data_processing_page.run_records_changed.connect(
            self._on_run_records_changed,
        )
        self._pages.addWidget(self._data_processing_page)  # index 3: 数据处理中心
        self._pages.addWidget(self._build_data_tools_page())  # index 4: 数据工具

        central = QWidget(self)
        layout = QHBoxLayout(central)
        layout.addWidget(sidebar)
        layout.addWidget(self._pages, 1)
        self.setCentralWidget(central)
        self._nav_list.setCurrentRow(0)
        # 参考图基线：首屏（工作台）即以品牌蓝图标配色高亮。
        self._apply_nav_icons(0)

    def _build_photo_library_page(self) -> QWidget:
        """Build the photo-library page (filter bar, photo wall, selection ops).

        The frequent primary flow stays reachable from the window toolbar;
        this page carries the library-specific surface: filter axis, the photo
        wall with its empty state, and the selection-scoped delete action
        (Batch 2 semantics preserved). 2.9.23：通用「下一步」引导撤除——
        全局唯一下一步入口在工作台。
        """
        page = QWidget(self)
        page_layout = QHBoxLayout(page)
        content = QWidget(page)
        layout = QVBoxLayout(content)

        # 参考图 M2：页头「照片库」标题＋全库统计副标题（统计数据经
        # _update_library_stats 回填；M3 全局搜索框＝图有码无的新增交互，
        # 未在 Owner 五项按图推翻清单内——保守值不实施）。
        # 2.9.23（Owner 任务书）：页头通用「下一步」按钮退役——全局唯一的
        # 下一步入口＝工作台 CTA（OverviewPresenter 驱动）；本页只保留照片
        # 库特有操作（空库扫描、筛选、批次、选区归档/删除）。
        header = QWidget(content)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(12)
        library_icon = QLabel(header)
        assign_label_icon(
            library_icon, "photo", token("pa-accent-fg"), 22,
        )
        title_block = QWidget(header)
        title_layout = QVBoxLayout(title_block)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(2)
        library_title = QLabel(LIBRARY_PAGE_TITLE, title_block)
        style_page_title(library_title)
        self._library_stats_label = QLabel("", title_block)
        style_page_subtitle(self._library_stats_label)
        title_layout.addWidget(library_title)
        title_layout.addWidget(self._library_stats_label)
        header_layout.addWidget(library_icon)
        header_layout.addWidget(title_block)
        header_layout.addStretch()
        layout.addWidget(header)

        # 追加轮 22（Owner：照片库批次轴）：按识别运行（特征批次）查看照片。
        # 2.9.28（Owner：批次入口与选区操作栏优化）：危险删除与筛选控件视觉
        # 分离——「删除该批次照片及识别记录……」收纳进次级「批次操作」菜单
        # （触发既有 _on_library_delete_run_clicked，不复制删除逻辑）；全部
        # 照片视图/忙碌时菜单项禁用（_render_batch_ops_state 统一驱动）。
        batch_row = QHBoxLayout()
        batch_label = QLabel(text.LIBRARY_RUN_FILTER_LABEL, content)
        self._library_run_combo = QComboBox(content)
        self._library_run_combo.setMinimumWidth(280)
        self._library_run_combo.addItem(text.LIBRARY_RUN_FILTER_ALL, None)
        self._library_run_combo.currentIndexChanged.connect(
            self._on_library_run_changed,
        )
        batch_row.addWidget(batch_label)
        batch_row.addWidget(self._library_run_combo)
        batch_row.addSpacing(16)
        self._batch_menu = QMenu(self)
        self._library_delete_run_action = self._batch_menu.addAction(
            text.LIBRARY_DELETE_RUN_MENU_ITEM,
        )
        self._library_delete_run_action.triggered.connect(
            self._on_library_delete_run_clicked,
        )
        self._batch_ops_button = QToolButton(content)
        self._batch_ops_button.setText(text.LIBRARY_BATCH_MENU)
        self._batch_ops_button.setToolTip(text.LIBRARY_BATCH_MENU_TOOLTIP)
        self._batch_ops_button.setMenu(self._batch_menu)
        self._batch_ops_button.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup,
        )
        self._batch_ops_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextOnly,
        )
        assign_role(self._batch_ops_button, ROLE_SECONDARY)
        self._batch_ops_button.setEnabled(False)
        batch_row.addWidget(self._batch_ops_button)
        batch_row.addStretch()
        layout.addLayout(batch_row)
        self._library_run_filter_id = None

        # B2 搜索/筛选：FilterBar（右侧面板形态），发 filter_changed（FilterState
        # 快照）→ 刷新列表；空态「清除筛选」在下方直连统一复位入口。
        self._filter_bar = FilterBar(self)
        self._filter_bar.filter_changed.connect(self._on_filter_changed)

        # 选择态操作栏（Batch 4 语义保持 + 2026-09-30 选中态优化；2.9.28 选
        # 区上下文集中）：左侧＝常驻「全选」＋已选择数量＋清除选择（0 选区
        # 时数量与清除隐藏）；右侧＝归档所选（primary）→ 指定人员归档
        # （success）→ 移除登记（danger），批量动作仅在选区非空时出现。
        # 「全选」只作用于当前墙面模型行（tooltip 明示作用范围）。
        selection_row = QHBoxLayout()
        self._select_all_button = QPushButton(self)
        self._select_all_button.setText(text.SELECT_ALL_PHOTOS)
        self._select_all_button.setToolTip(text.LIBRARY_SELECT_ALL_TOOLTIP)
        self._select_all_button.clicked.connect(self._on_select_all_clicked)
        # 参考图基线：非主操作用浅底描边的次级形态。
        assign_role(self._select_all_button, ROLE_SECONDARY)
        selection_row.addWidget(self._select_all_button)
        self._selection_count_label = QLabel("", self)
        self._selection_count_label.setVisible(False)
        selection_row.addWidget(self._selection_count_label)
        self._clear_selection_button = QPushButton(self)
        self._clear_selection_button.setText(text.CLEAR_SELECTION)
        self._clear_selection_button.clicked.connect(self._on_clear_selection_clicked)
        assign_role(self._clear_selection_button, ROLE_SECONDARY)
        self._clear_selection_button.setVisible(False)
        selection_row.addWidget(self._clear_selection_button)
        selection_row.addStretch()
        self._bulk_archive_button = QPushButton(self)
        self._bulk_archive_button.clicked.connect(self._on_archive_clicked)
        assign_role(self._bulk_archive_button, ROLE_PRIMARY)
        self._bulk_delete_button = QPushButton(self)
        self._bulk_delete_button.clicked.connect(self._on_delete_photos_clicked)
        assign_role(self._bulk_delete_button, ROLE_DANGER)
        # 追加轮 29（Owner）：指定人员归档——单脸未匹配照片批量归到指定人
        # 员名下（新建批次或并入已导入批次）。
        self._manual_attribution_button = QPushButton(self)
        self._manual_attribution_button.setText(text.MANUAL_ATTRIBUTION_EXECUTE_BUTTON)
        self._manual_attribution_button.setToolTip(
            text.MANUAL_ATTRIBUTION_WALL_TOOLTIP,
        )
        self._manual_attribution_button.clicked.connect(
            self._on_manual_attribution_clicked,
        )
        # 追加轮 32（Owner）：可用态＝绿色（success，与批量通过同语义色）；
        # 禁用态由 QSS :disabled 规则自动置灰（追加轮 31 的选区门控制）。
        assign_role(self._manual_attribution_button, ROLE_SUCCESS)
        for button in (
            self._bulk_archive_button, self._manual_attribution_button,
            self._bulk_delete_button,
        ):
            button.setVisible(False)
            selection_row.addWidget(button)
        layout.addLayout(selection_row)

        self._photo_list_model = PhotoListModel(parent=self)
        self._photo_list = QListView(self)
        # 参考图基线：照片墙墙面用窗口底色（QSS QListView#PhotoWall），
        # 每格卡片底用 Base——卡片语言需要两级表面色。
        self._photo_list.setObjectName("PhotoWall")
        self._photo_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._photo_list.setModel(self._photo_list_model)
        self._photo_list.selectionModel().selectionChanged.connect(self._render_workspace_actions)
        self._photo_list_model.modelReset.connect(self._render_workspace_actions)
        # 照片墙网格布局（2026-09-06 桌面感知抽查反馈）：换行流式多列排列，
        # 单元格与委托 sizeHint 匹配（160px 缩略框 + 文件名条）。
        self._photo_list.setViewMode(QListView.ViewMode.IconMode)
        self._photo_list.setFlow(QListView.Flow.LeftToRight)
        self._photo_list.setWrapping(True)
        self._photo_list.setResizeMode(QListView.ResizeMode.Adjust)
        self._photo_list.setUniformItemSizes(True)
        self._photo_list.setGridSize(QSize(184, 202))
        self._photo_list.setSpacing(8)
        # 2026-09-30 选中态优化：框选（橡皮筋）能力由 ExtendedSelection +
        # IconMode 原生提供，此开关只负责让拖拽框选矩形可见（运行时探针实证：
        # False 时选区照样发生，但拖拽期间没有任何视觉反馈）。
        self._photo_list.setSelectionRectVisible(True)
        # P0-2: install the thumbnail delegate — the THUMBNAIL_ROLE consumer.
        # Without it the default delegate renders filenames only, leaving the
        # entire thumbnail pipeline invisible to the user.
        self._photo_list.setItemDelegate(PhotoThumbnailDelegate(self._photo_list))
        # ADR-036 → Batch 4：空态三态——库中无照片（CTA 扫描）/ 筛选无结果
        # （CTA 清除筛选）/ 任务中（进度说明），绝不混淆两种"没有照片"。
        self._photo_list_stack = QStackedWidget(self)
        self._photo_list_stack.addWidget(self._photo_list)  # index 0: 照片墙
        empty_library = QWidget(self)
        style_empty_state_card(empty_library)
        empty_library_layout = QVBoxLayout(empty_library)
        library_title = QLabel(text.PHOTO_EMPTY_LIBRARY_TITLE, empty_library)
        library_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        library_title.setWordWrap(True)
        self._empty_scan_button = QPushButton(text.PHOTO_EMPTY_LIBRARY_ACTION, empty_library)
        assign_role(self._empty_scan_button, ROLE_PRIMARY)
        self._empty_scan_button.clicked.connect(self._on_scan_clicked)
        empty_library_layout.addStretch(1)
        empty_library_layout.addWidget(library_title)
        empty_library_layout.addWidget(
            self._empty_scan_button, 0, Qt.AlignmentFlag.AlignHCenter,
        )
        empty_library_layout.addStretch(1)
        self._photo_list_stack.addWidget(empty_library)  # index 1: 库中无照片
        empty_filtered = QWidget(self)
        style_empty_state_card(empty_filtered)
        empty_filtered_layout = QVBoxLayout(empty_filtered)
        filtered_title = QLabel(text.PHOTO_EMPTY_FILTERED_TITLE, empty_filtered)
        filtered_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        filtered_title.setWordWrap(True)
        self._empty_clear_button = QPushButton(text.PHOTO_EMPTY_FILTERED_ACTION, empty_filtered)
        # 空态清除直连统一处理路径（含名单/识别批次复位，单次刷新）。
        self._empty_clear_button.clicked.connect(self._clear_all_filters)
        empty_filtered_layout.addStretch(1)
        empty_filtered_layout.addWidget(filtered_title)
        empty_filtered_layout.addWidget(
            self._empty_clear_button, 0, Qt.AlignmentFlag.AlignHCenter,
        )
        empty_filtered_layout.addStretch(1)
        self._photo_list_stack.addWidget(empty_filtered)  # index 2: 筛选无结果
        busy_label = QLabel(text.PHOTO_EMPTY_BUSY, self)
        busy_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        busy_label.setWordWrap(True)
        self._photo_list_stack.addWidget(busy_label)  # index 3: 任务中
        # 2.9.24 第 4 空态：自选模式零勾选状态——说明原因并提供只切回
        # 「全部状态」的动作（保留人员/时间/批次条件，不同于"清除筛选"）。
        zero_status = QWidget(self)
        style_empty_state_card(zero_status)
        zero_status_layout = QVBoxLayout(zero_status)
        zero_title = QLabel(text.PHOTO_EMPTY_ZERO_STATUS_TITLE, zero_status)
        zero_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        zero_title.setWordWrap(True)
        self._empty_show_all_button = QPushButton(
            text.PHOTO_EMPTY_ZERO_STATUS_ACTION, zero_status,
        )
        self._empty_show_all_button.clicked.connect(
            self._on_show_all_statuses_clicked,
        )
        assign_role(self._empty_show_all_button, ROLE_SECONDARY)
        zero_status_layout.addStretch(1)
        zero_status_layout.addWidget(zero_title)
        zero_status_layout.addWidget(
            self._empty_show_all_button, 0, Qt.AlignmentFlag.AlignHCenter,
        )
        zero_status_layout.addStretch(1)
        self._photo_list_stack.addWidget(zero_status)  # index 4: 自选零状态
        layout.addWidget(self._photo_list_stack, 1)

        # activated unifies double-click and Enter without opening two dialogs.
        self._photo_list.activated.connect(self._on_photo_double_clicked)

        # Wire thumbnail loads → model now that _photo_list_model exists.
        self._photo_list_controller.thumbnail_loaded.connect(
            self._photo_list_model.set_thumbnail,
        )
        # 视口优先：模型重置/滚动/视口尺寸变化只调度可见区及上下半屏，
        # 不再对整批结果同步执行缓存路径与文件状态检查。短暂 coalesce 避免
        # 连续滚动事件反复做视觉矩形计算；后台生成仍由 controller 去重。
        self._thumbnail_dispatch_timer = QTimer(self)
        self._thumbnail_dispatch_timer.setSingleShot(True)
        self._thumbnail_dispatch_timer.setInterval(20)
        self._thumbnail_dispatch_timer.timeout.connect(
            self._load_visible_thumbnails,
        )
        self._photo_list_model.modelReset.connect(
            self._schedule_visible_thumbnails,
        )
        self._photo_list.verticalScrollBar().valueChanged.connect(
            self._schedule_visible_thumbnails,
        )
        self._photo_list.viewport().installEventFilter(self)
        # 空态随模型行数联动（load_photos 走 model reset，删除/导入走行增删）。
        for signal in (
            self._photo_list_model.modelReset,
            self._photo_list_model.rowsInserted,
            self._photo_list_model.rowsRemoved,
        ):
            signal.connect(self._update_photo_empty_state)
        self._update_photo_empty_state()
        # Phase 9 FEAT-P9-2: feed the person axis from the Application layer.
        # Deliberately last: set_persons re-emits criteria, and the photo-list
        # refresh it triggers requires _photo_list_model to exist. Re-populated
        # after each people import completes (see _on_completed).
        self._refresh_filter_persons()
        # 参考图 M4/M8：FilterBar 移位为右侧竖排筛选面板（Card 化容器），
        # 人员/状态（复选框多选＋计数）/时间三轴与重置语义保持。
        self._filter_bar.setMaximumWidth(260)
        panel_card = QFrame(page)
        style_card(panel_card)
        panel_layout = QVBoxLayout(panel_card)
        panel_layout.setContentsMargins(8, 8, 8, 8)
        panel_layout.addWidget(self._filter_bar, 1)
        page_layout.addWidget(content, 1)
        # 卡片与照片内容区共享页面上下边界；筛选条内部仅中间控件区滚动，
        # 标题、结果数和底部摘要始终固定可见。
        page_layout.addWidget(panel_card)
        return page

    def _build_people_page(self) -> QWidget:
        """Build the people-and-grouping page (stage B, D5).

        The roster page owns its edit surface (add/edit/delete via the existing
        danger-confirm dialog, drag reorder) and reports mutations through
        ``people_changed`` so the window refreshes the person filter axis and
        the readiness snapshot. The page only calls Application services
        (DEP-010); business rules stay in ``ManagePeopleService``.

        Owner 2026-11-22（聚类与终审迁移主线·阶段 2）：聚类卡迁往数据处理
        中心——本页回归纯名单管理，特征数据/聚类结果/记录清理三服务不再
        注入（聚类入口信号随迁）。
        """
        page = PeopleAdminPage(
            self._context.services.manage_people,
            self._context.services.list_persons,
            self._context.services.delete_person,
            self._context.services.roster_cluster_stats,
            parent=self,
        )
        page.people_changed.connect(self._on_people_changed)
        # Owner 2026-10-30：名单导入入口移入本页——请求经既有 _import_action
        # 触发（任务准入/忙碌置灰/文件选择链零变化）。
        page.import_requested.connect(self._import_action.trigger)
        self._people_admin_page = page
        return page

    def _on_people_changed(self, structure_changed: bool = True) -> None:
        """Reflect a roster mutation across the window (filter axis, overview).

        Tiered by change kind: a pure reorder touches neither the person
        catalog nor the readiness snapshot, and the page has already
        re-rendered itself before emitting — refreshing any of them again
        doubled every 上移/下移 click (probe ⑥).

        Owner 2026-11-23 交互审计修复：纯调序虽不改动人员目录，但**名单顺序
        即照片库人员筛选下拉的展示顺序**（ui_text 明示）——筛选轴必须随调序
        重填（refresh_page=False 为轻量路径：一次名单读取+下拉重填，不重建
        表格）；工作区快照（只读统计）仍跳过。
        """
        page = self._pages.widget(2)
        message = page.last_message() if isinstance(page, PeopleAdminPage) else ""
        if message:
            self._status_label.setText(message)
        if not structure_changed:
            self._refresh_filter_persons(refresh_page=False)
            return
        self._refresh_filter_persons(refresh_page=False)
        self._refresh_workspace_state()

    def _build_data_tools_page(self) -> QWidget:
        """Build the data-tools page (maintenance entries, Batch 3 IA).

        Decision 4 (owner 2026-09-18): export, duplicate detection and person
        deletion leave the primary toolbar and live here; each keeps its
        existing guarded handler and TaskCoordinator admission.

        阶段 2（§4-C 数据工具分组）：四个维护入口改为 ``QCommandLinkButton``
        卡（objectName 仍 ``ActionCard``）——卡面＝图标＋动作名＋可见两行
        描述，分两组：「导出与检查」（导出/重复检测）与「维护操作」（全库
        重分析/删除人员，组前 danger Banner 提示）。四个 QAction 实例与处理
        器零变化——卡片点击即 ``action.trigger()``；``action.changed`` 与构
        造期各同步一次卡片 enabled/tooltip，置灰/忙碌互斥语义原样生效。
        """
        page = QWidget(self)
        layout = QVBoxLayout(page)

        header = QWidget(page)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(12)
        page_icon = QLabel(header)
        assign_label_icon(page_icon, "data", token("pa-accent-fg"), 22)
        title_block = QWidget(header)
        title_layout = QVBoxLayout(title_block)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(2)
        title = QLabel(text.NAV_DATA_TOOLS_TITLE, title_block)
        style_page_title(title)
        subtitle = QLabel(text.NAV_DATA_TOOLS_HINT, title_block)
        style_page_subtitle(subtitle)
        subtitle.setWordWrap(True)
        title_layout.addWidget(title)
        title_layout.addWidget(subtitle)
        header_layout.addWidget(page_icon)
        header_layout.addWidget(title_block)
        header_layout.addStretch()
        layout.addWidget(header)

        groups: tuple[tuple[str, tuple[tuple[QAction, str, str], ...], str | None], ...] = (
            (
                text.DATA_TOOLS_GENERAL_GROUP,
                (
                    (self._export_action, "download", text.DATA_TOOLS_EXPORT_DESC),
                    (self._detect_duplicates_action, "view",
                     text.DATA_TOOLS_DUPLICATES_DESC),
                ),
                None,
            ),
            (
                text.DATA_TOOLS_MAINTENANCE_GROUP,
                (
                    (self._reanalyze_all_action, "sync",
                     text.DATA_TOOLS_REANALYZE_DESC),
                    (self._delete_person_action, "delete",
                     text.DATA_TOOLS_DELETE_PERSON_DESC),
                ),
                text.DATA_TOOLS_MAINTENANCE_WARNING,
            ),
        )
        for group_title, card_specs, warning in groups:
            if warning is not None:
                banner = QFrame(page)
                style_banner(banner, "danger")
                banner_layout = QVBoxLayout(banner)
                banner_layout.setContentsMargins(0, 0, 0, 0)
                warning_label = QLabel(warning, banner)
                warning_label.setWordWrap(True)
                banner_layout.addWidget(warning_label)
                layout.addWidget(banner)
            group_label = QLabel(group_title, page)
            bold = group_label.font()
            bold.setBold(True)
            group_label.setFont(bold)
            layout.addWidget(group_label)
            row = QHBoxLayout()
            row.setSpacing(12)
            for action, icon_name, description in card_specs:
                card = QCommandLinkButton(page)
                card.setObjectName(ACTION_CARD_OBJECT_NAME)
                card.setIcon(fluent_icon(icon_name, token("pa-accent-fg")))
                card.setText(action.text())
                card.setDescription(description)
                self._sync_action_card(card, action)
                action.changed.connect(
                    lambda card=card, action=action: self._sync_action_card(card, action),
                )
                card.clicked.connect(action.trigger)  # type: ignore[arg-type]
                card.setMinimumHeight(72)
                row.addWidget(card, 1)
            layout.addLayout(row)
        layout.addStretch()
        return page

    def _sync_action_card(self, card: QCommandLinkButton, action: QAction) -> None:
        """Mirror a maintenance QAction's enabled/tooltip onto its card.

        阶段 2 §4-C：忙碌置灰与就绪 tooltip 以 QAction 为单一来源——构造期
        与 ``action.changed`` 各同步一次（enabled → 卡片置灰，tooltip →
        描述＋原因）；动作名与描述仍留在卡面可见。
        """
        card.setEnabled(action.isEnabled())
        tooltip = action.toolTip()
        card.setToolTip(
            text.DATA_TOOLS_CARD_TOOLTIP.format(
                description=card.description(), tooltip=tooltip,
            )
            if tooltip else card.description(),
        )

    @Slot(int)
    def _on_nav_changed(self, row: int) -> None:
        """Switch pages for the five page navigation rows.

        五行均为页面行（2.9.22：设置已拆出导航，改为侧栏底部按钮）。识别
        与复核行（数据处理中心页，2.9.16 替代审核中心）进入即刷新簇树。
        **先切页后刷新**：页面刷新失败绝不阻断导航本身（2.9.16 实测教训
        ——标签格式化异常曾把用户拦在概览页，导航高亮与可见页面失配）。
        """
        page = _NAV_ROW_TO_PAGE.get(row)
        if page is not None:
            self._pages.setCurrentIndex(page)
        if row == _PAGE_RECOGNITION_REVIEW:
            try:
                self._data_processing_page.refresh()
            except Exception:  # noqa: BLE001 - 导航边界：刷新失败只报告不阻断
                logger.exception("Data processing page refresh failed")
                self._status_label.setText(
                    self._status_label.text() + " · " + STATUS_REFRESH_FAILED
                )
        self._apply_nav_icons(row)

    def _apply_nav_icons(self, active_row: int) -> None:
        """Swap each rail item's icon between the gray and accent variants.

        参考图基线：选中项＝品牌蓝图标、其余＝次要文本色；纯视觉，导航
        信号/映射零参与（currentRowChanged 槽尾部调用）。底部设置按钮属
        工具入口，不参与本选中逻辑。
        """
        icons = self._nav_icons_normal
        selected = self._nav_icons_selected
        for row in range(self._nav_list.count()):
            item = self._nav_list.item(row)
            if item is None:
                continue
            icon = selected[row] if row == active_row else icons[row]
            if icon is not None:
                item.setIcon(icon)  # type: ignore[arg-type]

    def _show_data_processing(self) -> None:
        """Navigate to the data-processing center（聚类与终审所在页）.

        Owner 2026-11-22（聚类与终审迁移主线·阶段 2）：终审动作自人员页
        迁往数据处理中心——概览/工作区「review」下一步改跳本页（导航行 3）。
        """
        self._nav_list.setCurrentRow(_PAGE_RECOGNITION_REVIEW)

    @Slot(str)
    def _on_overview_primary(self, action_id: str) -> None:
        """Dispatch the overview CTA through the ordinary guarded entries."""
        if self._task_coordinator.is_busy:
            return
        handlers = {
            "import": self._on_import_clicked, "scan": self._on_scan_clicked,
            "review": self._show_data_processing,
            "settings": self._on_settings_clicked,
            "model": self._on_model_help_clicked,
            "archive": self._on_archive_clicked,
        }
        handler = handlers.get(action_id)
        if handler is not None:
            handler()

    def _refresh_workspace_state(self) -> None:
        """Refresh one shared query snapshot after workspace mutations."""
        self._workspace_controller.refresh(self._effective_archive_root())
        self._render_workspace_actions()
        # Batch 4：has_photos 随快照变化时空态页必须跟着重评估（模型行数信号
        # 只反映照片墙，不反映就绪快照）——否则删光照片后仍停留在筛选空态。
        self._update_photo_empty_state()
        self._overview_page.render_model(self._overview_presenter.build())
        # 2.9.23：工作台 CTA 已可见——忙碌期间刷新不得复活按钮（任务互斥；
        # render_model 只按模型启用，忙态由这里重申）。
        self._overview_page.set_busy(
            self._task_coordinator.is_busy, self._task_coordinator.label,
        )

    def _render_workspace_actions(self) -> None:
        """Selection changes consume cached facts, never re-query the library."""
        controller = self._workspace_controller
        pairs = (
            (self._archive_action, controller.archive_guidance()),
            (self._delete_photos_action, ActionGuidance(
                bool(self._collect_selected_photo_ids()), text.DELETE_PHOTOS_NO_SELECTION,
            )),
        )
        busy = self._task_coordinator.is_busy
        # 构造期首次渲染时页面尚未创建（_build_central 之后才存在）。
        data_page = getattr(self, "_data_processing_page", None)
        if data_page is not None:
            data_page.set_busy(busy)
        for action, guidance in pairs:
            if busy:
                self._action_states[action] = (guidance.enabled, guidance.tooltip)
            else:
                action.setEnabled(guidance.enabled)
                action.setToolTip(guidance.tooltip)
        self._update_bulk_bar()
        # 2.9.23：照片库页通用「下一步」按钮退役——全局唯一下一步入口＝
        # 工作台 CTA（OverviewPresenter 驱动，_refresh_workspace_state 已随
        # 快照重渲染）；feature/archive guidance 仍服务归档动作与工作台。

    @_exclusive(text.WORKSPACE_MODEL_HELP_TITLE)
    def _on_model_help_clicked(self) -> None:
        QMessageBox.information(self, text.WORKSPACE_MODEL_HELP_TITLE, text.WORKSPACE_MODEL_HELP)

    def _update_photo_empty_state(self) -> None:
        """Pick the empty-state page — never confuse the kinds of "none".

        Rows present → the wall. Otherwise: a running task explains the wait,
        a photo-less library invites scanning, a self-selected zero-status
        filter explains itself (2.9.24：零选状态＝明确零结果，绝不隐式回退
        全库) with a mode-only escape, and a filtered empty result offers the
        one-click "clear filters" escape (Batch 4 decision).
        """
        if self._photo_list_model.rowCount() > 0:
            self._photo_list_stack.setCurrentIndex(0)
            return
        if self._task_coordinator.is_busy:
            self._photo_list_stack.setCurrentIndex(3)
            return
        status = self._workspace_controller.status
        if status is not None and not status.has_photos:
            self._photo_list_stack.setCurrentIndex(1)
            return
        state = self._filter_state
        if state is not None and state.zero_status:
            self._photo_list_stack.setCurrentIndex(4)  # 自选零状态
            return
        self._photo_list_stack.setCurrentIndex(2)

    def _update_bulk_bar(self) -> None:
        """Show the context bulk bar only for a non-empty selection.

        Buttons carry the exact selected count; with no selection the bar
        disappears entirely and during a busy task both dangerous actions
        stay disabled (Batch 1 admission + Batch 4 context rule).
        2026-09-30：「全选」常驻（仅 busy 置灰）；「清除选择」与批量动作
        一样仅在有选区时可见，busy 期间一并置灰。
        """
        count = len(self._collect_selected_photo_ids())
        busy = self._task_coordinator.is_busy
        self._select_all_button.setEnabled(not busy)
        # 2.9.28：选区数量文案——由实际选区结果驱动，随批量动作同现同隐。
        self._selection_count_label.setVisible(count > 0)
        if count:
            self._selection_count_label.setText(
                text.LIBRARY_SELECTION_COUNT.format(count=count),
            )
        self._clear_selection_button.setVisible(count > 0)
        self._clear_selection_button.setEnabled(count > 0 and not busy)
        for button, template in (
            (self._bulk_archive_button, text.BULK_ARCHIVE_BUTTON),
            (self._bulk_delete_button, text.BULK_DELETE_BUTTON),
        ):
            button.setVisible(count > 0)
            button.setEnabled(count > 0 and not busy)
            if count:
                # 数量仅在选区非空时改写（0 选区按钮在隐藏栏内，不出现"（0）"
                # 类无效文案——与人员页选区栏同一教训）。
                button.setText(template.format(count=count))
        # 追加轮 29：指定人员归档——选区非空即可见。追加轮 31（Owner：
        # 单脸硬前提前置）：**任一张选中照片不满足条件（多人脸/已归属/
        # 未聚类等）＝入口直接禁用**（tooltip 说明原因）；计数读口免反序列
        # 化，可挂在每次选区变化上。
        self._manual_attribution_button.setVisible(count > 0)
        attribution_ok = count > 0 and not busy
        if attribution_ok:
            try:
                preview = self._context.services.manual_attribution.preview(
                    tuple(self._collect_selected_photo_ids()),
                )
                reasons = [reason for reason in preview.values() if reason]
            except Exception:  # noqa: BLE001 - 校验失败不得弄断批量栏
                logger.exception("Manual attribution precheck failed")
                reasons = ["校验暂不可用"]
            if reasons:
                attribution_ok = False
                self._manual_attribution_button.setToolTip(
                    text.MANUAL_ATTRIBUTION_WALL_BLOCKED.format(
                        reason=reasons[0],
                    ),
                )
            else:
                self._manual_attribution_button.setToolTip(
                    text.MANUAL_ATTRIBUTION_WALL_TOOLTIP,
                )
        self._manual_attribution_button.setEnabled(attribution_ok)

    @Slot()
    def _on_select_all_clicked(self) -> None:
        """全选当前照片墙——selectAll 作用于模型行，即当前筛选结果。

        不得绕过 model/filter 直接选择数据库全部照片（筛选语义不变）。
        """
        self._photo_list.selectAll()

    @Slot()
    def _on_clear_selection_clicked(self) -> None:
        """清除照片墙选区；批量栏随 selectionChanged → _update_bulk_bar 隐藏。"""
        self._photo_list.clearSelection()

    @Slot(object)
    def _on_photo_double_clicked(self, index: object) -> None:
        """Open the read-only detail dialog for the double-clicked photo."""
        if not hasattr(index, "data"):
            return
        photo_id = index.data(PHOTO_ID_ROLE)
        photo = self._photos_by_id.get(photo_id) if isinstance(photo_id, UUID) else None
        if photo is None:
            return
        badge = index.data(STATUS_BADGE_ROLE)
        thumbnail = index.data(THUMBNAIL_ROLE)
        PhotoDetailDialog(
            photo,
            badge=str(badge) if badge else None,
            thumbnail_path=thumbnail if isinstance(thumbnail, Path) else None,
            parent=self,
        ).exec()

    def _on_filter_changed(self, state: object) -> None:
        """Apply the FilterBar's FilterState snapshot and refresh the wall.

        Synchronous on the UI thread: multi-state OR and run intersection are
        pushed into one SQLite query; representative-data timing determines
        whether a worker is warranted. ``state`` is typed ``object`` because
        Qt Signal carries it opaquely; the FilterBar emits a FilterState:

        1. **全部状态**：按人员/日期轴查询（无轴且无批次时 list_all）；
        2. **自选 1..N 状态**：单查询 OR，照片按 created_at/id 稳定排序；
        3. **自选零状态**：明确空集——绝不调用 ``list_photos()`` 等全库查询
           兜底（旧"全不选仍显示全部"的双义契约退役）。

        人员/日期/状态 AND；被选状态之间 OR；识别批次交集在
        ``_refresh_photo_list`` 叠加。单条镜像 ``_current_criteria`` 保留既有
        hold-point 语义（全部状态＝轴条件、单选状态＝该状态 criteria、多选/
        零选＝None——零选由 ``FilterState.zero_status`` 显式表达，下游不得
        当作未启用筛选）。筛选变化同时清空旧选区，避免残留选区作用于新结果。
        """
        if not isinstance(state, FilterState):
            logger.warning("Ignoring non-FilterState filter emission: {!r}", state)
            return
        self._filter_state = state
        if state.status_unrestricted:
            self._current_criteria = (
                state.axes if state.has_axis_constraints else None
            )
        elif (
            state.person_name is not None
            and set(state.selected_statuses) == {"pending", "approved"}
        ):
            # 锁定人员语境的两态全选（2.9.26：锁定轴仅展示待审核/已通过且
            # 恒全勾）＝该人员语境的不限制——镜像保留人员/日期轴，与人员
            # 筛选导出的 hold-point 契约一致；墙面查询仍走两态并集不变。
            self._current_criteria = (
                state.axes if state.has_axis_constraints else None
            )
        elif len(state.selected_statuses) == 1:
            self._current_criteria = state.status_criteria(state.selected_statuses[0])
        else:
            self._current_criteria = None
        # 旧结果集的选区不得残留并作用于新结果（切换模式/条件一律清空）。
        self._photo_list.clearSelection()
        self._refresh_photo_list(preserve_view_data=True)

    def _clear_all_filters(self) -> None:
        """统一清除入口：人员 + 状态（模式与勾选）+ 日期 + 识别批次。

        FilterBar.clear 复位面板三轴并单次发射；批次下拉经 blockSignals 复
        位、不再各自触发查询（避免重复刷新）；清除后显示完整照片库、摘要
        与结果总数随刷新回填、旧选区一并清空（_on_filter_changed 内统一
        clearSelection）。空结果页的「清除筛选」按钮走本入口。
        """
        combo = self._library_run_combo
        combo.blockSignals(True)
        try:
            combo.setCurrentIndex(0)
        finally:
            combo.blockSignals(False)
        self._library_run_filter_id = None
        self._render_batch_ops_state()
        self._filter_bar.clear()

    def _on_show_all_statuses_clicked(self) -> None:
        """空态「显示全部状态」：恢复全选（不限制状态），其余条件保留."""
        self._filter_bar.select_all_statuses()

    def _build_status(self) -> None:
        """Create the status bar with progress, label and the cancel button.

        The cancel entry lives in the permanent status-bar area so the task
        panel (progress, message, cancel) stays visible on every page.
        """
        self._status = QStatusBar(self)
        self.setStatusBar(self._status)
        self._progress = QProgressBar(self)
        self._progress.setRange(0, _PROGRESS_RESOLUTION)
        self._progress.setValue(0)
        self._progress.setVisible(False)
        self._status.addPermanentWidget(self._progress)
        self._status_label = QLabel(STATUS_READY, self)
        self._status.addWidget(self._status_label)
        self._cancel_button = QToolButton(self)
        self._cancel_button.setObjectName("CancelTask")
        self._cancel_button.setDefaultAction(self._cancel_action)
        self._cancel_button.setAccessibleName(ACTION_CANCEL_TASK)
        self._cancel_button.setVisible(False)
        self._status.addPermanentWidget(self._cancel_button)

    # ---- Worker task slots ----

    @property
    def _active_runnable(self) -> QtWorkerRunnable | None:
        """Read-only compatibility view of the coordinator's task handle."""
        return self._task_coordinator.active_runnable

    @Slot()
    def _on_task_state_changed(self) -> None:
        coordinator = self._task_coordinator
        self._progress.setVisible(coordinator.is_busy)
        self._cancel_button.setVisible(coordinator.is_busy)
        if coordinator.is_busy:
            reason = STATUS_TASK_BUSY.format(label=coordinator.label)
            for action in self._conflicting_actions:
                if action not in self._action_states:
                    self._action_states[action] = (action.isEnabled(), action.toolTip())
                action.setEnabled(False)
                action.setToolTip(reason)
        else:
            for action, (enabled, tooltip) in self._action_states.items():
                action.setEnabled(enabled)
                action.setToolTip(tooltip)
            self._action_states.clear()
            self._status.clearMessage()
        self._render_workspace_actions()
        self._overview_page.set_busy(coordinator.is_busy, coordinator.label)
        self._people_admin_page.set_busy(coordinator.is_busy)
        self._library_run_combo.setEnabled(not coordinator.is_busy)
        self._render_batch_ops_state()
        self._update_photo_empty_state()
        self._cancel_action.setEnabled(coordinator.can_cancel)
        self._cancel_action.setToolTip(
            STATUS_CANCELLING if coordinator.is_cancelling else
            text.WORKSPACE_CANCEL_READY if coordinator.can_cancel else text.WORKSPACE_CANCEL_IDLE
        )
        if coordinator.is_cancelling and STATUS_CANCELLING not in self._status_label.text():
            self._status_label.setText(STATUS_TASK_CANCEL_PROGRESS.format(
                status=self._status_label.text(), cancellation=STATUS_CANCELLING,
            ))

    def _connect_task_signals(
        self, runnable: QtWorkerRunnable, connect: Callable | None = None,
    ) -> None:
        """Initialize UI before any controller's synchronous terminal replay."""
        self._progress.setRange(0, 0)
        self._progress.setValue(0)
        self._status_label.setText(STATUS_TASK_PROGRESS.format(
            label=self._task_coordinator.label, progress=STATUS_PROGRESS_UNKNOWN,
            message=self._status_label.text(),
        ))
        self._task_coordinator.bind(runnable, connect or ImportPeopleController.connect_signals)

    @Slot(object)
    def _on_started(self, event: TaskStarted) -> None:
        """Reflect an identity-checked start without erasing cancellation."""
        self._render_task_progress(STATUS_TASK_STARTED.format(
            label=self._task_coordinator.label,
        ))

    def _render_task_progress(self, message: str) -> None:
        progress = (
            STATUS_PROGRESS_UNKNOWN if self._progress.maximum() == 0
            else f"{self._progress.value()}%"
        )
        text = STATUS_TASK_PROGRESS.format(
            label=self._task_coordinator.label, progress=progress, message=message,
        )
        if self._task_coordinator.is_cancelling:
            text = STATUS_TASK_CANCEL_PROGRESS.format(status=text, cancellation=STATUS_CANCELLING)
        self._status_label.setText(text)

    @Slot(object)
    def _on_progress(self, event: TaskProgress) -> None:
        """Show message and measured progress together; unknown totals stay busy."""
        if event.current is not None and event.total is not None and event.total > 0:
            self._progress.setRange(0, _PROGRESS_RESOLUTION)
            self._progress.setValue(max(0, min(
                _PROGRESS_RESOLUTION, int(event.current * _PROGRESS_RESOLUTION / event.total),
            )))
        else:
            self._progress.setRange(0, 0)
        self._render_task_progress(event.message)

    @Slot(object)
    def _on_terminal(self, event: TaskCompleted | TaskFailed | TaskCancelled) -> None:
        """One accepted terminal, one refresh, still reserved through modal feedback."""
        self._progress.setRange(0, _PROGRESS_RESOLUTION)
        if isinstance(event, TaskCompleted):
            self._on_completed(event)
        elif isinstance(event, TaskFailed):
            self._on_failed(event)
        else:
            self._on_task_cancelled(event)

    def _refresh_task_results(
        self, task_name: str, preferred_generation_id: UUID | None = None,
    ) -> None:
        # Failed/cancelled tasks may already have persisted a partial batch.
        try:
            if task_name in ("import_people", "import_confirm"):
                # Stage A: the large-roster confirm task reports as
                # ``import_confirm`` (D6) — both names must refill the catalog
                # without set_persons emitting transient criteria.
                with QSignalBlocker(self._filter_bar):
                    self._refresh_filter_persons()
            self._refresh_photo_list()
            if task_name in ("scan_photos", "run_recognition"):
                # 追加轮 25（Owner 实机：扫描完成后特征数据下拉仍空、聚类键
                # 灰）：扫描即识别（scan_photos）会创建识别运行——聚类卡的
                # 运行下拉与可用性必须随任务终态重读，否则停在构建期空态。
                # Owner 2026-11-22（迁移主线·阶段 2）：聚类卡在数据处理中心，
                # 特征数据下拉随迁；名单页标记/统计按全库最新代际重读。
                self._data_processing_page.refresh_clustering()
                self._people_admin_page.refresh_match_state()
            if task_name == "face_clustering":
                # 2.9.16：聚类终态改变簇集合——数据处理中心重读（含特征数据
                # 下拉与代际/簇，refresh 内已覆盖；与 98ddc46 同教训）。
                # 2.9.26：任务结果携带新代际 id 时优先选中（新代际即时成为
                # 浏览目标）；手动刷新/失败/取消路径不传＝保留当前选择。
                self._data_processing_page.refresh(
                    preferred_generation_id=preferred_generation_id,
                )
                self._people_admin_page.refresh_match_state()
            self._refresh_workspace_state()
        except Exception:  # noqa: BLE001 - terminal feedback must survive read failures
            logger.exception("Unable to refresh task results for {}", task_name)
            self._status_label.setText(
                self._status_label.text() + " · " + STATUS_REFRESH_FAILED
            )

    def _on_task_cancelled(self, event: TaskCancelled) -> None:
        self._progress.setValue(0)
        self._status_label.setText(STATUS_TASK_CANCELLED.format(label=task_label(event.task_name)))
        self._refresh_task_results(event.task_name)

    def _on_completed(self, event: TaskCompleted) -> None:
        """Reflect completion and refresh persisted results under current criteria."""
        self._progress.setValue(_PROGRESS_RESOLUTION)
        self._status_label.setText(STATUS_TASK_COMPLETED.format(label=task_label(event.task_name)))
        self._append_match_summary(event)
        preferred_generation_id: UUID | None = None
        if event.task_name == "face_clustering" and isinstance(event.result, FaceClusterRun):
            # 任务书阶段 B（D3=A3）：建议生成在页面刷新前完成——刷新即含建议。
            self._auto_suggest_after_clustering(event.result)
            # 2.9.26：任务结果可取得新代际 id——刷新后优先选中新创建的代际。
            preferred_generation_id = event.result.id
        if event.task_name == "export_clusters" and isinstance(
            event.result, FolderExportResult,
        ):
            # 簇导出终态——窗口弹摘要（Owner 2026-11-22：导出职责并入数据
            # 工具，摘要呈现随迁至窗口层）。
            self._show_export_summary(event.result)
        self._refresh_task_results(event.task_name, preferred_generation_id)

    def _show_export_summary(self, result: FolderExportResult) -> None:
        """Report one finished cluster export with an honest result severity."""
        message = text.DATA_CENTER_EXPORT_SUMMARY.format(
            exported=result.exported,
            skipped=result.skipped,
            failed=result.failed,
        ) + "".join(f"\n· {error}" for error in result.errors[:5]) + (
            "…" if len(result.errors) > 5 else ""
        )
        report = QMessageBox.warning if result.failed or result.errors else QMessageBox.information
        report(self, text.DATA_CENTER_EXPORT_SUMMARY_TITLE, message)

    def _auto_suggest_after_clustering(self, cluster_run: FaceClusterRun) -> None:
        """聚类完成后按名单顺序自动生成建议（D3=A3）。

        与「生成建议」按钮同一服务、同一规则（样本匹配 → 位置配对 → C-2
        准入）；空代际/空名单跳过并明示；失败不吞（日志 + 状态栏），不影响
        聚类完成状态。

        Owner 2026-11-22（名单口径进聚类链）：名单范围取**聚类命令的参数
        快照**（``roster_batch_id``——点击「运行人脸聚类」时刻聚类界面所选
        人员名单），而非完成时刻的界面状态，保证"点击时刻的选择"与"完成后
        的匹配"一致；旧代际/未传名单＝``None``＝全库名单（历史行为）。
        """
        if cluster_run.cluster_count == 0:
            return
        roster_batch_id = self._roster_batch_from_parameters(cluster_run)
        persons = self._context.services.list_persons.execute()
        if roster_batch_id is not None:
            persons = [
                person for person in persons
                if person.source_batch_id == roster_batch_id
            ]
        if not persons:
            skipped = (
                text.CLUSTER_AUTO_SUGGEST_SKIPPED_BATCH_ROSTER
                if roster_batch_id is not None
                else text.CLUSTER_AUTO_SUGGEST_SKIPPED_ROSTER
            )
            self._status_label.setText(self._status_label.text() + " · " + skipped)
            return
        if cluster_run.id is None:  # pragma: no cover - 实体恒生成 id
            return
        try:
            summary = self._context.services.suggest_pairings.execute(
                StartSuggestPairingsCommand(
                    cluster_run.id, source_batch_id=roster_batch_id,
                ),
            )
        except Exception as exc:  # noqa: BLE001 - GUI boundary（不吞、不改聚类终态）
            logger.exception("Auto-suggest after clustering failed")
            self._status_label.setText(
                self._status_label.text()
                + " · "
                + text.CLUSTER_AUTO_SUGGEST_FAILED.format(detail=exc),
            )
            return
        feedback = (
            text.CLUSTER_AUTO_SUGGEST_DONE
            + "——"
            + text.PAIRING_WORKBENCH_SUGGESTED_DONE.format(
                suggestions=summary.suggestions,
                sample_matched=summary.sample_matched,
                ordered=summary.ordered,
            )
        )
        if summary.auto_confirmed:
            feedback += "；" + text.PAIRING_WORKBENCH_AUTO_CONFIRM_DONE.format(
                auto_confirmed=summary.auto_confirmed,
            )
        elif summary.auto_confirm_blocked_reason:
            reason = text.PAIRING_WORKBENCH_AUTO_CONFIRM_BLOCKED_REASONS.get(
                summary.auto_confirm_blocked_reason,
                summary.auto_confirm_blocked_reason,
            )
            feedback += "；" + text.PAIRING_WORKBENCH_AUTO_CONFIRM_BLOCKED.format(reason=reason)
        self._status_label.setText(self._status_label.text() + " · " + feedback)

    @staticmethod
    def _roster_batch_from_parameters(cluster_run: FaceClusterRun) -> UUID | None:
        """回读聚类命令快照里的名单口径（``roster_batch_id``）。

        快照经 JSON 落库，UUID 以字符串形态存取；缺键/格式异常（历史代际
        或手改数据）一律回落 ``None``＝全库名单，绝不让审计字段阻断匹配。
        """
        raw = cluster_run.parameters.get("roster_batch_id")
        if raw is None:
            return None
        try:
            return UUID(str(raw))
        except (ValueError, TypeError, AttributeError):
            logger.warning(
                "Ignoring malformed roster_batch_id in cluster run parameters: {!r}",
                raw,
            )
            return None

    def _append_match_summary(self, event: TaskCompleted) -> None:
        """Append run statistics after a recognition task finishes.

        AUDIT 2026-09-20: 473/473 unreadable photos used to look identical to
        a clean empty run ("识别完成 · 0 条待审核"); the completion status must
        carry the counts so read failures can never hide again. The traceable
        run flow (阶段 C) reports a ``RecognitionRun`` whose stats carry the
        five counters + scope split; the legacy match-persons branch stays for
        compatibility with the retired task shape.
        """
        results = event.result
        if event.task_name == "scan_photos":
            if isinstance(results, ScanRegisterAnalyzeResult):
                self._append_scan_analyze_summary(results)
            return
        if event.task_name == "run_recognition":
            if isinstance(results, RecognitionRun):
                self._append_run_summary(results)
            return
        if event.task_name == "face_clustering":
            if isinstance(results, FaceClusterRun):
                self._status_label.setText(self._status_label.text() + " · " + (
                    STATUS_CLUSTER_SUMMARY.format(
                        clusters=results.cluster_count,
                        members=results.member_count,
                        excluded=results.excluded_count,
                    )
                ))
            return
        if event.task_name != "match_persons" or not isinstance(results, tuple):
            return
        processed = len(results)
        faces = sum(1 for result in results if getattr(result, "box", None) is not None)
        unreadable = sum(1 for result in results if getattr(result, "read_failed", False))
        summary = STATUS_MATCH_SUMMARY.format(processed=processed, faces=faces)
        if unreadable:
            summary += " · " + STATUS_MATCH_UNREADABLE.format(unreadable=unreadable)
        self._status_label.setText(self._status_label.text() + " · " + summary)

    def _append_scan_analyze_summary(self, result: ScanRegisterAnalyzeResult) -> None:
        """扫描即识别完成摘要（任务书 §3 A1）：登记/更新/跳过/特征计数。

        降级与跳过原因如实上屏：模型缺失 ≠ 失败（下次扫描自动补齐）；
        取消请求后跳过分析同理。
        """
        scan = result.scan
        summary = text.SCAN_ANALYZE_SUMMARY.format(
            registered=scan.registered_count,
            updated=scan.updated_count,
            skipped=scan.skipped_count,
            analyzed=result.analyzed_photo_count,
        )
        if result.analysis_skipped_reason == "model_unavailable":
            summary += " · " + text.SCAN_ANALYZE_MODEL_SKIPPED
        elif result.analysis_skipped_reason == "no_pending_photos":
            summary += " · " + text.SCAN_ANALYZE_NOTHING_PENDING
        elif result.analysis_skipped_reason == "cancelled":
            summary += " · " + text.SCAN_ANALYZE_CANCELLED_NOTE
        if scan.errors:
            summary += " · " + STATUS_IMPORT_CONFIRM_ERRORS.format(count=len(scan.errors))
        self._status_label.setText(self._status_label.text() + " · " + summary)

    def _append_run_summary(self, run: RecognitionRun) -> None:
        """Append the recognition-run counters (same taxonomy as the run row)."""
        summary = STATUS_RUN_SUMMARY.format(
            faces=run.face_count,
            unreadable=run.unreadable_count,
            no_face=run.no_face_count,
            errors=run.error_count,
        )
        if run.in_scope_photo_count or run.out_of_scope_photo_count:
            summary += " · " + STATUS_RUN_SCOPE_SUMMARY.format(
                in_scope=run.in_scope_photo_count,
                out_of_scope=run.out_of_scope_photo_count,
            )
        self._status_label.setText(self._status_label.text() + " · " + summary)

    def _refresh_filter_persons(self, *, refresh_page: bool = True) -> None:
        """Load the FilterBar person axis through the Application layer.

        Thin read-only use case (``ListPersonsService`` over
        ``PersonRepository.list_all``) — Presentation never touches the
        repository directly (DEP-003/DEP-004).

        Stage B: the people page shares the same registry, so every refresh of
        the person axis (import confirm, deletion, plugin import, …) reloads
        the roster table too — otherwise the page went stale until restart.

        ``refresh_page=False`` is for the page's own ``people_changed`` path,
        where the page reloaded itself before emitting; refreshing it again
        would rebuild the whole table a second time per click.
        """
        roster = self._context.services.manage_people.roster()
        self._filter_bar.set_roster(roster.people, roster.batches)
        if refresh_page and getattr(self, "_people_admin_page", None) is not None:
            self._people_admin_page.refresh()

    def _on_failed(self, event: TaskFailed) -> None:
        """Refresh partial results before showing the concrete worker failure."""
        self._progress.setValue(0)
        self._status_label.setText(STATUS_TASK_FAILED.format(label=task_label(event.task_name)))
        self._refresh_task_results(event.task_name)
        QMessageBox.warning(
            self, STATUS_TASK_FAILED.format(label=task_label(event.task_name)), event.message,
        )

    def _on_cancel_clicked(self) -> None:
        """Request cooperative cancellation only for the coordinator's task."""
        coordinator = self._task_coordinator
        if coordinator.can_cancel and not coordinator.cancel() and coordinator.can_cancel:
            self._render_task_progress(STATUS_CANCEL_FAILED)

    # ---- Toolbar actions ----

    @_exclusive(task_label("scan_photos"))
    def _on_scan_clicked(self) -> None:
        """Open a folder picker and start the scan-and-analyze workflow.

        任务书 §3 A1：扫描 = 登记 + 增量特征提取（一个组合任务，两段进度）。
        单飞：控制器拒绝第二次提交（``runnable is None``）——拒因上状态栏，
        在飞任务不受影响。
        """
        import_root = self._settings_controller.load().default_import_path
        folder = QFileDialog.getExistingDirectory(
            self,
            DIALOG_SELECT_PHOTO_FOLDER,
            str(import_root) if import_root is not None else "",
        )
        if not folder:
            return
        runnable = self._scan_controller.scan_folder(Path(folder))
        if runnable is None:
            reason = self._scan_controller.last_refusal_reason
            self._status_label.setText(reason or STATUS_SCAN_UNAVAILABLE)
            return
        self._progress.setValue(0)
        self._status_label.setText(STATUS_SCANNING_FOLDER.format(folder=folder))
        self._connect_scan_signals(runnable)

    def _connect_scan_signals(self, runnable: QtWorkerRunnable) -> None:
        """Attach a scan while retaining its controller-local single-flight guard."""
        if not self._task_coordinator.is_busy:
            self._task_coordinator.reserve(task_label("scan_photos"))
        self._connect_task_signals(runnable, self._scan_controller.connect_signals)

    @_exclusive(task_label("import_people"))
    def _on_import_clicked(self) -> None:
        """Open a file picker, parse a draft, preview, then confirm (stage A).

        两段式：解析为草稿（同步，名单文件小且快）→ 预览对话框编辑/拆分/跳过
        → 确认。确认 ≤500 行同步执行；>500 行提交 ConfirmImportTask 走 Worker
        （D6）。取消（reject）不写正式人员，且不提供草稿回看入口（P10/D6-A）。
        """
        import_root = self._settings_controller.load().default_import_path
        path, _ = QFileDialog.getOpenFileName(
            self,
            DIALOG_SELECT_PEOPLE_FILE,
            str(import_root) if import_root is not None else "",
            PEOPLE_FILE_FILTER,
        )
        if not path:
            return
        draft = self._context.services.parse_import_draft.execute(
            ParseImportDraftCommand(Path(path)),
        )
        if not draft.rows:
            QMessageBox.information(
                self, IMPORT_PREVIEW_TITLE, IMPORT_PREVIEW_EMPTY_FILE,
            )
            return
        dialog = ImportPreviewDialog(draft, self._context.services, Path(path), self)
        if not dialog.exec():
            # P10/D6-A：取消后不提供草稿回看入口——文案明确「取消将丢弃本次
            # 草稿；如需导入请重新选择文件」，正式人员名单不变。
            self._status_label.setText(STATUS_IMPORT_DRAFT_PARSED)
            return
        self._confirm_import(dialog.batch_id, dialog.row_count)

    def _confirm_import(self, batch_id: UUID, row_count: int) -> None:
        """Confirm a draft batch synchronously or via worker (D6 threshold)."""
        if row_count > CONFIRM_SYNC_LIMIT:
            runnable = self._context.worker_executor.submit(ConfirmImportTask(
                self._context.services.confirm_import,
                ConfirmImportCommand(batch_id),
            ))  # type: ignore[arg-type]  # WorkerTask generics variance
            self._progress.setRange(0, 0)
            self._status_label.setText(STATUS_IMPORT_CONFIRM_WORKER)
            self._connect_task_signals(runnable)
            return
        result = self._context.services.confirm_import.execute(ConfirmImportCommand(batch_id))
        self._status_label.setText(STATUS_IMPORT_CONFIRMED.format(
            imported=result.imported_count,
            merged=result.merged_count,
            skipped=result.skipped_count,
        ) + (
            STATUS_IMPORT_CONFIRM_ERRORS.format(count=len(result.errors))
            if result.errors else ""
        ))
        self._refresh_filter_persons()
        self._refresh_workspace_state()

    @_exclusive(task_label("archive_photos"))
    def _on_archive_clicked(self) -> None:
        """Open the archive preview dialog; on accept, start the archive task.

        B3 批量归档：读 QListView 选中项的 photo_id 透传 preview/execute——
        用户多选的 photos 直下推 plan 过滤。无选中时 photo_ids=() 走原路径
        （全部 APPROVED 照片），向后兼容。Batch 6：缺根目录不再只是报错——
        询问后可直达「设置」；预览对话框携带范围说明（选中数）。
        """
        archive_root = self._effective_archive_root()
        if archive_root is None:
            box = QMessageBox(
                QMessageBox.Icon.Question,
                ARCHIVE_DIALOG_TITLE,
                ARCHIVE_ROOT_SETUP_PROMPT,
                QMessageBox.StandardButton.NoButton,
                self,
            )
            setup = box.addButton(
                ARCHIVE_ROOT_SETUP_BUTTON, QMessageBox.ButtonRole.YesRole,
            )
            dismiss = box.addButton(
                ARCHIVE_ROOT_SETUP_CANCEL, QMessageBox.ButtonRole.NoRole,
            )
            box.setDefaultButton(dismiss)
            box.exec()
            if box.clickedButton() is setup:
                # 本预约内联打开设置（不再走 @_exclusive 重入），返回后
                # 立即以最新快照恢复各动作可用性。
                self._open_settings_dialog()
            return
        photo_ids = self._collect_selected_photo_ids()
        plan = self._archive_controller.preview(archive_root, (), photo_ids=photo_ids)
        if plan.planned_count == 0:
            QMessageBox.information(
                self,
                ARCHIVE_DIALOG_TITLE,
                ARCHIVE_NOTHING_TO_ARCHIVE.format(skipped=plan.skipped_count),
            )
            return
        dialog = ArchivePreviewDialog(
            plan, archive_root, self, selected_count=len(photo_ids),
        )
        if not dialog.exec():
            return
        self._progress.setValue(0)
        self._status_label.setText(STATUS_ARCHIVING)
        runnable = self._archive_controller.execute(
            archive_root,
            person_ids=(),  # review M-5 fix: symmetric with preview(()) — "all persons with approvals"
            photo_ids=photo_ids,  # B3 批量归档：用户多选透传
            conflict_strategy=dialog.conflict_strategy,
            dry_run=dialog.dry_run,
        )
        self._connect_task_signals(runnable)

    def _effective_archive_root(self) -> Path | None:
        """Resolve the archive root: user preference (设置 UI) overrides .env.

        G-2（FEAT-14 收尾）: the settings dialog can persist an archive root
        via UserPreferences; when unset, AppSettings.ARCHIVE_ROOT (env /
        anchored default) applies — the pre-existing contract. A preference
        set to a path always wins, matching the import/export path fields'
        semantics.
        """
        preferences = self._settings_controller.load()
        if preferences.archive_root is not None:
            return preferences.archive_root
        return self._context.settings.archive_root

    def _collect_selected_photo_ids(self) -> tuple[UUID, ...]:
        """Read the QListView current selection and return their photo ids.

        B3 批量归档辅助：映射每 selectedIndex 的 PHOTO_ID_ROLE → UUID tuple。
        ExtendedSelection 下空选区返回 () 走原"全部 APPROVED"路径，向后兼容。
        """
        ids: list[UUID] = []
        for index in self._photo_list.selectedIndexes():
            pid = self._photo_list_model.data(index, PHOTO_ID_ROLE)
            if isinstance(pid, UUID):
                ids.append(pid)
        return tuple(ids)

    def _criteria_list_from_state(
        self, state: FilterState | None,
    ) -> tuple[PhotoSearchCriteria, ...]:
        """Translate a FilterState into the criteria tuple for the ALL branch.

        全部状态模式：有轴约束 → 单条轴条件 criteria；无约束 → 空元组（走
        list_all）。``None``（构造期占位，从未收到发射）→ 空元组。
        """
        if state is None:
            return ()
        if state.status_unrestricted:
            return (state.axes,) if state.has_axis_constraints else ()
        return tuple(state.status_criteria(key) for key in state.selected_statuses)

    def _refresh_photo_list(self, *, preserve_view_data: bool = False) -> None:
        """Reload photos and preserve reusable view data on filter-only changes.

        Data-mutation refreshes use the default full badge/thumbnail
        invalidation. Status/person/date/run filtering passes ``True``: the
        underlying recognition/image data did not change, so retained photos
        need neither badge queries nor repeated cache-file probes.
        """
        # 追加轮 22：批次轴下拉随刷新重填（新扫描产生新运行；值扫描保持选择）。
        self._refresh_library_runs()
        # 零选＝明确空集；部分勾选＝单次 SQL OR；全选＝不限制状态。识别
        # 批次以相关 EXISTS 与其他轴取交集，避免为先求交集加载整批实体。
        state = self._filter_state
        run_filter = getattr(self, "_library_run_filter_id", None)
        if state is not None and state.zero_status:
            photos: list[Photo] = []  # 自选零状态：绝不回退全库查询
        elif state is not None and not state.status_unrestricted:
            statuses = tuple(
                UNMATCHED if key == "unmatched" else MatchStatus(key)
                for key in state.selected_statuses
            )
            photos = self._photo_list_controller.search_photos(
                state.axes,
                statuses=statuses,
                recognition_run_id=run_filter,
            )
        else:
            criteria_list = self._criteria_list_from_state(state)
            if criteria_list:
                photos = (
                    self._photo_list_controller.search_photos(criteria_list[0])
                    if run_filter is None
                    else self._photo_list_controller.search_photos(
                        criteria_list[0],
                        recognition_run_id=run_filter,
                    )
                )
            elif run_filter is not None:
                photos = self._photo_list_controller.search_photos(
                    PhotoSearchCriteria(),
                    recognition_run_id=run_filter,
                )
            else:
                photos = self._photo_list_controller.list_photos()
        # 2.9.24：批次已显示在工具栏下拉；摘要展示整体条件时由面板统一呈现
        # 批次段（回填非筛选变化，不触发查询）。
        self._filter_bar.set_run_filter_part(
            text.FILTER_SUMMARY_RUN.format(
                name=self._library_run_combo.currentText(),
            )
            if run_filter is not None
            else None,
        )
        # Batch 4: identity map for the detail dialog + live result count.
        self._photos_by_id = {
            photo.id: photo for photo in photos if photo.id is not None
        }
        photo_ids = list(self._photos_by_id)
        cached_badges = (
            self._photo_list_model.badges_for(photo_ids)
            if preserve_view_data
            else {}
        )
        uncached_photo_ids = [
            photo_id for photo_id in photo_ids if photo_id not in cached_badges
        ]
        fresh_badges = self._photo_list_controller.status_badges(uncached_photo_ids)
        self._photo_list_model.load_photos(
            photos,
            preserve_view_data=preserve_view_data,
        )
        self._photo_list_model.set_status_badges(
            fresh_badges,
            merge=preserve_view_data,
        )
        self._filter_bar.set_result_count(len(photos))
        self._update_status_counts()
        self._update_library_stats()
        # modelReset 已登记可见区调度；此处不遍历整批结果访问文件系统。

    @Slot()
    def _schedule_visible_thumbnails(self, _change: object = None) -> None:
        """Coalesce model/scroll/resize triggers without starving scrolling."""
        timer = getattr(self, "_thumbnail_dispatch_timer", None)
        if timer is not None and not timer.isActive():
            timer.start()

    @Slot()
    def _load_visible_thumbnails(self) -> None:
        """Resolve thumbnails only for the viewport and half a screen around it."""
        view = self._photo_list
        if not view.isVisible():
            return
        viewport_rect = view.viewport().rect()
        prefetch_rect = viewport_rect.adjusted(
            0,
            -(viewport_rect.height() // 2),
            0,
            viewport_rect.height() // 2,
        )
        for row, photo in enumerate(self._photos_by_id.values()):
            if photo.id is None or self._photo_list_model.has_thumbnail_result(photo.id):
                continue
            index = self._photo_list_model.index(row, 0)
            if not view.visualRect(index).intersects(prefetch_rect):
                continue
            self._photo_list_controller.load_thumbnail(photo.id, photo.path.raw_path)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Schedule newly exposed thumbnails after viewport show/resize."""
        view = getattr(self, "_photo_list", None)
        if (
            view is not None
            and watched is view.viewport()
            and event.type() in (QEvent.Type.Show, QEvent.Type.Resize)
        ):
            self._schedule_visible_thumbnails()
        return super().eventFilter(watched, event)

    def _refresh_library_runs(self) -> None:
        """追加轮 22：照片库批次轴下拉重填（值扫描保持当前选择）。"""
        combo = getattr(self, "_library_run_combo", None)
        if combo is None:
            return
        runs = self._context.services.list_recognition_runs.execute()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(text.LIBRARY_RUN_FILTER_ALL, None)
        for run in runs:
            combo.addItem(
                text.CLUSTER_PAGE_RUN_ENTRY.format(
                    created_at=run.created_at.strftime("%Y-%m-%d %H:%M")
                    if run.created_at is not None else "—",
                    status=text.cluster_run_status_label(run.status),
                    faces=run.face_count,
                ),
                run.id,
            )
        selected = getattr(self, "_library_run_filter_id", None)
        selection_found = False
        if selected is not None:
            for index in range(combo.count()):
                if combo.itemData(index) == selected:
                    combo.setCurrentIndex(index)
                    selection_found = True
                    break
            if not selection_found:
                # The selected run was deleted: never leave an invisible stale
                # filter behind the "全部照片" label.
                self._library_run_filter_id = None
                combo.setCurrentIndex(0)
        self._render_batch_ops_state()
        combo.blockSignals(False)

    def _on_library_run_changed(self, index: int) -> None:
        """批次轴切换：重设运行过滤并刷新照片墙（全部照片＝不过滤）。

        2.9.24：批次属筛选条件——切换一并清空旧选区（不得残留作用于新结果）。
        """
        if self._task_coordinator.is_busy:
            return
        combo = self._library_run_combo
        self._library_run_filter_id = combo.itemData(index)
        self._render_batch_ops_state()
        self._photo_list.clearSelection()
        self._refresh_photo_list(preserve_view_data=True)

    def _render_batch_ops_state(self) -> None:
        """批次操作菜单可用性（2.9.28 统一驱动）.

        「全部照片」视图（无选中批次）＝入口与删除菜单项禁用；选中具体批次
        ＝可用；忙碌＝整体禁用（禁用控件不能触发操作）。三个刷新点（下拉
        重填/批次切换/任务忙碌翻转）与统一清除路径都收敛到本方法。
        """
        has_batch = self._library_run_filter_id is not None
        self._batch_ops_button.setEnabled(
            not self._task_coordinator.is_busy and has_batch,
        )
        self._library_delete_run_action.setEnabled(
            not self._task_coordinator.is_busy and has_batch,
        )

    def _on_library_delete_run_clicked(self) -> None:
        """删除该批次照片及记录（B+C 合并入口；与人员批次删除同构）。"""
        if self._task_coordinator.is_busy:
            return
        run_id = self._library_run_combo.currentData()
        if run_id is None:
            return
        dialog = RunPhotosDeletionDialog(
            self._context.services.delete_run_photos,
            run_id,
            self._library_run_combo.currentText(),
            parent=self,
            delete_run_record=True,
        )
        if not dialog.exec():
            return
        logger.info("Photo library deleted one run batch (photos + record)")
        self._refresh_photo_list()
        # Owner 2026-11-22（迁移主线·阶段 2）：运行记录变化 → 特征数据下拉
        # （数据中心）与匹配标记（人员页）联动重读。
        self._data_processing_page.refresh_clustering()
        self._people_admin_page.refresh_match_state()
        self._refresh_workspace_state()

    def _on_run_records_changed(self) -> None:
        """数据处理中心删除运行记录终态——联动其余页面重读。

        记录删除改变特征数据集合与匹配标记锚点：照片库批次轴下拉、人员页
        标记/统计须重读（与照片库批次删除同一联动语义）；状态栏呈现页面
        回传的删除摘要。
        """
        message = self._data_processing_page.last_deletion_message()
        if message:
            self._status_label.setText(message)
        self._refresh_library_runs()
        self._people_admin_page.refresh_match_state()
        self._refresh_workspace_state()

    def _update_status_counts(self) -> None:
        """回填共享人员/日期/批次轴下四种状态的数据库聚合计数。

        计数不读取当前勾选集：即使部分勾选或零勾选，仍分别显示四种状态在
        其余轴下的命中量。查询失败仅撤下数字，不影响已加载的照片墙。
        """
        try:
            # ``None``（从未发射）＝无轴约束的全量口径（与旧行为一致）。
            state = self._filter_state or FilterState(None, None, None, ())
            counts = self._photo_list_controller.status_counts(
                state.axes,
                recognition_run_id=getattr(self, "_library_run_filter_id", None),
            )
        except Exception:  # noqa: BLE001 - UI boundary: counts degrade, never block
            counts = {}
        self._filter_bar.set_status_counts(counts or None)

    def _update_library_stats(self) -> None:
        """用轻量 COUNT 回填全库统计；筛选结果数由模型列表独立提供."""
        try:
            total_photos = self._photo_list_controller.count_photos()
            total_persons = self._context.services.list_persons.count_all()
        except Exception:  # noqa: BLE001 - UI boundary: stats degrade, never block
            return
        self._library_stats_label.setText(
            LIBRARY_PAGE_STATS.format(photos=total_photos, persons=total_persons),
        )

    @_exclusive(ACTION_SETTINGS)
    def _on_settings_clicked(self) -> None:
        """Open the modal SettingsDialog; the dialog owns its own save/cancel flow.

        Step 13: settings are persisted synchronously through QSettings (sub-ms),
        so no worker is needed here. The dialog rejects on cancel or validation
        failure that the user chose to abandon; accept only happens after a
        successful save. Restart prompts for theme / language changes are
        documented in docs/development/configuration.md §3 (this round ships
        the persistence; hot-reload of theme is a follow-up).
        """
        self._open_settings_dialog()

    def _open_settings_dialog(self) -> None:
        """Open settings and refresh afterwards, without fresh task admission.

        Batch 6: the archive root-missing prompt opens this directly inside
        its own reservation (a nested @_exclusive call would deadlock on the
        coordinator); the refresh on return picks up the new archive root.
        """
        dialog = SettingsDialog(self._settings_controller, self)
        dialog.exec()
        # Archive root preference may have changed — reprobe and re-render.
        self._refresh_workspace_state()

    @_exclusive(ACTION_DETECT_DUPLICATES)
    def _on_detect_duplicates_clicked(self) -> None:
        """Run duplicate detection and pop up the read-only report dialog.

        B1 首版只读：detect_duplicates_controller.detect_and_show() 内已编排
        同步查询 + DuplicateReportDialog 展示，且对空结果/异常均有兜底文案。
        不下沉 Worker——查重是 SQL 下推的快速查询。
        """
        self._context.detect_duplicates_controller.detect_and_show()

    # ---- Library management (Phase E E-4, ADR-034) ----

    def _on_manual_attribution_clicked(self) -> None:
        """指定人员归档（追加轮 29）：单脸未匹配照片 → 指定人员 + 批次.

        不占任务准入：模态对话框自身独占交互，服务调用为快速同步路径；
        忙态下批量栏按钮已置灰（``_update_bulk_bar``）。
        """
        selected = self._collect_selected_photo_ids()
        if not selected:
            return
        roster = self._context.services.manage_people.roster()
        dialog = ManualAttributionDialog(
            self._context.services.manual_attribution,
            tuple(selected),
            roster.batches,
            parent=self,
        )
        if not dialog.exec():
            return
        logger.info("Photo library manual attribution executed")
        self._refresh_photo_list()
        self._people_admin_page.refresh()
        self._refresh_workspace_state()
        self._status_label.setText(
            self._status_label.text() + " · " + dialog.last_message(),
        )

    @_exclusive(ACTION_DELETE_PHOTOS)
    def _on_delete_photos_clicked(self) -> None:
        """Remove the selected photo registrations after confirmation (E-4).

        Flow: collect multi-selection → preview cascade counts → confirm dialog
        (disk-file disclaimer, D3) → execute → refresh list. Synchronous on the
        UI thread (fast SQLite push-down, same rationale as archive preview).
        """
        selected = self._collect_selected_photo_ids()
        if not selected:
            QMessageBox.information(
                self,
                DELETE_PHOTOS_NO_SELECTION_TITLE,
                DELETE_PHOTOS_NO_SELECTION,
            )
            return
        try:
            preview = self._context.services.delete_photos.preview(selected)
            if preview.is_empty:
                QMessageBox.information(
                    self,
                    DELETE_PHOTOS_NO_SELECTION_TITLE,
                    DELETE_PHOTOS_NO_SELECTION,
                )
                return
            if not PhotoDeletionConfirmDialog(preview, parent=self).exec():
                return
            result = self._context.services.delete_photos.execute(
                DeletePhotosCommand(photo_ids=selected)
            )
        except Exception as exc:  # noqa: BLE001  # UI boundary: show the user, log the detail
            logger.exception("Photo registration deletion failed unexpectedly")
            QMessageBox.critical(self, DELETE_FAILED_TITLE, DELETE_FAILED_MESSAGE.format(detail=exc))
            return
        self._refresh_photo_list()
        self._refresh_workspace_state()
        QMessageBox.information(
            self,
            DELETE_PHOTOS_DONE_TITLE,
            DELETE_PHOTOS_DONE.format(
                removed=result.removed,
                recognition_cascade=result.recognition_cascade,
                archive_cascade=result.archive_cascade,
            ),
        )

    @_exclusive(ACTION_DELETE_PERSON)
    def _on_delete_person_clicked(self) -> None:
        """Open the person-deletion dialog and run the confirmed removal (E-4).

        The dialog owns selection + live preview (D2: 嵌入删除、识别归属置空、
        照片全保留明示); on accept we execute the confirmed id and refresh the
        filter person axis + photo list (recognition attributions changed).
        """
        dialog = PersonDeletionDialog(
            self._context.services.list_persons,
            self._context.services.delete_person,
            parent=self,
        )
        if not dialog.exec():
            return
        person_id = dialog.selected_person_id()
        person_name = dialog.selected_person_name()
        if person_id is None:
            return
        try:
            result = self._context.services.delete_person.execute(
                DeletePersonCommand(person_ids=(person_id,))
            )
        except Exception as exc:  # noqa: BLE001  # UI boundary: show the user, log the detail
            logger.exception("Person deletion failed unexpectedly")
            QMessageBox.critical(self, DELETE_FAILED_TITLE, DELETE_FAILED_MESSAGE.format(detail=exc))
            return
        self._refresh_filter_persons()
        self._refresh_photo_list()
        self._refresh_workspace_state()
        QMessageBox.information(
            self,
            PERSON_DELETE_DIALOG_TITLE,
            PERSON_DELETE_DONE.format(
                name=person_name,
                assignment_cascade=result.assignment_cascade,
                sample_cascade=result.sample_cascade,
                embedding_cascade=result.embedding_cascade,
                recognition_orphaned=result.recognition_orphaned,
            ),
        )

    # ---- 全库重新分析（维护入口，任务书 D1） ----

    @_exclusive(task_label("run_recognition"))
    def _on_reanalyze_all_clicked(self) -> None:
        """数据工具维护入口：对库内全部照片重新执行检测与特征提取。

        走既有 RecognitionRunController 全库路径（photo_ids=None，全档范围
        FaceCountRange(1, None)）——与退役的「运行人脸识别」主链同管道，仅
        入口降级为低频维护操作。模型缺失/空库由控制器拒因并上状态栏。
        """
        photos = self._context.repositories.photos.list_all()
        if not photos:
            self._status_label.setText(text.REANALYZE_ALL_NONE)
            return
        box = QMessageBox(self)
        box.setWindowTitle(text.ACTION_REANALYZE_ALL)
        box.setText(text.REANALYZE_ALL_CONFIRM)
        box.setStandardButtons(
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
        )
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        if box.exec() != QMessageBox.StandardButton.Ok:
            return
        from photo_archiver.domain import FaceCountRange

        runnable = self._recognition_run_controller.start_run(
            (FaceCountRange(1, None),),
            photo_ids=None,
        )
        if runnable is None:
            reason = self._recognition_run_controller.last_refusal_reason
            self._status_label.setText(reason or STATUS_MATCH_UNAVAILABLE)
            return
        self._status_label.setText(STATUS_TASK_PREPARING.format(label=task_label("run_recognition")))
        self._connect_task_signals(runnable, self._recognition_run_controller.connect_signals)

    # ---- Face clustering (D-4) ----

    @_exclusive(task_label("face_clustering"))
    def _on_cluster_run_clicked(self) -> None:
        """Start one clustering execution over the selected feature dataset.

        任务书 §3/D2：点击先弹聚类范围选择（五档脸数预设，默认 [1]），随后
        以所选特征数据（single_run 口径）发起聚类，锚点 = 页面所选识别运行
        （代际挂靠与历史查看不变）。

        Owner 2026-11-22（迁移主线·阶段 2）：聚类卡在数据处理中心——特征
        数据与人员名单口径均读自本页（「全部名单」＝None 回退全库口径），
        随命令进参数快照，聚类完成后的自动建议按同一名单口径执行。
        """
        run_id = self._data_processing_page.selected_recognition_run_id()
        if run_id is None:
            self._status_label.setText(text.CLUSTER_PAGE_NO_RUNS)
            return
        dialog = ClusterRangeDialog(self)
        if not dialog.exec():
            return
        runnable = self._cluster_controller.start_cluster(
            run_id,
            selected_ranges=dialog.selected_ranges,
            roster_batch_id=self._data_processing_page.selected_roster_batch_id(),
        )
        if runnable is None:
            reason = self._cluster_controller.last_refusal_reason
            self._status_label.setText(reason or text.CLUSTER_UNAVAILABLE)
            return
        self._status_label.setText(
            STATUS_TASK_PREPARING.format(label=task_label("face_clustering")),
        )
        self._connect_task_signals(runnable, self._cluster_controller.connect_signals)

    def _on_cluster_results_clicked(self) -> None:
        """Open the review workbench for the page's selected cluster generation.

        2.9.26（识别与复核上下文整理）：复核上下文＝浏览与复核区**当前选中
        的聚类代际**（完整 ``FaceClusterRun``）——对话框锚定该代际的识别运
        行、首次打开即选中该代际；建议生成的名单口径以该代际的参数快照为
        准（缺失/无效/批次已删时对话框内要求显式选择）。「新建聚类」区的
        特征数据/人员名单选择只决定新运行，不再影响终审口径。

        Owner 2026-10-31「已有批量终审在执行」全链根因修复：本入口不再
        ``@_exclusive`` 占位——模态对话框存活期间该预留永不释放，对话框内
        的确认/批量通过准入会被它全部拒绝（日志实证 held by '人脸聚类结果'）。
        对话框自身经协调器准入批量终审（refuse 语义保留）；模态期间用户本就
        无法触达其他窗口动作，此占位纯冗余。
        """
        generation = self._data_processing_page.selected_generation()
        if generation is None:
            self._status_label.setText(text.CLUSTER_PAGE_NO_GENERATION)
            return
        # 界面优化 §5：配对功能整合进聚类结果界面（独立工作台入口已移除）。
        # Owner 2026-10-31 卡顿修复·A：注入协调器+执行器——批量确认/批量通过
        # 走后台任务管线（进度/取消/忙碌准入），对话框关独立使用仍同步回退。
        ClusterResultsDialog(
            self._context.services.cluster_results,
            generation.recognition_run_id,
            parent=self,
            thumbnail_source=self._photo_list_controller,
            suggest_service=self._context.services.suggest_pairings,
            workbench_service=self._context.services.pairing_workbench,
            ignore_service=self._context.services.photo_ignore,
            list_persons=self._context.services.list_persons,
            task_coordinator=self._task_coordinator,
            task_executor=self._pairing_batch_executor,
            # 2.9.26：初始代际＝页面选中代际；名单口径＝按代际参数快照解析
            #（roster_scope_options 供快照存在性校验与显式覆盖选择）。
            initial_cluster_run_id=generation.id,
            roster_scope_options=self._data_processing_page.roster_scope_options(),
        ).exec()
        # Owner 2026-11-23 交互审计：对话框内的终审/生成建议已落库——返回后
        # 必须重读两处展示：数据中心卡片（指派状态/人名）与人员页匹配标记/
        # 统计（全库最新代际锚点），否则停留在打开前的陈旧状态。
        self._data_processing_page.refresh()
        self._people_admin_page.refresh_match_state()

    # ------------------------------------------------------------------
    # Phase 5 Commit 1: Export UI wiring
    # ------------------------------------------------------------------

    @_exclusive(task_label("export_clusters"))
    def _on_export_clicked(self) -> None:
        """Export one approved clustering generation through the cluster pipeline.

        Owner 2026-11-22：数据工具「导出数据」改为聚类数据出口——弹窗选择
        聚类代际与目标文件夹，接受后只提交人工终审通过簇的照片复制任务；
        与数据处理中心导出共用同一 DataCenterController/Worker 管线。
        """
        try:
            runs = self._data_center_controller.list_runs()
        except Exception as exc:  # noqa: BLE001 - UI read boundary with feedback
            logger.exception("Cluster export generation list failed")
            QMessageBox.warning(
                self,
                text.CLUSTER_EXPORT_DIALOG_TITLE,
                text.CLUSTER_EXPORT_LOAD_FAILED.format(detail=exc),
            )
            return
        dialog = ClusterExportDialog(
            runs=runs,
            load_clusters=self._data_center_controller.list_approved_clusters,
            default_output_root=self._settings_controller.load().default_export_path,
            parent=self,
        )
        if not dialog.exec():
            return
        destination = dialog.destination
        clusters = dialog.clusters
        if destination is None or not any(
            cluster.photo_count > 0 for cluster in clusters
        ):
            return
        self._progress.setValue(0)
        self._status_label.setText(STATUS_TASK_PREPARING.format(
            label=task_label("export_clusters"),
        ))
        runnable = self._data_center_controller.export(destination, clusters)
        if runnable is None:
            return
        self._connect_task_signals(
            runnable, self._data_center_controller.connect_signals,
        )

