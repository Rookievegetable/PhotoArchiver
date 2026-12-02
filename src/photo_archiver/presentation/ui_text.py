"""用户可见文案表（ui-rules §24 Internationalization）.

Presentation 层所有面向用户的文本统一在此定义为常量——单一翻译置换点，
视图代码不散落硬编码字符串。键名按视图分组；带占位的模板用 ``str.format``。

约定：
- 任务名（WorkerTask.name，如 ``import_people``）是逻辑标识符，保持英文不动；
  用户可见的任务标签经 :func:`task_label` 映射为中文（``TASK_LABELS``）。
- 域/应用层契约文本（异常 message、枚举值、conflict strategy 值等）不在本表——
  它们是契约，不是 UI 文案。
- Window 标题保留产品名 ``PhotoArchiver``。
"""

from __future__ import annotations

from datetime import datetime

# ---- 主窗口 · 工具栏 ----
APP_VERSION = "2.9.28"  # 与 pyproject 同步；标题显示＝运行构建防呆标识（Owner 2026-10-31）。
# 2.9.16＝审核中心更换为数据处理中心（已终审簇树形文件夹 + 按簇导出；审批队列整体移除）。
# 2.9.15＝「归档到该人员」可用态改绿色（success；禁用态自动置灰）。
# 2.9.14＝单脸硬前提前置到照片墙选区（含多人脸选区直接禁用归档入口）。
# 2.9.13＝指定人员归档：零可归档禁用确认键 + 批次人员关联搜索。
# 2.9.12＝照片库指定人员归档（单脸未匹配照片 → 指定人员+批次）。
# 2.9.11＝聚类只用选定照片批次（single_run）+ 建议只匹配选定来源批次人员。
# 2.9.10＝多选时确认键禁用（批量只走「批量通过」——防整选区误标到最后目标）。
# 2.9.9＝导入预览处理动作下拉禁滚轮换值（滚轮穿透给表格滚动）。
# 2.9.8＝扫描完成后聚类卡随终态刷新（特征数据下拉不再停在空态）。
# 2.9.7＝导入预览拆分键幽灵残留修复（行位复用继承旧控件+判定同口径）。
# 2.9.6＝概览页撤除步骤状态徽章（纯操作指引，不做状态管理）。
# 2.9.5＝照片库批次查看/删除（B+C 合并）；人脸聚类卡撤「名单/照片」两键。
# 2.9.4＝运行记录清理（批次删除功能 C）：识别运行残留记录的第三级删除终口。
# 2.9.3＝0 人残留批次记录可经「同时删除批次记录」清理（先前确认键禁用死锁）。
# 2.9.2＝簇列表状态染色真正上屏（委托补画被 QSS 丢弃的模型底色画笔）。
# 2.9.1＝专用线程池修复（42bb12f）：批量终审不再被缩略图波次饿死。
MAIN_WINDOW_TITLE = f"PhotoArchiver v{APP_VERSION}"
ACTION_IMPORT_PEOPLE = "导入人员"
ACTION_SCAN_FOLDER = "扫描文件夹"
ACTION_ARCHIVE = "归档"
ACTION_RUN_FACE_RECOGNITION = "运行人脸识别"
ACTION_EXPORT_DATA = "导出数据"
ACTION_DETECT_DUPLICATES = "检测重复"
ACTION_SETTINGS = "设置"
ACTION_CANCEL_TASK = "取消任务"

# ---- 主窗口 · 任务状态 ----
# WorkerTask.name（逻辑标识）→ 用户可见任务标签。
TASK_LABELS = {
    "import_people": "人员导入",
    "import_confirm": "导入确认",
    "scan_and_register_photos": "扫描",
    "scan_photos": "扫描并识别特征",
    "match_persons": "人脸识别",
    "run_recognition": "人脸识别",
    "face_clustering": "人脸聚类",
    "archive_photos": "归档",
    "export": "导出",
    "export_clusters": "簇导出",
}
STATUS_READY = "就绪"
STATUS_TASK_STARTED = "{label}已开始"
STATUS_TASK_COMPLETED = "{label}完成"

# ---- 导入预览与确认（人员导入重设计 阶段 A） ----
IMPORT_PREVIEW_TITLE = "导入预览与确认"
# 参考图页头副标题（2026-10-30 视觉对齐，非破坏性新增键）。
IMPORT_PREVIEW_SUBTITLE = "请在导入前预览各册数据，确认无误后再进行导入。"
IMPORT_PREVIEW_FILE_LABEL = "文件："
IMPORT_PREVIEW_ENCODING_LABEL = "编码："
IMPORT_PREVIEW_DELIMITER_LABEL = "分隔符："
IMPORT_PREVIEW_SHEET_LABEL = "工作表："
IMPORT_PREVIEW_HEADER_LABEL = "首行为表头"
IMPORT_PREVIEW_REPARSE_BUTTON = "重新解析"
IMPORT_PREVIEW_COL_RAW = "原始内容"
IMPORT_PREVIEW_COL_NAME = "姓名"
IMPORT_PREVIEW_COL_IDENTITY = "工号"
IMPORT_PREVIEW_COL_DEPARTMENT = "部门"
IMPORT_PREVIEW_COL_NOTE = "备注"
IMPORT_PREVIEW_COL_WARNINGS = "告警"
IMPORT_PREVIEW_COL_ACTION = "处理动作"
IMPORT_PREVIEW_ACTION_CREATE = "新建人员"
IMPORT_PREVIEW_ACTION_MERGE = "合并到已有人员"
IMPORT_PREVIEW_ACTION_SKIP = "跳过"
IMPORT_PREVIEW_SPLIT_BUTTON = "拆分"
IMPORT_PREVIEW_SPLIT_NOOP = "未发现多个姓名，无需拆分（如输入了多个姓名，请用、或 , 分隔）。"
IMPORT_PREVIEW_COUNTS = "共 {total} 行 · 将新建 {create} · 合并 {merge} · 跳过 {skip} · 告警 {warnings}"
IMPORT_PREVIEW_CONFIRM_BUTTON = "确认导入"
IMPORT_PREVIEW_CANCEL_BUTTON = "取消"
IMPORT_PREVIEW_EMPTY_FILE = "文件中没有可导入的数据行。"
IMPORT_PREVIEW_CONFIRM_LARGE = "名单超过 {limit} 行，确认将在后台执行，完成后状态栏显示结果。"
# 告警 code → 中文模板（与解析服务的结构化告警一一对应）
IMPORT_WARNING_TEXTS = {
    "empty_name": "姓名为空，默认跳过",
    "multi_name": "该单元格疑似包含 {detail} 个姓名，可点击「拆分」",
    "group_title": "疑似组标题（{detail}），默认跳过，不作为人员写入",
    "identity_duplicate_in_file": "工号在名单内重复（强冲突）：{detail}，默认跳过",
    "identity_duplicate_db": "工号与库内已有人员重复（强冲突），将合并名单顺序",
    "name_department_duplicate_in_file": "姓名+部门在名单内重复（弱冲突）",
    "name_department_duplicate_db": "姓名+部门与库内已有人员重复（弱冲突），将合并名单顺序",
}
IMPORT_PREVIEW_DEFAULT_WARNING = "{code}: {detail}"  # 未知告警兜底
# P8 告警分级：已知 7 种 code 按现有文案语义归类为三级（与 IMPORT_WARNING_TEXTS
# 一一对应）；未知 code 一律落入 default（默认样式，不崩溃）。
IMPORT_WARNING_SEVERITY_STRONG = "strong"  # 强冲突（工号重复）
IMPORT_WARNING_SEVERITY_WEAK = "weak"  # 弱冲突（姓名+部门重复）
IMPORT_WARNING_SEVERITY_INFO = "info"  # 提示（空名 / 多名 / 组标题）
IMPORT_WARNING_SEVERITY_DEFAULT = "default"  # 未知 code 兜底样式
IMPORT_WARNING_SEVERITIES = {
    "identity_duplicate_in_file": IMPORT_WARNING_SEVERITY_STRONG,
    "identity_duplicate_db": IMPORT_WARNING_SEVERITY_STRONG,
    "name_department_duplicate_in_file": IMPORT_WARNING_SEVERITY_WEAK,
    "name_department_duplicate_db": IMPORT_WARNING_SEVERITY_WEAK,
    "empty_name": IMPORT_WARNING_SEVERITY_INFO,
    "multi_name": IMPORT_WARNING_SEVERITY_INFO,
    "group_title": IMPORT_WARNING_SEVERITY_INFO,
}
IMPORT_WARNING_SEVERITY_LABELS = {
    IMPORT_WARNING_SEVERITY_STRONG: "强冲突",
    IMPORT_WARNING_SEVERITY_WEAK: "弱冲突",
    IMPORT_WARNING_SEVERITY_INFO: "提示",
}
# P10（D6-A）：取消后的状态文案不再暗示可回看草稿——不新建回看入口。
STATUS_IMPORT_DRAFT_PARSED = "取消将丢弃本次草稿；如需导入请重新选择文件"
STATUS_IMPORT_CONFIRMED = "导入完成：新建 {imported} · 合并 {merged} · 跳过 {skipped}"
STATUS_IMPORT_CONFIRM_ERRORS = "；{count} 行失败（详情见日志）"
STATUS_IMPORT_CONFIRM_WORKER = "导入确认已提交后台执行，完成后显示结果。"
# ---- 人员与分组页（人员导入重设计 阶段 B） ----
# 参考图 A1/A2 页头（2026-10-30 视觉对齐；非破坏性新增键；原 hint 语义保留）。
PEOPLE_PAGE_TITLE = "人员与分组"
PEOPLE_PAGE_SUBTITLE = "管理人员信息与分组关系，按批次查看与调整名单顺序。"
PEOPLE_PAGE_ROSTER_TAB = "人员名单"
PEOPLE_PAGE_STATS_EXPAND = "展开统计"
PEOPLE_PAGE_STATS_COLLAPSE = "收起统计"
# 参考图 B4「⋯ 更多 ▾」收纳按钮（决策项 #5 按图推翻）。
PEOPLE_PAGE_MORE_BUTTON = "⋯ 更多"
# 复选框选择列 tooltip（DEC-06 按图推翻）。
PEOPLE_PAGE_SELECT_TOOLTIP = "勾选＝选中该行（与行点击/Ctrl 多选等效）。"
# 表头全选框 tooltip（Owner 2026-10-31）。
PEOPLE_PAGE_HEADER_CHECK_TOOLTIP = "全选 / 全不选（方块＝部分选中）"
PEOPLE_PAGE_HINT = (
    "名单顺序即「照片库」人员筛选下拉的展示顺序。选择某个「来源批次」后，"
    "可拖动行或使用「上移 / 下移」调整该批次成员的名次（改动立即保存）；"
    "「全部批次」视图则以同样方式调整全库名单顺序。"
)
PEOPLE_PAGE_ADD_BUTTON = "新增人员"
PEOPLE_PAGE_EDIT_BUTTON = "编辑"
PEOPLE_PAGE_MOVE_UP = "上移"
PEOPLE_PAGE_MOVE_DOWN = "下移"
# 2.9.27 操作层级改版：选区操作栏（有选中人员时显示）与「名单管理」菜单。
PEOPLE_PAGE_SELECTION_COUNT = "已选择 {count} 人"
PEOPLE_PAGE_DELETE_BASE = "删除所选"
PEOPLE_PAGE_DELETE_SELECTED = "删除所选（{count}）"
PEOPLE_PAGE_MANAGE_MENU = "名单管理"
PEOPLE_PAGE_MANAGE_MENU_TOOLTIP = "影响范围更大的名单维护操作（删除整个导入批次、清空全部人员）。"
PEOPLE_PAGE_DELETE_BATCH_MENU = "删除导入批次……"
PEOPLE_PAGE_CLEAR_ALL_MENU = "清空全部人员……"
PEOPLE_PAGE_BATCH_FILTER_LABEL = "来源批次："
PEOPLE_PAGE_BATCH_ALL = "全部批次"
# 批次条目标签经 import_batch_entry_label() 组装（D10：文件名 · 创建时间 ·
# 状态（N 人）——库中存在同名批次，纯"文件名（人数）"无法区分且删除入口
# 有误删风险）。
PEOPLE_PAGE_BATCH_FILTER_HINT = "单批次视图可调序：拖动行或「上移 / 下移」仅调整本批次成员的名次（其他批次名次不变）。"
# Owner 2026-10-31 推翻 2026-10-28 只读裁决：全部批次视图同样可调序（全库名单顺序）。
PEOPLE_PAGE_BATCH_READONLY_HINT = "全部批次视图：拖动行或「上移 / 下移」调整全库名单顺序（跨批次）。"
PEOPLE_PAGE_COL_ORDER = "顺序"
PEOPLE_PAGE_COL_GROUP_ORDINAL = "组/序"
PEOPLE_PAGE_COL_NAME = "姓名"
PEOPLE_PAGE_COL_IDENTITY = "工号"
PEOPLE_PAGE_COL_DEPARTMENT = "部门"
PEOPLE_PAGE_COL_NOTE = "备注"
PEOPLE_PAGE_COL_BATCH = "来源批次"
PEOPLE_PAGE_COL_MATCH_STATUS = "匹配状态"
# P4（D3-A）：人员行「匹配状态」按统计锚点（最新代际）的当前有效决策判定。
# Owner 2026-11-23 交互审计：锚点已改为**全库最新聚类代际**（聚类卡迁出后
# 本页不再有运行选择上下文），文案同步去「当前识别运行」表述。
PEOPLE_PAGE_MATCH_STATUS_MARKED = "已匹配"
PEOPLE_PAGE_MATCH_STATUS_UNMATCHED = "未匹配"
PEOPLE_PAGE_MATCH_STATUS_NONE = "—"
PEOPLE_PAGE_MATCH_STATUS_TOOLTIP = (
    "按统计锚点（全库最新聚类代际）的当前有效决策判定：该代际无此人员的有效"
    "决策即显示「未匹配」；全库尚无聚类代际时无判定数据（显示「—」）。"
)
# P4：右侧统计面板（锚点 = 全库最新聚类代际；批次筛选不联动）。
PEOPLE_PAGE_STATS_TITLE = "统计"
PEOPLE_PAGE_STATS_ANCHOR_LABEL = "统计锚点：{anchor}（最新代际）"
PEOPLE_PAGE_STATS_PHOTO_COUNT = "照片数：{count}"
PEOPLE_PAGE_STATS_FACE_COUNT = "人脸数：{count}"
PEOPLE_PAGE_STATS_MATCHED_COUNT = "已匹配人物数：{count}"
PEOPLE_PAGE_STATS_UNMATCHED_COUNT = "未匹配人物数：{count}"
PEOPLE_PAGE_STATS_CALIBER_NOTE = (
    "口径：统计锚点为全库最新聚类代际；人员域与聚类域分离，"
    "「来源批次」筛选不联动本面板。"
)
PEOPLE_PAGE_STATS_EMPTY_NO_RUN = "尚无识别运行，暂无统计。"
PEOPLE_PAGE_STATS_EMPTY_NO_GENERATION = "全库尚无聚类代际，暂无统计。"
PEOPLE_PAGE_STATS_EMPTY_NO_ROSTER = "名单为空，暂无统计。"
PEOPLE_PAGE_STATS_UNAVAILABLE = "统计服务不可用。"
# 组/序列（阶段 2 方案 a）单元格 tooltip：说明派生依据（纯只读展示值）。
PEOPLE_PAGE_GROUP_ORDINAL_TOOLTIP = (
    "派生显示值，不写入数据库：序号 = 姓名开头的数字前缀（无前缀显示"
    "「—」）；组号 = 沿名单顺序，数字前缀不再接续「前一序号 + 1」的跳变处"
    " +1（仅派生出一组时组号显示「—」）。拖拽排序后自动重算。"
)
PEOPLE_PAGE_MANUAL_SOURCE = "手工新增"
PEOPLE_PAGE_EMPTY = "名单为空。可用「新增人员」手工录入，或用「导入人员」批量导入名单。"
# 导入入口提示（Owner 2026-10-30：入口由顶部工具栏移入本页工具栏）。
PEOPLE_PAGE_IMPORT_TOOLTIP = "批量导入人员名单文件（xlsx / csv），导入后可调整名次。"
PEOPLE_PAGE_EMPTY_FILTERED = "该批次没有仍在名单中的人员（人员可能在后续导入中被合并或删除）。"
PEOPLE_PAGE_DIALOG_ADD_TITLE = "新增人员"
PEOPLE_PAGE_DIALOG_EDIT_TITLE = "编辑人员"
PEOPLE_PAGE_NAME_LABEL = "姓名（必填）"
PEOPLE_PAGE_IDENTITY_LABEL = "工号 / 证件号"
PEOPLE_PAGE_DEPARTMENT_LABEL = "部门"
PEOPLE_PAGE_NOTE_LABEL = "备注"
PEOPLE_PAGE_SAVE_BUTTON = "保存"
PEOPLE_PAGE_CANCEL_BUTTON = "取消"
PEOPLE_PAGE_ADDED = "已新增「{name}」，排在名单末尾。"
# Owner 2026-11-23（批次视图新增归属修复）：选中来源批次时新增的提示。
PEOPLE_PAGE_ADDED_TO_BATCH = "已新增「{name}」，加入当前批次并排在批次末尾。"
PEOPLE_PAGE_EDITED = "已保存「{name}」的修改。"
PEOPLE_PAGE_REORDERED = "名单顺序已保存（{count} 人）。"
PEOPLE_PAGE_REORDER_HINT = (
    "名单顺序已调整：配对工作台中既有待确认建议可能与新顺序不一致，"
    "重新生成建议将采用最新顺序（不自动改写已确认配对）。"
)
PEOPLE_PAGE_DELETED = "已删除「{name}」：照片全部保留、历史识别归属转为未分配。"
PEOPLE_PAGE_SAVE_FAILED = "保存失败：{detail}"
PEOPLE_PAGE_SAVE_FAILED_TITLE = "无法保存名单修改"
PEOPLE_PAGE_DELETE_FAILED = "删除失败：{detail}"
PEOPLE_PAGE_DELETE_FAILED_TITLE = "无法删除人员"
# AUDIT 2026-09-20：识别完成必须区分"无脸"与"读图失败"，不得静默吞掉不可读照片。
STATUS_MATCH_SUMMARY = "处理 {processed} 张 · 检出人脸 {faces} 张"
STATUS_MATCH_UNREADABLE = "无法读取 {unreadable} 张（文件缺失或路径不可用）"
# 阶段 C Commit 3：新识别运行（RecognitionRun）完成摘要——五类计数一次给全，
# 与 run 统计列同口径（face/unreadable/no_face/error/in_scope/out_of_scope）。
STATUS_RUN_SUMMARY = (
    "检出人脸 {faces} 张 · 无法读取 {unreadable} 张 · 无脸 {no_face} 张 · 检测异常 {errors} 张"
)
STATUS_RUN_SCOPE_SUMMARY = "范围内 {in_scope} 张 · 范围外 {out_of_scope} 张"
STATUS_TASK_FAILED = "{label}失败。"
STATUS_TASK_CANCELLED = "{label}已取消。"
STATUS_CANCELLING = "正在请求取消；当前处理单元完成后停止，已完成部分会保留"
STATUS_CANCEL_FAILED = "取消请求未能发送；任务仍在运行，可重试。详情请查看日志。"
STATUS_TASK_BUSY = "{label}正在进行，请等待当前操作结束后重试。"
STATUS_TASK_PREPARING = "正在准备{label}…"
STATUS_PROGRESS_UNKNOWN = "总数未知"
STATUS_TASK_PROGRESS = "{label} · {progress} · {message}"
STATUS_TASK_CANCEL_PROGRESS = "{status} · {cancellation}"
STATUS_OPERATION_FAILED = "操作未能启动：{detail}"
STATUS_REFRESH_FAILED = "页面刷新失败，请稍后重试；详情请查看日志。"
# 概览页第 4 步（审核步骤卡）仍以待审核数为数据口径（页面职责不变）。
STATUS_PENDING_REVIEW_COUNT = "{count} 条识别结果待审核"

# ---- 主窗口 · 对话框与流程提示 ----
DIALOG_SELECT_PHOTO_FOLDER = "选择照片文件夹"
DIALOG_SELECT_PEOPLE_FILE = "选择人员文件"
PEOPLE_FILE_FILTER = "人员文件 (*.csv *.tsv *.txt *.xlsx *.xlsm *.xls)"
STATUS_SCANNING_FOLDER = "正在扫描 {folder} …"
STATUS_IMPORTING_FILE = "正在导入 {path} …"
STATUS_ARCHIVING = "正在归档…"
STATUS_EXPORTING = "正在导出…"
STATUS_SCAN_UNAVAILABLE = "扫描不可用。"
STATUS_SCAN_ENUMERATION_FAILED = "扫描目录枚举失败：{detail}"
STATUS_MATCH_UNAVAILABLE = "人脸识别不可用。"

# 归档前置警告
ARCHIVE_DIALOG_TITLE = "归档"
ARCHIVE_ROOT_SETUP_PROMPT = (
    "尚未配置归档根目录，无法归档。\n\n是否现在打开「设置」配置归档根目录？"
)
ARCHIVE_ROOT_SETUP_BUTTON = "去设置"
ARCHIVE_ROOT_SETUP_CANCEL = "暂不"
ARCHIVE_NOTHING_TO_ARCHIVE = (
    "没有可归档的照片（跳过 {skipped} 项）。请先通过「审核待处理」确认识别结果。"
)

# 插件动作渲染
PLUGIN_ERROR_TITLE = "插件错误"
PLUGIN_ACTION_FAILED = "插件动作「{action_id}」执行失败，详情请查看日志。"
PLUGIN_RESULT_TITLE = "插件：{action_id}"
PLUGIN_FAILURE_NO_DETAIL = "动作执行失败（未提供详细信息）。"

# ---- 筛选栏（FilterBar） ----
# 占位语义：下拉列表只含真实选项；未选中任何项（currentIndex == -1）时
# 闭合框内以灰色占位文字提示"该轴不设约束"。
FILTER_PERSON_LABEL = "人员："
FILTER_ALL_PERSONS = "全部人员"
FILTER_PERSON_TOOLTIP = "先选择名单批次以限定人员列表；再选择人员筛选照片。选择“全部人员（未锁定）”可解除人员筛选；支持输入关键字即时搜索。"
FILTER_ROSTER_BATCH_LABEL = "名单批次："
FILTER_ROSTER_BATCH_ALL = "全部名单批次"
FILTER_ROSTER_BATCH_TOOLTIP = "先选择人员名单的导入批次，再从该批次中选择人员；批次仅限定人员选项。"
FILTER_PERSON_UNLOCKED = "全部人员（未锁定）"
FILTER_PERSON_UNLOCKED_TOOLTIP = "取消人员锁定，恢复显示全部人员对应的照片。"
# 2.9.24 状态筛选语义重构 ＋ 2.9.25（Owner：只保留全选键与取消全选键）：
# 勾选集驱动——「全选」＝不限制照片状态；「取消全选」＝明确零结果（绝不
# 隐式回退全库）；部分勾选＝逐状态并集。
FILTER_STATUS_SELECT_ALL = "全选"
FILTER_STATUS_SELECT_NONE = "取消全选"
FILTER_STATUS_SELECT_ALL_TOOLTIP = "勾选全部状态＝不限制照片状态：显示当前其他条件（人员/时间/批次）下的全部照片。"
FILTER_STATUS_SELECT_NONE_TOOLTIP = "取消全部勾选＝结果为空（不会隐式显示全库）。"
FILTER_STATUS_PLACEHOLDER_TOOLTIP = "勾选要查看的状态；全选＝不限制，全部取消＝结果为空。"
FILTER_STATUS_PENDING = "待审核"
FILTER_STATUS_APPROVED = "已通过"
FILTER_STATUS_REJECTED = "已拒绝"
FILTER_STATUS_UNMATCHED = "未匹配"
# 参考图 M8 右侧筛选面板（2026-10-30 视觉对齐；DEC-06 按图推翻＝状态复选框
# 多选＋计数）。非破坏性新增键。
FILTER_PANEL_TITLE = "筛选条件"
FILTER_PANEL_PEOPLE_TITLE = "人员范围"
FILTER_PANEL_STATUS_TITLE = "状态"
FILTER_PANEL_TIME_TITLE = "拍摄时间"
FILTER_STATUS_SELECTION_HINT = "「全选」＝不限制状态；「取消全选」＝结果为空；部分勾选按并集查询。"
FILTER_STATUS_COUNT_FORMAT = "{label}（{count}）"
FILTER_FROM_LABEL = "起始时间："
FILTER_TO_LABEL = "截止时间："
FILTER_FROM_TOOLTIP = "筛选捕获时间晚于此时刻（含）的照片。"
FILTER_TO_TOOLTIP = "筛选捕获时间早于此时刻（含）的照片。"

# ---- 筛选栏 · 时间模式与摘要（Batch 4；2.9.24 增批次段与零选状态） ----
FILTER_TIME_LABEL = "时间："
FILTER_TIME_ALL = "全部时间"
FILTER_TIME_CUSTOM = "自定义时间"
FILTER_DATE_RANGE_INVALID = "开始时间晚于结束时间，已暂停筛选；请修正后再试。"
FILTER_SUMMARY_NONE = "未启用筛选"
FILTER_SUMMARY_PERSON = "人员：{name}"
FILTER_SUMMARY_STATUS = "状态：{name}"
FILTER_SUMMARY_STATUS_NONE = "状态：未选择（结果为空）"
# 2.9.29 空间适配：时间两界恒成对出现（自定义模式同时展开起止），合并为一段；
# 批次两类前缀区分（人员名单批次＝导入名单的批次轴，识别批次＝照片库批次轴）。
FILTER_SUMMARY_TIME = "拍摄时间：{start} ~ {end}"
FILTER_SUMMARY_ROSTER_BATCH = "人员名单批次：{name}"
FILTER_SUMMARY_RUN = "识别批次：{name}"
FILTER_SUMMARY_SEPARATOR = " · "
FILTER_RESULT_COUNT = "{count} 张照片"
FILTER_DATE_FORMAT = "%Y-%m-%d"

# ---- 照片库 · 页头（参考图 M2 视觉对齐；非破坏性新增键） ----
LIBRARY_PAGE_TITLE = "照片库"
LIBRARY_PAGE_STATS = "共 {photos} 张照片 · {persons} 人"
# 2.9.23：照片库页头通用「下一步」按钮退役——全局唯一下一步入口＝工作台。

# ---- 照片库 · 空态三态（Batch 4） ----
PHOTO_EMPTY_LIBRARY_TITLE = "库中还没有照片——扫描照片目录后，照片会出现在这里。"
PHOTO_EMPTY_LIBRARY_ACTION = "扫描照片"
PHOTO_EMPTY_FILTERED_TITLE = "没有照片符合当前筛选条件。"
PHOTO_EMPTY_FILTERED_ACTION = "清除筛选"
PHOTO_EMPTY_BUSY = "任务进行中；完成后照片墙将按当前筛选自动刷新。"
# 2.9.24 自选零状态空态（第 4 空态：与"筛选无结果"区分——原因在状态选择，
# 动作只切回全部状态模式，保留人员/时间/批次条件）。
PHOTO_EMPTY_ZERO_STATUS_TITLE = "尚未选择任何状态，因此没有匹配照片。"
PHOTO_EMPTY_ZERO_STATUS_ACTION = "显示全部状态"

# ---- 照片库 · 选择态批量操作栏（Batch 4） ----
BULK_ARCHIVE_BUTTON = "归档所选（{count}）"
BULK_DELETE_BUTTON = "移除登记（{count}）"

# ---- 照片库 · 选择操作簇（2026-09-30 选中态优化） ----
# 「全选」常驻可见（0 选区时也能建立第一次选区）；「清除选择」仅在有选区时出现。
SELECT_ALL_PHOTOS = "全选"
CLEAR_SELECTION = "清除选择"

# ---- 照片详情对话框（Batch 4） ----
PHOTO_DETAIL_TITLE = "照片详情"
PHOTO_DETAIL_NAME = "文件名：{name}"
PHOTO_DETAIL_PATH = "路径：{path}"
PHOTO_DETAIL_CAPTURED = "拍摄时间：{time}"
PHOTO_DETAIL_CAPTURED_UNKNOWN = "拍摄时间：未知"
PHOTO_DETAIL_STATUS = "状态：{badge}"
PHOTO_DETAIL_THUMB_PENDING = "缩略图尚未生成；稍后重新打开即可查看。"
PHOTO_THUMBNAIL_PLACEHOLDER = "暂无缩略图"

# ---- 照片详情 · 高清预览（2026-09-30） ----
# 用户点击【查看大图】后才异步受控解码原图；失败保留缩略图并轻提示。
PHOTO_DETAIL_VIEW_FULL = "查看大图"
PHOTO_DETAIL_HD_LOADING = "正在加载高清预览..."
PHOTO_DETAIL_HD_FAILED = "高清预览加载失败，已保留缩略图"

# ---- 识别与复核（2.9.26：页面标题与导航统一；原"数据处理中心"） ----
# 2.9.26（Owner：批次与代际上下文整理）：页面分「新建聚类」与「浏览与复核
# 结果」两区——特征数据/人员名单只决定新运行输入，聚类代际驱动结果浏览
# 与终审工作台（终审口径以代际名单快照为准）。
DATA_CENTER_TITLE = "识别与复核"
# Owner 2026-11-22（迁移主线·阶段 3）：浏览口径升级为当前代际全部簇。
DATA_CENTER_SUBTITLE = "共 {cluster_count} 个簇 · {photo_count} 张照片"
DATA_CENTER_RUN_LABEL = "聚类代际"
DATA_CENTER_RUN_NONE = "（暂无聚类代际）"
DATA_CENTER_REFRESH_BUTTON = "刷新"
DATA_CENTER_ERROR_TITLE = "识别与复核页暂时无法读取"
DATA_CENTER_ERROR_DETAIL = "读取聚类数据时出现问题，请重试。详细信息：{detail}"
DATA_CENTER_RETRY_BUTTON = "重试"
# Owner 2026-11-22（聚类与终审迁移主线·阶段 2）：聚类卡迁入本页——空态
# 改为页内引导（选择特征数据运行聚类），不再外跳人员页。
# Owner 2026-11-23 交互审计：浏览口径已升级为全部簇，文案同步。
DATA_CENTER_EMPTY_TITLE = "暂无可展示的簇"
DATA_CENTER_EMPTY_DETAIL = (
    "在「新建聚类」区选择特征数据并点击「运行人脸聚类」开始；聚类完成后这里展示"
    "该代全部簇及其指派状态（含未终审簇），可在「浏览与复核结果」区打开该代际的"
    "终审工作台完成配对终审，通过的簇可在「数据工具 · 导出数据」导出。"
)
# 人员名单下拉（阶段 2：聚类界面支持选择名单口径——全部名单或指定导入批次；
# 2.9.26 更名「人员名单范围」：仅决定新运行的名单口径）。
DATA_CENTER_ROSTER_LABEL = "人员名单范围"
# 2.9.26：记录删除入口须明确显示目标识别批次（按钮 tooltip 动态携带标签）。
DATA_CENTER_DELETE_RUN_TOOLTIP = "删除当前特征数据（{label}）的识别运行记录及其聚类代际残留；执行前弹窗确认。"
DATA_CENTER_ROSTER_ALL = "全部名单"
# 两级浏览（Owner 2026-11-04：先分组后照片；点缩略图看高清）。
DATA_CENTER_CLUSTER_NAME = "簇{ordinal:02d} {person}"
DATA_CENTER_CLUSTER_NAME_UNNAMED = "簇{ordinal:02d}"
DATA_CENTER_CLUSTER_PHOTOS = "{count} 张照片"
DATA_CENTER_BACK_BUTTON = "‹ 返回分组"
DATA_CENTER_CLUSTER_EMPTY = "该簇没有可展示的照片。"
# 分组卡状态标注（Owner 2026-11-22 阶段 3：全部簇可见 + 指派状态）。
DATA_CENTER_CARD_STATUS_CONFIRMED = "已确认"
DATA_CENTER_CARD_STATUS_AUTO_CONFIRMED = "自动确认（待终审）"
DATA_CENTER_CARD_STATUS_SUGGESTED = "已建议"
DATA_CENTER_CARD_STATUS_IGNORED = "已忽略"
DATA_CENTER_CARD_STATUS_UNKNOWN = "标记陌生人"
DATA_CENTER_CARD_STATUS_UNMATCHED = "未匹配"
# 簇导出职责并入数据工具（阶段 2）：摘要弹窗仍由窗口在导出终态呈现。
DATA_CENTER_EXPORT_SUMMARY_TITLE = "簇导出结果"
DATA_CENTER_EXPORT_SUMMARY = "簇导出完成：成功 {exported} 张，跳过 {skipped} 张，失败 {failed} 张。"
# ---- 数据工具 · 聚类数据导出（Owner 2026-11-22：代际选择＋目标文件夹） ----
CLUSTER_EXPORT_DIALOG_TITLE = "导出已审核聚类数据"
CLUSTER_EXPORT_GENERATION_LABEL = "聚类代际："
CLUSTER_EXPORT_HINT = (
    "仅导出选中代际中人工终审通过且已指派人员的簇照片；已删除人员回落簇号；"
    "照片复制，不移动原件。"
)
CLUSTER_EXPORT_TARGET_LABEL = "目标文件夹："
CLUSTER_EXPORT_TARGET_PLACEHOLDER = "请选择用于存放人员照片文件夹的目标目录…"
CLUSTER_EXPORT_SELECT_TITLE = "选择聚类数据导出目录"
CLUSTER_EXPORT_SUMMARY = "已选中 {clusters} 个终审簇 · {photos} 张照片。"
CLUSTER_EXPORT_EMPTY = "该代际暂无人工终审通过的簇。"
CLUSTER_EXPORT_NO_RUNS = "尚无聚类代际；请先在「识别与复核」完成聚类。"
CLUSTER_EXPORT_LOAD_FAILED = "读取聚类代际失败：{detail}"
CLUSTER_EXPORT_NO_PATH_TITLE = "未选择导出目录"
CLUSTER_EXPORT_NO_PATH_MESSAGE = "请选择导出目标文件夹。"

STATUS_PHOTO_LIST_EMPTY = "暂无照片——请先扫描照片文件夹"
# G-4：照片墙状态角标（PhotoThumbnailDelegate 右上角小签）。
STATUS_BADGE_PENDING = "待审核"
STATUS_BADGE_APPROVED = "已通过"
STATUS_BADGE_REJECTED = "已拒绝"
STATUS_BADGE_UNMATCHED = "未匹配"
STATUS_BADGE_ARCHIVED = "已归档"
SETTINGS_LANGUAGE_HINT = "语言切换暂未实装；此选项已禁用，不影响其他设置。"

# ---- 设置对话框（SettingsDialog） ----
SETTINGS_DIALOG_TITLE = "设置"
SETTINGS_APPEARANCE_GROUP = "外观"
SETTINGS_PATHS_GROUP = "默认目录"
SETTINGS_RECOGNITION_GROUP = "识别与性能"
SETTINGS_THEME_LABEL = "主题"
SETTINGS_LANGUAGE_LABEL = "语言"
SETTINGS_IMPORT_PATH_LABEL = "默认导入目录"
SETTINGS_EXPORT_PATH_LABEL = "默认导出目录"
SETTINGS_ARCHIVE_ROOT_LABEL = "归档根目录"
SETTINGS_SELECT_ARCHIVE_FOLDER = "选择归档根目录"
SETTINGS_THRESHOLD_LABEL = "匹配阈值"
# Owner 2026-11-24：数值阈值改为「匹配强度」三档（严格/标准/宽松）。
SETTINGS_MATCH_LEVEL_LABEL = "匹配强度"
SETTINGS_MATCH_LEVEL_STRICT = "严格（减少误配，可能漏配）"
SETTINGS_MATCH_LEVEL_STANDARD = "标准（推荐）"
SETTINGS_MATCH_LEVEL_LENIENT = "宽松（提高召回，可能误配）"
SETTINGS_MATCH_LEVEL_TOOLTIP = (
    "严格：样本证据要求更高，错配更少，但部分人会退回顺序配对；"
    "标准：当前默认；宽松：更多簇直接配给人，注意误配风险。"
)
SETTINGS_MAX_WORKERS_LABEL = "最大工作线程数"
SETTINGS_USE_SYSTEM_DEFAULT = "（使用系统默认）"
SETTINGS_BROWSE_BUTTON = "浏览…"
SETTINGS_SAVE_HINT = "目录设置下次打开选择器时生效；主题、匹配强度和线程数重启后生效。"
# Owner 2026-11-25：重启生效设置项（主题/匹配强度/线程数）的「立即/稍后重启」弹窗。
SETTINGS_RESTART_TITLE = "需要重启生效"
SETTINGS_RESTART_MESSAGE = "以下设置的修改需要重启应用才能生效：{changes}。是否立即重启？"
SETTINGS_RESTART_NOW = "立即重启"
SETTINGS_RESTART_LATER = "稍后重启"
SETTINGS_THEME_RESTART_TITLE = "主题设置已保存"
SETTINGS_THEME_RESTART_MESSAGE = "主题设置已保存，重启应用后生效。"
SETTINGS_INVALID_TITLE = "设置无效"
SETTINGS_SELECT_IMPORT_FOLDER = "选择默认导入目录"
SETTINGS_SELECT_EXPORT_FOLDER = "选择默认导出目录"
# 主题/语言选项显示映射（userData 携带契约值；值域镜像
# application.dtos.settings.VALID_THEMES / VALID_LANGUAGES——
# test_ui_translations.py 守护两者同步）。
SETTINGS_THEME_CHOICES = (
    ("跟随系统", "system"),
    ("浅色", "light"),
    ("深色", "dark"),
)
SETTINGS_LANGUAGE_CHOICES = (
    ("跟随系统", "system"),
    ("中文", "zh"),
    ("英语", "en"),
)

# ---- 导出对话框（ExportDialog） ----
EXPORT_DIALOG_TITLE = "导出数据"
EXPORT_SCOPE_GROUP = "导出范围："
EXPORT_SCOPE_ALL = "全部数据（人员、照片、匹配、归档记录）"
EXPORT_SCOPE_FILTERED = "按当前筛选结果（与照片库当前墙面一致）"
EXPORT_SCOPE_ALL_TOOLTIP = "导出完整目录。"
EXPORT_SCOPE_FILTERED_TOOLTIP = "导出打开对话框时照片库当前墙面的照片，包含特征批次筛选。"
EXPORT_NO_ACTIVE_CRITERIA_HINT = "请先在照片库设置筛选条件或选择特征批次，再启用此范围。"
EXPORT_FILTERED_SUMMARY = "当前范围：{summary}；预计导出 {count} 张照片。"
EXPORT_FORMAT_LABEL = "格式："
EXPORT_FORMAT_XLSX = "Excel (.xlsx)"
EXPORT_FORMAT_CSV = "CSV (.csv)"
EXPORT_FORMAT_HTML = "HTML (.html)"
EXPORT_OUTPUT_LABEL = "输出："
EXPORT_PATH_PLACEHOLDER = "请选择导出文件的保存位置…"
EXPORT_BROWSE_BUTTON = "浏览…"
EXPORT_SAVE_DIALOG_TITLE = "导出另存为"
EXPORT_XLSX_FILTER = "Excel 文件 (*.xlsx)"
EXPORT_CSV_FILTER = "CSV 文件 (*.csv)"
EXPORT_HTML_FILTER = "HTML 文件 (*.html)"
EXPORT_DEFAULT_FILENAME = "export.{extension}"
EXPORT_NO_PATH_TITLE = "未选择输出路径"
EXPORT_NO_PATH_MESSAGE = "请选择导出文件的保存位置。"

# ---- 归档计划预览对话框（ArchivePreviewDialog） ----
ARCHIVE_PREVIEW_TITLE = "归档计划预览"
ARCHIVE_PREVIEW_ROOT = "归档根目录："
ARCHIVE_PREVIEW_PLANNED = "计划条目："
ARCHIVE_PREVIEW_SKIPPED = "跳过："
ARCHIVE_PREVIEW_PERSON_PHOTOS = "{count} 张照片"
ARCHIVE_PREVIEW_CONFLICT_LABEL = "冲突策略："
# 显示标签 → 传给执行器的策略值（skip/overwrite/rename 为 AppSettings/CLI 契约值）。
ARCHIVE_CONFLICT_LABELS = (
    ("跳过（保留现有文件）", "skip"),
    ("覆盖同名文件", "overwrite"),
    ("自动重命名", "rename"),
)
ARCHIVE_CONFLICT_HINTS = {
    "skip": "跳过：保留目标位置现有同名文件，冲突条目本次不写入（最安全）。",
    "overwrite": "覆盖：用本次归档文件替换目标位置的同名文件，原文件内容会丢失。",
    "rename": "自动重命名：同名时保存为 x.dup-1.jpg 等新文件名，两个文件都保留。",
}
ARCHIVE_DRY_RUN_CHECK = "试运行（仅预览，不写入文件）"
ARCHIVE_EXECUTE_BUTTON = "开始归档"
ARCHIVE_DRY_RUN_BUTTON = "执行试运行"
ARCHIVE_SCOPE_LABEL = "范围："
ARCHIVE_SCOPE_SELECTED = "已选 {count} 张照片（仅归档选中项）"
ARCHIVE_SCOPE_ALL = "全部已通过照片（已归档过的不会重复归档）"
ARCHIVE_SAMPLE_HEADER = "源 → 目标示例："
ARCHIVE_SAMPLE_ROW = "{source} → {target}"
ARCHIVE_SAMPLE_TRUNCATED = "（仅显示前 {shown} 项，共 {total} 项）"

# ---- 重复照片报告对话框（DuplicateReportDialog） ----
DUPLICATE_DIALOG_TITLE = "重复照片报告"
DUPLICATE_HEADER_LABELS = ("成员 / 字段", "值")
DUPLICATE_SUMMARY_NONE = "未发现重复照片——所有内容哈希均唯一。"
DUPLICATE_SUMMARY_FOUND = (
    "发现 {group_count} 组重复照片，涉及 {photo_count} 张。"
    "可点「按建议处置」：每组保留最早注册的一张，其余移除库内登记（磁盘文件不动）。"
)
DUPLICATE_GROUP_NODE = "重复组（哈希 {hash}…）"
DUPLICATE_GROUP_PHOTOS = "{count} 张照片"

# ---- 重复检测控制器（DetectDuplicatesController） ----
DUPLICATE_FAILED_TITLE = "重复照片检测失败"
DUPLICATE_FAILED_MESSAGE = "查重时发生意外错误：\n\n{detail}"

# ---- 控制器拒绝原因（状态栏展示） ----
REFUSAL_SCAN_IN_FLIGHT = "已有扫描任务正在进行。"
REFUSAL_MATCH_IN_FLIGHT = "已有人脸识别任务正在进行。"
REFUSAL_NO_PERSONS = "尚未导入人员，请先通过「导入人员」导入人员名单。"
REFUSAL_NO_PHOTOS = "尚未登记照片，请先通过「扫描文件夹」扫描照片目录。"
REFUSAL_ALL_MATCHED = "已登记的照片均已有识别结果，无需重复运行。"

WORKSPACE_UNKNOWN = "工作区状态尚未加载。"
WORKSPACE_ALL_MATCHED = REFUSAL_ALL_MATCHED + "可前往「审核待处理」查看结果。"
WORKSPACE_MODEL_MISSING = "人脸模型未就绪；请查看模型配置说明，安装模型后重启应用。"
WORKSPACE_MODEL_UNKNOWN = "模型可用性未知；请查看模型配置说明并确认配置后重启应用。"
WORKSPACE_MODEL_HELP = (
    "请在应用配置的 MODEL_PATH 下安装 InsightFace 模型包（默认 buffalo_l），"
    "确认模型目录包含所需 ONNX 文件，然后重启应用。\n"
    "此检查仅表示模型文件已发现，不保证推理运行成功；运行时仍会校验模型。"
)
WORKSPACE_MODEL_HELP_TITLE = "模型配置说明"
WORKSPACE_MATCH_READY = "有 {count} 张照片待提取特征；再次扫描对应文件夹即可自动补齐。"
# 任务书 §3（扫描即识别）：特征随扫描自动提取；全库重分析入口移至数据工具。
WORKSPACE_FEATURES_READY = (
    "特征数据完整；如需重新识别请使用「数据工具 · 重新分析全部照片」。"
)

# ---- 人脸聚类入口与结果（D-4；2.9.26 页面分区与上下文文案） ----
REFUSAL_CLUSTER_IN_FLIGHT = "已有人脸聚类任务正在进行。"
CLUSTER_UNAVAILABLE = "人脸聚类不可用。"
# 2.9.26 分区标题与三范围说明（新建聚类区 vs 浏览与复核区）。
DATA_CENTER_SECTION_NEW = "新建聚类"
DATA_CENTER_SECTION_NEW_HINT = (
    "下方的特征数据与人员名单范围只决定**新运行**的输入：聚类按所选识别批次的"
    "特征、按所选名单口径生成配对建议（口径随代际写入快照），不影响已有代际。"
)
DATA_CENTER_SECTION_REVIEW = "浏览与复核结果"
DATA_CENTER_SECTION_REVIEW_HINT = (
    "聚类代际决定这里展示哪一代的簇与照片；「打开该代际终审工作台」按当前选中的"
    "代际打开，终审使用的名单范围以该代际的快照为准。"
)
CLUSTER_PAGE_GROUP = "新建聚类"
CLUSTER_PAGE_RUN_LABEL = "特征数据（识别批次）"
CLUSTER_PAGE_RUN_BUTTON = "运行人脸聚类"
CLUSTER_PAGE_RESULTS_BUTTON = "打开该代际终审工作台"
# Owner 2026-11-22（聚类与终审迁移主线·阶段 2）：提示语随功能迁移改写——
# 聚类用所选特征数据 + 所选人员名单口径生成配对建议；正式归属仍需人工终审。
# 2.9.26：提示移入「新建聚类」分区说明（DATA_CENTER_SECTION_NEW_HINT）。
CLUSTER_PAGE_HINT = DATA_CENTER_SECTION_NEW_HINT
CLUSTER_PAGE_RUN_ENTRY = "{created_at} · {status} · {faces} 张脸"
CLUSTER_PAGE_NO_RUNS = "尚无特征数据；请先扫描文件夹（扫描时自动提取特征）。"
CLUSTER_PAGE_NO_GENERATION = "尚无聚类代际；请先运行人脸聚类。"
# 2.9.26 代际名单范围快照（终审口径以代际快照为准，绝不静默回落全部名单）。
CLUSTER_REVIEW_SCOPE_LOCKED_ALL = "名单范围：全部名单（本代际快照）"
CLUSTER_REVIEW_SCOPE_LOCKED_BATCH = "名单范围：{label}（本代际快照）"
CLUSTER_REVIEW_SCOPE_OVERRIDE_LABEL = "名单范围（需显式选择）："
CLUSTER_REVIEW_SCOPE_OVERRIDE_PLACEHOLDER = "—— 请选择名单范围 ——"
CLUSTER_REVIEW_SCOPE_MISSING = "该代际缺少名单范围快照（旧代际生成），无法确认当时的名单口径。"
CLUSTER_REVIEW_SCOPE_INVALID = "该代际的名单范围快照无法解析（{value}）。"
CLUSTER_REVIEW_SCOPE_BATCH_GONE = "该代际快照引用的名单批次已不存在。"
CLUSTER_REVIEW_SCOPE_REQUIRE_SUFFIX = "生成建议前请显式选择名单范围（选择「全部名单」亦为显式选择）。"
CLUSTER_RESULTS_TITLE = "人脸聚类结果"
CLUSTER_RESULTS_GENERATION_LABEL = "聚类代际"
CLUSTER_RESULTS_GENERATION_ENTRY = "{created_at} · {status} · {clusters} 簇 / {members} 张脸"
# P7：代际下拉最新项（list_cluster_runs 返回 newest-first 的首位）后缀；
# 纯显示标注，单代际同样标注，零业务语义。
CLUSTER_RESULTS_GENERATION_LATEST_MARK = "（最新）"
CLUSTER_RESULTS_EMPTY = "尚无聚类代际；请先运行人脸聚类。"
CLUSTER_RESULTS_EMPTY_CLUSTERS = "该代聚类没有产生任何簇（范围内无人脸观测）。"
CLUSTER_RESULTS_CLUSTER_ENTRY = "第 {ordinal} 组 · {count} 张脸 · 首拍 {time}"
CLUSTER_RESULTS_NO_CAPTURED = "时间缺失"
CLUSTER_RESULTS_MEMBER_ENTRY = "{photo} · 脸 {index} · 检测 {det:.2f} · 证据 {conf:.2f}"
CALIBRATION_MEMBER_ENTRY_NEUTRAL = "{photo} · 脸 {index}"
CALIBRATION_PANEL_TITLE = "Ground Truth 标注"
CALIBRATION_ANNOTATOR_ID_REQUIRED = (
    "Calibration 模式需要显式标注员身份：annotator_id 不能为空或空白"
)
CALIBRATION_VERDICT_PERSON = "Person"
CALIBRATION_VERDICT_OUT_OF_ROSTER = "Out of roster"
CALIBRATION_VERDICT_UNDECIDABLE = "Undecidable"
CALIBRATION_PERSON_LABEL = "Person:"
CALIBRATION_PERSON_SEARCH = "搜索人员…"
CALIBRATION_DIFFICULTY_LABEL = "Difficulty:"
CALIBRATION_SUBMIT = "提交标注"
CALIBRATION_STATUS_NO_CLUSTER = "未选择簇。"
CALIBRATION_STATUS_UNLABELED = "未标注。"
CALIBRATION_STATUS_OWN_LATEST = "我的最新标注：{verdict} · {person} · {time}"
CALIBRATION_ERROR_NO_CLUSTER = "未选择簇。"
CALIBRATION_ERROR_NO_VERDICT = "请先选择标注类型。"
CALIBRATION_ERROR_NO_PERSON = "请选择人员。"
CALIBRATION_ERROR_NO_DIFFICULTY = "请选择难例原因。"


def calibration_verdict_label(verdict: str) -> str:
    """Map a calibration verdict to its Chinese display label."""
    return {
        VERDICT_PERSON_LABEL: "人员",
        VERDICT_OUT_OF_ROSTER_LABEL: "名单外",
        VERDICT_UNDECIDABLE_LABEL: "无法判断",
    }.get(verdict, verdict)


VERDICT_PERSON_LABEL = "person"
VERDICT_OUT_OF_ROSTER_LABEL = "out_of_roster"
VERDICT_UNDECIDABLE_LABEL = "undecidable"


def calibration_difficulty_label(reason: str) -> str:
    """Map a difficulty reason to its Chinese display label."""
    return {
        "occlusion": "遮挡",
        "profile": "侧脸",
        "too_small": "人脸过小",
        "blur": "模糊",
        "lighting": "光照异常",
        "compression": "重度压缩",
        "other": "其他",
    }.get(reason, reason)

# ---- 人物配对工作台（Stage E） ----
PAIRING_WORKBENCH_TITLE = "人物配对工作台"
PAIRING_WORKBENCH_HINT = (
    "为聚类组指派人员：建议仅作参考（建议状态=待确认），人工确认后才写入"
    "正式归属并沉淀人脸样本；「自动确认」为机器按位置规则生成的待人工终审"
    "记录，人工终审确认后才沉淀样本并可归档；拒绝/改派不影响原始聚类数据。"
)
PAIRING_WORKBENCH_GENERATION_LABEL = "聚类代际"
PAIRING_WORKBENCH_GENERATION_ENTRY = "{created_at} · {status} · {clusters} 簇"
PAIRING_WORKBENCH_GENERATE_BUTTON = "生成建议"
PAIRING_WORKBENCH_CLUSTER_ENTRY = "第 {ordinal} 组 · {count} 张脸 · {assignment}"
PAIRING_WORKBENCH_ASSIGNMENT_LABEL = {
    "suggested": "待确认（{source} · {score}）",
    "auto_confirmed": "自动确认（待人工终审）：{person}",
    "confirmed": "已确认：{person}",
    "rejected": "已拒绝：{person}",
    "unassigned": "未指派",
}
PAIRING_WORKBENCH_SOURCE_LABELS = {
    "ordered_suggestion": "顺序建议",
    "sample_match": "样本匹配",
    "ordered_auto_confirm": "位置自动确认",
    "manual": "人工指派",
}
PAIRING_WORKBENCH_MEMBER_LABEL = "人员"
PAIRING_WORKBENCH_CONFIRM_BUTTON = "确认建议"
PAIRING_WORKBENCH_REJECT_BUTTON = "拒绝建议"
PAIRING_WORKBENCH_NO_CLUSTERS = "该代没有可指派的簇。"
PAIRING_WORKBENCH_NO_ASSIGNMENT_HINT = "尚未生成建议；可点击「生成建议」或直接指派人员。"
PAIRING_WORKBENCH_NO_ROSTER = "人员名单为空；请先导入人员。"
PAIRING_WORKBENCH_SUGGESTED_DONE = (
    "已生成 {suggestions} 条建议（样本匹配 {sample_matched} · 顺序配对 {ordered}）"
)
PAIRING_WORKBENCH_FINAL_CONFIRMED = "已人工终审确认：{person}"
PAIRING_WORKBENCH_CONFIRMED = "已确认归属：{person}"
PAIRING_WORKBENCH_AUTO_CONFIRM_DONE = "位置自动确认 {auto_confirmed} 项（待人工终审）"

# ---- 聚类完成后自动生成建议（任务书阶段 B / D3=A3） ----
CLUSTER_AUTO_SUGGEST_DONE = "已按名单顺序自动生成建议"
CLUSTER_AUTO_SUGGEST_SKIPPED_ROSTER = "名单为空，未生成建议；导入名单后可点击「生成建议」。"
# Owner 2026-11-22：聚类界面可选人员名单（导入批次）——批次侧空名单的跳过文案。
CLUSTER_AUTO_SUGGEST_SKIPPED_BATCH_ROSTER = (
    "所选名单批次为空，未生成建议；向该批次导入名单后可点击「生成建议」。"
)
CLUSTER_AUTO_SUGGEST_FAILED = "自动生成建议失败：{detail}"

# ---- 详图内嵌导航（任务书阶段 C / D4=B1） ----
CLUSTER_DETAIL_NAV_PREVIOUS = "上一张（←）"
CLUSTER_DETAIL_NAV_NEXT = "下一张（→）"
CLUSTER_DETAIL_NAV_POSITION = "第 {index} / {total} 张"
PAIRING_WORKBENCH_AUTO_CONFIRM_BLOCKED = "位置自动确认未执行（{reason}）"
PAIRING_WORKBENCH_AUTO_CONFIRM_BLOCKED_REASONS = {
    "COUNT_MISMATCH": "簇与人员数量不一致",
    "EMPTY_INPUT": "无剩余可配对对象",
    "MISSING_CAPTURE_TIME": "存在缺少拍摄时间的簇",
    "REJECTED_POSITIONAL_PAIR": "存在被拒绝的位置对",
}
PAIRING_WORKBENCH_REJECTED = "已拒绝该建议"
PAIRING_WORKBENCH_ASSIGNED = "已人工指派：{person}"
PAIRING_WORKBENCH_UNASSIGNED = "已解除映射"
PAIRING_WORKBENCH_STATE_SET = "已标记为 {state}"
PAIRING_WORKBENCH_OP_FAILED_TITLE = "配对操作失败"

# ---- 聚类结果 + 配对整合界面（界面优化 §5/§3.3） ----
CLUSTER_PAIRING_HINT = (
    "左侧选择聚类组：确认/拒绝作用于「当前簇 × 目标人员」的配对关系；"
    "在照片区多选后可忽略/恢复照片（按代际作用，不影响其他组）。"
)
# F-CLU-1（阶段 4 文案澄清，仅表达层）：按钮作用于「当前所选聚类代际」，
# 产出为簇-人员配对建议（已确认样本匹配优先→名单顺序一对一→自动确认
# 准入），幂等且不覆盖既有决策；触发行为与产出语义不变。
CLUSTER_PAIRING_GENERATE_BUTTON = "按名单顺序生成配对建议"
# ---- 照片库 · 指定人员归档（追加轮 29，Owner） ----
MANUAL_ATTRIBUTION_DIALOG_TITLE = "指定人员归档"
MANUAL_ATTRIBUTION_PREVIEW = "共 {total} 张选中照片，其中 {eligible} 张可指定归档（单人脸且未匹配）。"
MANUAL_ATTRIBUTION_BLOCKED = (
    "以下照片不满足条件，将被跳过：\n{reasons}"
)
MANUAL_ATTRIBUTION_PERSON_LABEL = "人员姓名："
MANUAL_ATTRIBUTION_PERSON_PLACEHOLDER = (
    "输入人员姓名（并入已导入批次时，输入部分姓名自动匹配）"
)
MANUAL_ATTRIBUTION_BATCH_LABEL = "批次："
MANUAL_ATTRIBUTION_NEW_BATCH = "新建批次"
MANUAL_ATTRIBUTION_NEW_BATCH_PLACEHOLDER = "输入新批次名称（如：2026 年春游）"
MANUAL_ATTRIBUTION_EXISTING_BATCH = "并入已导入批次（同名人员将复用）"
MANUAL_ATTRIBUTION_EXECUTE_BUTTON = "归档到该人员"
MANUAL_ATTRIBUTION_WALL_TOOLTIP = (
    "指定人员归档——只支持只有一张人脸且未匹配的照片；"
    "多张人脸的照片无法关联人员，将被跳过"
)
MANUAL_ATTRIBUTION_WALL_BLOCKED = (
    "选中照片不符合指定归档条件（{reason}）——"
    "请只选择只有一张人脸且未匹配的照片"
)
MANUAL_ATTRIBUTION_DONE = (
    "已归档 {assigned}/{total} 张照片到「{person}」（批次：{batch}）。"
)
MANUAL_ATTRIBUTION_FAILED = (
    "以下照片未能归档：\n{reasons}"
)

CLUSTER_PAIRING_ORDER_HINT = (
    "为当前所选聚类代际生成簇与人员的配对建议：先按已确认人脸样本相似度"
    "匹配，其余组按当前名单顺序一对一建议；满足自动确认条件的位置配对会"
    "整批标记为「自动确认」（待人工终审）。已生成待确认建议或已确认配对"
    "的组不会重复生成，既有待确认建议与已确认配对不受影响。调整名单顺序"
    "后请重新点击本按钮以应用新顺序。追加轮 28：人员页选定了具体来源批次"
    "时，建议只匹配该批次的人员；「全部批次」视图匹配全库名单。"
)
CLUSTER_PAIRING_PERSON_LABEL = "目标人员"
CLUSTER_PAIRING_CONFIRM_BUTTON = "确认"
CLUSTER_PAIRING_REJECT_BUTTON = "拒绝"
CLUSTER_PAIRING_IGNORE_BUTTON = "忽略所选照片"
CLUSTER_PAIRING_RESTORE_BUTTON = "恢复所选照片"
CLUSTER_PAIRING_NO_TARGET = "请先选择目标人员。"
CLUSTER_PAIRING_NO_SELECTION = "请先在左侧选择聚类组。"
CLUSTER_PAIRING_NO_PERSONS = "名单为空，无法生成建议——请先在「人员与分组」页导入人员名单。"
CLUSTER_PAIRING_NO_GENERATION = "当前识别运行还没有聚类代际，请先运行人脸聚类。"
CLUSTER_PAIRING_MEMBER_ENTRY = "{photo} · 脸{index}/{faces} · {outcome}{ignored}"
CLUSTER_PAIRING_IGNORED_MARK = "（已忽略）"
CLUSTER_PAIRING_DETAIL_BUTTON = "查看大图"
CLUSTER_PAIRING_DETAIL_PREV = "上一张"
CLUSTER_PAIRING_DETAIL_NEXT = "下一张"
# P6：详图目标照片在当前结果快照中构建失败时的可见反馈（不静默、不推进索引）。
CLUSTER_DETAIL_PHOTO_MISSING = "该照片已不在当前结果中，无法查看；请刷新后重试。"
CLUSTER_PAIRING_PHOTOS_LABEL = "组内照片（可多选后忽略/恢复；双击查看大图）："
CLUSTER_PAIRING_DECISIONS_LABEL = "当前有效决策涉及人物数：{count}（按决策记录统计，非识别算法人数）"
# 落点 3（taskbook-5 §5）：配对状态徽章行前缀（非破坏性新增键；状态文字在徽章内）。
CLUSTER_PAIRING_DECISION_STATUS_LABEL = "配对状态："
CLUSTER_PAIRING_RUN_STATUS = (
    "本 run 照片处理：共 {total} · 有脸 {faces} · 0 脸 {no_face} · "
    "不可读 {unreadable} · 出错 {error} · 未处理 {not_processed} · 未知 {unknown}"
)
RUN_PHOTO_OUTCOME_LABELS = {
    "faces": "已分析",
    "no_face": "0 张脸",
    "unreadable": "不可读",
    "error": "处理出错",
    "not_processed": "尚未处理",
    None: "处理状态未知（历史 run）",
}
CLUSTER_PAIRING_BATCH_DONE = "成功 {succeeded} · 跳过 {skipped} · 失败 {failed}"
CLUSTER_PAIRING_BATCH_DETAIL = "{details}"
CLUSTER_PAIRING_UNMATCHED = "未匹配"
CLUSTER_PAIRING_CONFIRM_PLAN_TITLE = "批量操作确认"
CLUSTER_PAIRING_CONFIRM_PLAN_DETAIL_HINT = "展开详细信息可逐项核对执行与跳过计划。"
CLUSTER_PAIRING_IGNORE_SCOPE = (
    "将忽略 {count} 张照片（仅当前聚类代际）：\n"
    "· 这些照片在本代际内将不再参与后续建议生成；\n"
    "· 其既有照片归属投影将同步撤销（其他照片与其他代际不受影响）；\n"
    "· 恢复后可重新参与后续归类，但此前撤销的投影不会自动恢复。"
)
CLUSTER_PAIRING_RESTORE_SCOPE = (
    "将恢复 {count} 张照片的参与资格（仅当前聚类代际）。\n"
    "此前因忽略而撤销的照片归属投影不会自动恢复；"
    "后续归属通过现有确认流程重新建立。"
)
CLUSTER_PAIRING_CONFIRMED_SKIP = "已确认给该人员"
PAIRING_WORKBENCH_REJECT_IMPACT_NOTE = (
    "注意：拒绝后重新生成建议时，该配对将被排除；若剩余簇与剩余人员"
    "数量一致且存在被拒绝的位置对，整批自动确认将不执行（回退为建议），"
    "其余位置对可能按剩余人员顺延换人。"
)
CLUSTER_PAIRING_REJECT_NO_PAIR = "该簇没有此人待确认/自动确认的建议行"
CLUSTER_PAIRING_REJECT_CONFIRMED = "已确认的配对无法拒绝"
CLUSTER_ENTRY_PHOTOS = "第 {ordinal} 组 · {person} · {photos} 照片/{faces} 脸"

CLUSTER_RUN_STATUS_LABELS = {
    "created": "已创建",
    "running": "运行中",
    "completed": "已完成",
    "failed": "已失败",
    "cancelled": "已取消",
}
STATUS_CLUSTER_SUMMARY = "{clusters} 簇 · {members} 张脸 · 排除 {excluded} 张观测"


def cluster_run_status_label(status: str) -> str:
    """Map a FaceClusterRun status to its user-visible label (fallback: raw)."""
    return CLUSTER_RUN_STATUS_LABELS.get(status, status)


IMPORT_BATCH_STATUS_LABELS = {
    "draft": "草稿",
    "confirmed": "已确认",
    "cancelled": "已取消",
}


def import_batch_status_label(status: str) -> str:
    """Map an import batch status to its user-visible label (fallback: raw)."""
    return IMPORT_BATCH_STATUS_LABELS.get(status, status)


FILTER_TOOLTIP_CURRENT = "当前：{value}"


def filter_axis_tooltip(base: str, value: str) -> str:
    """筛选控件悬停提示（2.9.29 空间适配）：说明＋当前完整选项.

    侧栏宽度恒定时，长批次/人员名在闭合框内被裁切——悬停提示补全量。
    ``value`` 为空（如无选中）时仅返回基础说明。
    """
    if not value:
        return base
    return f"{base}\n{FILTER_TOOLTIP_CURRENT.format(value=value)}"


def import_batch_entry_label(
    file_name: str,
    created_at: datetime | None,
    status: str,
    person_count: int,
) -> str:
    """Build the source-batch selector label（批次级删除 D10）.

    库中可能存在**同名**的多个导入批次（如反复导入同一份名单），只显示
    "文件名（人数）"无法区分——标签必须带上创建时间与状态，否则删除入口
    会出现误删风险。
    """
    created = (
        created_at.strftime("%Y-%m-%d %H:%M") if created_at is not None else "—"
    )
    return (
        f"{file_name} · {created} · {import_batch_status_label(status)}"
        f"（{person_count} 人）"
    )


# ---- 识别范围选择对话框（阶段 C Commit 3；主链已退役，仅维护路径留存） ----
RECOGNITION_SCOPE_DIALOG_TITLE = "识别范围选择"
RECOGNITION_SCOPE_OK_BUTTON = "确定"
RECOGNITION_SCOPE_PHOTO_GROUP = "照片选择范围"
RECOGNITION_SCOPE_RANGE_GROUP = "人脸数量范围"
RECOGNITION_SCOPE_ALL_PHOTOS = "全部照片"
RECOGNITION_SCOPE_SELECTED_PHOTOS = "仅选中照片（{count} 张）"
RECOGNITION_SCOPE_RETRY_PHOTOS = "仅重试上次失败的照片（{count} 张）"
RECOGNITION_SCOPE_EXPORT_FAILURES = "导出上次失败清单"
RECOGNITION_SCOPE_NO_FAILURES = "上次识别运行没有可重试的失败照片。"
RECOGNITION_FAILURE_EXPORT_TITLE = "导出失败清单"
RECOGNITION_FAILURE_EXPORT_DONE = "已导出 {count} 条失败记录到：{path}"
RECOGNITION_SCOPE_RANGE_HINT = (
    "只对检出人脸数落在选中范围的照片给出识别归属；范围外照片仍会保存全部人脸检测记录。"
)
RECOGNITION_SCOPE_AT_LEAST_ONE = "请至少选择一个人脸数量范围。"

# ---- 聚类范围选择对话框（任务书 §3 A3/D2） ----
CLUSTER_RANGE_DIALOG_TITLE = "聚类范围选择"
CLUSTER_RANGE_OK_BUTTON = "开始聚类"
CLUSTER_RANGE_GROUP = "人脸数量范围"
CLUSTER_RANGE_HINT = (
    "只有检出人脸数落在选中范围的照片参与聚类；范围外人脸仍保留检测记录。"
    "默认 [1]（单脸照片），与名单顺序配对口径一致。"
)
CLUSTER_RANGE_AT_LEAST_ONE = "请至少选择一个人脸数量范围。"

# ---- 数据工具 · 重新分析全部照片（任务书 D1 维护入口） ----
ACTION_REANALYZE_ALL = "重新分析全部照片"
REANALYZE_ALL_CONFIRM = (
    "将对库内全部照片重新执行人脸检测与特征提取，生成新的识别运行"
    "（历史运行与聚类结果保留）。耗时随照片数线性增长，继续？"
)
REANALYZE_ALL_NONE = "照片库为空，无需重新分析。"

# ---- 扫描即识别组合任务反馈（任务书 §3 A1） ----
SCAN_ANALYZE_SUMMARY = "登记 {registered} · 更新 {updated} · 跳过 {skipped} · 提取特征 {analyzed} 张"
SCAN_ANALYZE_MODEL_SKIPPED = "模型未就绪，本次仅登记未提取特征；安装模型后再次扫描将自动补齐。"
SCAN_ANALYZE_NOTHING_PENDING = "无待提取特征的照片（增量集为空）。"
SCAN_ANALYZE_CANCELLED_NOTE = "特征提取已在取消请求后跳过。"

WORKSPACE_ROOT_UNAVAILABLE = "归档根目录未配置或不可用；请前往「设置」选择可写目录。"
# Owner 2026-11-22（聚类与终审迁移主线·阶段 2）：终审动作所在页改为数据处理中心。
WORKSPACE_ARCHIVE_EMPTY = "暂无可归档照片；请在「识别与复核」完成配对终审。已归档照片不会重复归档。"
# Owner 2026-11-23 交互审计：无待终审且无可归档时不再给「完成终审」空指引。
WORKSPACE_NOTHING_PENDING = "当前没有待处理任务。"
WORKSPACE_ARCHIVE_READY = "有 {count} 张照片可归档；选中照片时仅归档选区。"
# 2.9.23：照片库页通用「下一步」按钮退役（全局唯一下一步入口＝工作台 CTA），
# WORKSPACE_NEXT_* 按钮标签表随之撤除。
# 概览页审核步骤卡空态文案（步骤语义保留：数据口径不变）。
REVIEW_EMPTY = "暂无待审核结果。扫描照片时会对单脸照片自动生成识别记录；已完成审核的结果不会在此重复显示。"
WORKSPACE_CANCEL_IDLE = "当前没有可取消的活动任务。"
WORKSPACE_CANCEL_READY = "请求取消当前任务；已完成的结果会保留。"

# ── 批量终审后台任务（Owner 2026-10-31 卡顿修复·A）────────────────────────
TASK_LABELS["pairing_batch"] = "批量终审"
CLUSTER_PAIRING_BATCH_BUSY = "已有批量终审在执行，请稍候。"
CLUSTER_PAIRING_BATCH_RUNNING = "批量终审进行中…"
CLUSTER_PAIRING_CLOSE_BLOCKED = "批量终审进行中，完成后本窗口才会关闭。"
CLUSTER_PAIRING_BATCH_PROGRESS = "批量终审 {current}/{total}：{message}"
CLUSTER_PAIRING_BATCH_FAILED = "批量终审失败"
CLUSTER_PAIRING_BATCH_CANCELLED = "批量终审已取消。"

# ── 批量通过（Owner 2026-10-31：组级人工终审，多选簇→预演→确认）──────────
CLUSTER_PAIRING_BATCH_PASS_BUTTON = "批量通过"
# Owner 2026-10-31 防呆：已确认组的确认键形态（禁用）。
CLUSTER_PAIRING_CONFIRMED_BUTTON = "已确认"
# 追加轮 27（Owner 实机）：多选时确认键禁用——批量处理只走「批量通过」
# （多选+确认会把整选区标到最后一个目标人员名下，历史批量语义已由批量通过承担）。
CLUSTER_PAIRING_MULTI_SELECT_HINT = "已多选：批量处理请使用「批量通过」"
CLUSTER_PAIRING_PASS_SKIP_CONFIRMED = "已确认，无需重复"
CLUSTER_PAIRING_PASS_SKIP_UNASSIGNED = "未指派人员，无法直接通过"

# ---- 照片详情 · 忽略/恢复（Owner 2026-10-31；聚类结果对话框注入后可见）----
CLUSTER_DETAIL_IGNORE_BUTTON = "忽略此照片"
CLUSTER_DETAIL_RESTORE_BUTTON = "恢复此照片"
CLUSTER_DETAIL_IGNORE_TIP = "把当前照片移出本代际的聚类与配对（撤销既有投影）"
CLUSTER_DETAIL_RESTORE_TIP = "恢复当前照片的聚类与配对参与资格（不回溯投影）"
CLUSTER_DETAIL_IGNORE_DONE = "已{verb}该照片。"
CLUSTER_DETAIL_IGNORE_SKIPPED = "未变更：{reason}"
CLUSTER_DETAIL_IGNORE_FAILED = "操作失败：{reason}"

# ---- 主窗口 · 导航（Batch 3 信息架构；2.9.22 主导航栏改版：五页面入口 +
#      底部独立设置按钮，名称贴近用户任务）----
NAV_WORKBENCH = "工作台"          # 概览页的导航名
NAV_PHOTO_LIBRARY = "照片库"
NAV_PEOPLE_ROSTER = "人员名单"    # 人员与分组页的导航名
NAV_RECOGNITION_REVIEW = "识别与复核"  # 数据处理中心的导航名
NAV_DATA_TOOLS = "数据工具"
NAV_SETTINGS = "设置"
NAV_BRAND = "PhotoArchiver"       # 侧栏品牌区产品名
NAV_DATA_TOOLS_HINT = "维护操作：导出数据、检测重复照片、删除人员等低频操作集中于此。"
# 参考图基线（Owner 2026-10-30 派生）：维护操作卡网格的页头标题与逐卡描述。
NAV_DATA_TOOLS_TITLE = "数据工具"
DATA_TOOLS_GENERAL_GROUP = "导出与检查"
DATA_TOOLS_MAINTENANCE_GROUP = "维护操作"
DATA_TOOLS_MAINTENANCE_WARNING = "维护操作会重新分析数据或删除人员关系，执行前请核对影响范围。"
DATA_TOOLS_EXPORT_DESC = "选择聚类代际，导出人工终审通过且已指派人员的照片文件夹。"
DATA_TOOLS_DUPLICATES_DESC = "扫描整库找出内容重复的照片并生成报告，可按报告清理。"
DATA_TOOLS_REANALYZE_DESC = "对全部照片重新运行登记、特征提取与识别（耗时任务，慎用）。"
DATA_TOOLS_DELETE_PERSON_DESC = "删除人员及其归属关系，涉及归档数据，不可逆，需逐项确认。"
DATA_TOOLS_CARD_TOOLTIP = "{description}\n{tooltip}"

# ---- 主窗口 · 工作台（2.9.23 升级为可操作任务首页：CTA 唯一入口） ----
OVERVIEW_TITLE = "归档工作台"
# 欢迎横幅文案（severity=info Banner）：说明本页是当前工作区的任务首页。
OVERVIEW_WELCOME = "这里是当前工作区的任务首页：查看各步骤进度，并从推荐的下一步操作开始。"
# 下一步操作卡（呈现模型驱动：按钮＝实际动作文案，说明行＝推荐原因）。
OVERVIEW_NEXT_CAPTION = "下一步"
OVERVIEW_STATUS_CAPTION = "工作区状态"
OVERVIEW_STEP_IMPORT = "导入人员"
OVERVIEW_STEP_SCAN = "扫描照片"
# 任务书 §3：识别并入扫描（特征提取），步骤名如实反映。
OVERVIEW_STEP_FEATURES = "人脸识别（扫描时自动）"
OVERVIEW_STEP_REVIEW = "人工审核"
OVERVIEW_STEP_ARCHIVE = "安全归档"
# 步骤状态徽章（符号＋文字，非仅色，§10-7；三分＝已完成/待办/暂无任务）。
OVERVIEW_STEP_DONE_MARK = "✓"
OVERVIEW_STEP_TODO_MARK = "○"
OVERVIEW_STEP_NONE_MARK = "–"
OVERVIEW_STEP_DONE = "已完成"
OVERVIEW_STEP_TODO = "待办"
OVERVIEW_STEP_NONE = "暂无"
OVERVIEW_STEP_IMPORT_TODO = "先导入人员名单，识别结果才能归属到人。"
OVERVIEW_STEP_IMPORT_DONE = "人员名单已导入，识别结果可归属到人。"
OVERVIEW_STEP_SCAN_TODO = "扫描照片目录：登记入库并自动提取人脸特征。"
OVERVIEW_STEP_SCAN_DONE = "照片已登记入库；扫描时自动提取人脸特征。"
# 「暂无」与「已完成」严格区分：待复核/可归档为 0 不代表流程完成（可能
# 尚无识别结果，也可能均已处理完），文案如实呈现两种可能。
OVERVIEW_STEP_REVIEW_NONE = "暂无待复核项：可能尚无识别结果，或结果均已处理完毕。"
OVERVIEW_STEP_ARCHIVE_NONE = "暂无可归档照片：批准的识别结果会出现在这里。"
OVERVIEW_STEP_ARCHIVE_NOTE = "批准的识别结果将按拍摄时间归档到本地归档根目录。"
OVERVIEW_PRIVACY_NOTE = (
    "所有照片与识别数据均保存在本机：处理全程离线完成，无需账号，不会自动上传任何文件。"
)
# 主 CTA 文案＝实际动作；页面跳转类入口用「前往+目标页」导航文案，
# 不暗示点击即完成（「前往审核」曾误导为可一键完成审核，已纠偏）。
OVERVIEW_PRIMARY_ARCHIVE = "开始归档"
OVERVIEW_PRIMARY_REVIEW = "前往识别与复核"
OVERVIEW_PRIMARY_IMPORT = "导入人员"
OVERVIEW_PRIMARY_SCAN = "扫描照片"
OVERVIEW_PRIMARY_SETTINGS = "打开归档设置"
OVERVIEW_PRIMARY_MODEL = "查看模型说明"
OVERVIEW_PRIMARY_BUSY = "{label}正在进行，请等待当前任务结束后再开始新操作。"
OVERVIEW_STATUS_NONE = "工作区状态尚未加载。"
# 工作区状态区（五项现有快照字段；不新增人员/照片总数查询）。
OVERVIEW_STATUS_LABEL_PERSONS = "人员名单"
OVERVIEW_STATUS_LABEL_PHOTOS = "照片库"
OVERVIEW_STATUS_LABEL_FEATURES = "待补特征"
OVERVIEW_STATUS_LABEL_REVIEW = "待复核"
OVERVIEW_STATUS_LABEL_ARCHIVE = "可归档"
OVERVIEW_STATUS_PERSONS_OK = "已导入"
OVERVIEW_STATUS_PERSONS_NONE = "未导入"
OVERVIEW_STATUS_PHOTOS_OK = "已有照片"
OVERVIEW_STATUS_PHOTOS_NONE = "库中无照片"
OVERVIEW_STATUS_FEATURES_READY = "已齐"
OVERVIEW_STATUS_COUNT_PHOTOS = "{count} 张"
OVERVIEW_STATUS_COUNT_ITEMS = "{count} 项"
OVERVIEW_STATUS_NONE_VALUE = "暂无"


# ---- 照片登记删除（Phase E E-4，ADR-034 D1/D3） ----
ACTION_DELETE_PHOTOS = "删除登记"
DELETE_PHOTOS_NO_SELECTION_TITLE = "未选择照片"
DELETE_PHOTOS_NO_SELECTION = (
    "请先在照片列表中选择要移除登记的照片（可按住 Ctrl 或 Shift 多选）。"
)
DELETE_PHOTOS_TITLE = "确认移除照片登记"
DELETE_PHOTOS_CONFIRM = (
    "将从库中移除 {photo_count} 张照片的登记；其 {recognition_count} 条识别结果与 "
    "{archive_count} 条归档记录将一并移除。\n\n仅从库中移除登记，不会删除磁盘上的任何文件。"
)
DELETE_PHOTOS_MISSING_NOTE = "另有 {missing_count} 个所选项目不在库中，将自动跳过。"
DELETE_PHOTOS_CONFIRM_BUTTON = "移除登记"
DELETE_PHOTOS_IRREVERSIBLE = "该操作会从数据库移除登记，界面内没有撤销操作。"
DELETE_PHOTOS_DONE_TITLE = "删除登记"
DELETE_PHOTOS_DONE = (
    "已移除 {removed} 张照片登记（级联移除识别 {recognition_cascade} 条、归档 {archive_cascade} 条）。"
)

# ---- 人员删除（Phase E E-4，ADR-034 D2/D3） ----
ACTION_DELETE_PERSON = "删除人员"
PERSON_DELETE_DIALOG_TITLE = "删除人员"
PERSON_DELETE_SELECTOR_LABEL = "选择要删除的人员："
PERSON_DELETE_CONFIRM = (
    "将从库中移除人员「{name}」：\n"
    "· {assignment_count} 条身份决策历史（含人工终审记录与排序快照）将一并级联删除；\n"
    "· {sample_count} 条人脸样本（多样本库）将一并级联删除；\n"
    "· {embedding_count} 条人脸嵌入将一并删除；\n"
    "· {recognition_count} 条识别结果将保留但归属置空（显示为未知人员）。\n\n"
    "该人员的全部照片与磁盘文件均保留，不会删除任何文件。"
)
PERSON_DELETE_BUTTON = "删除该人员"
PERSON_DELETE_EMPTY = "库中暂无人员——请先通过「导入人员」导入人员名单。"
PERSON_DELETE_DONE = (
    "已移除人员「{name}」（删除决策历史 {assignment_cascade} 条、样本 {sample_cascade} 条、"
    "嵌入 {embedding_cascade} 条、识别归属置空 {recognition_orphaned} 条）。"
)

# ---- 按批次删除人员 / 清空全部人员（界面优化 §4.3；2.9.27 收纳进
#      「名单管理」菜单，不再以常驻红色按钮平铺） ----
BATCH_DELETE_DIALOG_TITLE = "按导入批次删除人员"
BATCH_DELETE_SELECTOR_LABEL = "选择要删除的导入批次："
BATCH_DELETE_MEMBERS_LABEL = "该批次当前归属人员（基于执行时点的批次归属）："
BATCH_DELETE_IMPACT = (
    "将删除 {person_count} 名人员：{names}\n\n"
    "· {assignment_count} 条身份决策历史（含人工终审记录与排序快照）将按外键级联删除；\n"
    "· {sample_count} 条人脸样本（多样本库）将按外键级联删除；\n"
    "· {embedding_count} 条人脸嵌入将一并删除；\n"
    "· {recognition_count} 条识别结果将保留但归属置空（不再进入归档）；\n"
    "· 校准标注与 Ground Truth 的人员归属将置空（标注内容保留）；\n"
    "· 照片文件、识别运行、聚类结果与成员关系全部保留。\n\n"
    "注意：被合并或迁移的人员可能已归属于其他批次——本操作只删除当前"
    "归属该批次的人员。"
)
BATCH_DELETE_EMPTY = "该批次当前没有归属人员。"
BATCH_DELETE_EMPTY_RECORD_HINT = (
    BATCH_DELETE_EMPTY
    + "残留的批次记录仍在列表中——勾选「同时删除该批次记录和导入草稿」"
    "即可删除该记录。"
)
BATCH_DELETE_CLEANUP_CHECKBOX = "同时删除该批次记录和导入草稿"
BATCH_DELETE_CLEANUP_WARNING = (
    "勾选后：该批次记录与全部 {draft_row_count} 条导入草稿（含原始导入轨迹）"
    "将一并删除，且不可恢复。"
)
BATCH_DELETE_DONE = (
    "已删除批次「{batch}」人员 {removed} 名（决策历史 {assignment_cascade} 条、"
    "样本 {sample_cascade} 条、嵌入 {embedding_cascade} 条、"
    "识别归属置空 {recognition_orphaned} 条）。"
)
BATCH_DELETE_DONE_CLEANUP = BATCH_DELETE_DONE + " 批次记录与 {draft_rows_deleted} 条导入草稿已删除。"
CLEAR_ALL_DIALOG_TITLE = "清空所有人员"
CLEAR_ALL_IMPACT = (
    "将删除库中全部 {person_count} 名人员：\n{names}\n\n"
    "· 全部 {assignment_count} 条身份决策历史（含人工终审记录）将按外键级联删除；\n"
    "· 全部 {sample_count} 条人脸样本（多样本库）将按外键级联删除；\n"
    "· {embedding_count} 条人脸嵌入将一并删除；\n"
    "· {recognition_count} 条识别结果将保留但归属置空；\n"
    "· 照片文件、识别运行、聚类结果与成员关系全部保留。"
)
CLEAR_ALL_CONFIRM_CHECKBOX = "我已了解将删除全部人员及其身份决策历史，且不可恢复"
CLEAR_ALL_DONE = (
    "已清空全部人员（删除 {removed} 名、决策历史 {assignment_cascade} 条、"
    "样本 {sample_cascade} 条、嵌入 {embedding_cascade} 条、"
    "识别归属置空 {recognition_orphaned} 条）。"
)

# ---- 人员多选删除（界面优化 P11，D5-A 最小版：仅「删除所选」，多选禁拖拽） ----
PEOPLE_PAGE_MULTI_DELETE_TITLE = "删除所选人员"
PEOPLE_PAGE_MULTI_DELETE_BUTTON = "删除所选人员"
PEOPLE_PAGE_MULTI_DELETE_IMPACT = (
    "将删除 {person_count} 名人员：{names}\n\n"
    "· {assignment_count} 条身份决策历史（含人工终审记录与排序快照）将按外键级联删除；\n"
    "· {sample_count} 条人脸样本（多样本库）将按外键级联删除；\n"
    "· {embedding_count} 条人脸嵌入将一并删除；\n"
    "· {recognition_count} 条识别结果将保留但归属置空（不再进入归档）。\n\n"
    "全部照片与磁盘文件均保留，不会删除任何文件。"
)
PEOPLE_PAGE_MULTI_DELETE_MISSING = "另有 {missing_count} 个所选人员不在库中，将自动跳过。"
PEOPLE_PAGE_MULTI_DELETE_DONE = (
    "已删除 {removed} 名人员（决策历史 {assignment_cascade} 条、样本 {sample_cascade} 条、"
    "嵌入 {embedding_cascade} 条、识别归属置空 {recognition_orphaned} 条）。"
)

# ---- 删除失败提示（照片/人员共用） ----
DELETE_FAILED_TITLE = "删除失败"
DELETE_FAILED_MESSAGE = "删除操作时发生意外错误：\n\n{detail}"

# ---- 按识别运行删除（批次删除功能 D1~D7） ----
# "批次"锚点 = 识别运行（recognition_runs）——与名单导入批次（import_batches）
# 是两套互不相连的实体，文案必须让用户分清。
PEOPLE_PAGE_DELETE_RUN_PEOPLE_BUTTON = "删除该运行名单…"
PEOPLE_PAGE_DELETE_RUN_PHOTOS_BUTTON = "删除该运行照片…"
RUN_DELETE_PEOPLE_DIALOG_TITLE = "删除该识别运行的名单及记录"
RUN_DELETE_PHOTOS_DIALOG_TITLE = "删除该识别运行的照片及记录"
RUN_DELETE_RUN_LABEL = "识别运行：{run}"
RUN_DELETE_EMPTY = "该识别运行没有任何可删除的对象。"
RUN_DELETE_NO_SNAPSHOT = (
    "该识别运行没有照片快照记录（输入快照自阶段 C 起才写入），"
    "无法按批次删除照片。"
)
RUN_DELETE_PEOPLE_MODE_GROUP = "处理方式"
RUN_DELETE_PEOPLE_MODE_DELETE = "删除该运行指向的人员及其记录（默认）"
RUN_DELETE_PEOPLE_MODE_UNASSIGN = "仅解除该运行的匹配关系，保留人员"
RUN_DELETE_PEOPLE_IMPACT_DELETE = (
    "该运行涉及 {person_count} 名人员：{names}\n\n"
    "· {assignment_count} 条身份决策历史（含人工终审记录与排序快照，跨所有代际）"
    "将按外键级联删除；\n"
    "· {sample_count} 条人脸样本（多样本库）将按外键级联删除；\n"
    "· {embedding_count} 条人脸嵌入将一并删除；\n"
    "· {recognition_count} 条识别结果将保留但归属置空；\n"
    "· {archive_count} 条归档记录将保留但归属置空（归档文件仍在磁盘上）；\n"
    "· {ground_truth_count} 条 Ground Truth 裁定将保留但人员指向置空。\n\n"
    "照片、识别运行与聚类结果全部保留，磁盘文件一律不动。"
)
RUN_DELETE_PEOPLE_IMPACT_UNASSIGN = (
    "将解除该运行 {cluster_count} 个簇上的有效匹配（决策行状态迁移为「未指派」，"
    "历史行保留，不物理删除）：\n\n"
    "· 相关人员的兼容归档投影将被回收；\n"
    "· 对应的人脸样本将被停用（历史保留）。\n\n"
    "人员、照片与识别记录全部保留，磁盘文件一律不动。"
)
RUN_DELETE_PHOTOS_IMPACT = (
    "将移除该运行快照内 {photo_count} 张照片的库内登记：\n\n"
    "· {recognition_count} 条识别结果将按外键级联删除；\n"
    "· {archive_count} 条归档记录将按外键级联删除（归档目录里的实体文件仍在）；\n"
    "· {observation_count} 条人脸观测与 {member_count} 条簇成员关系将级联消失；\n"
    "· {sample_count} 条人脸样本（多样本库）将级联删除；\n"
    "· 其它运行引用这些照片的 {other_run_snapshot_count} 条快照行将一并消失"
    "（不可重建——重跑会产生新的运行）。\n\n"
    "仅移除库内登记，不会删除磁盘上的任何照片文件；目录照片统计在下次扫描前"
    "可能仍显示旧数量。"
)
RUN_DELETE_PURGE_CHECKBOX = "同时清理该运行的聚类代际"
RUN_DELETE_PURGE_WARNING = (
    "勾选后：该运行的聚类代际、{cluster_count} 个簇及其 {decision_count} 条身份"
    "决策行将一并删除（决策行为级联删除，不可恢复），Ground Truth 裁定也会"
    "随簇消失。"
)
RUN_DELETE_BLOCKED_TITLE = "存在不可恢复的证据，已阻止执行"
RUN_DELETE_BLOCKED = (
    "以下内容会随本次删除而永久消失，且无法靠重新识别还原：\n\n{reasons}\n\n"
    "请先处理这些内容，或改用其它处理方式。"
)
RUN_DELETE_AWARE_CHECKBOX = "我已知悉：以上记录将从库中永久移除，界面内没有撤销操作"
RUN_DELETE_PEOPLE_BUTTON = "删除该运行名单"
RUN_DELETE_PEOPLE_UNASSIGN_BUTTON = "解除该运行匹配"
RUN_DELETE_PHOTOS_BUTTON = "移除该运行照片登记"
RUN_DELETE_PEOPLE_DONE = (
    "已删除该运行名单 {removed} 名人员（决策历史 {assignment_cascade} 条、"
    "样本 {sample_cascade} 条、嵌入 {embedding_cascade} 条、"
    "识别归属置空 {recognition_orphaned} 条、归档归属置空 {archive_orphaned} 条）。"
)
RUN_DELETE_PEOPLE_UNASSIGN_DONE = (
    "已解除该运行 {unassigned} 个簇的匹配关系（人员与记录全部保留）。"
)
RUN_DELETE_PHOTOS_DONE = (
    "已移除该运行 {removed} 张照片登记（级联移除识别 {recognition_cascade} 条、"
    "归档 {archive_cascade} 条、观测 {observation_cascade} 条、"
    "成员关系 {member_cascade} 条、样本 {sample_cascade} 条、"
    "其它运行快照 {other_run_snapshot_cascade} 条）。"
)
RUN_DELETE_PHOTOS_DONE_EXTRA = (
    " 空簇决策迁为未指派 {unassigned_decisions} 条，修正簇计数 {clusters_recounted} 个代际。"
)
RUN_DELETE_PHOTOS_DONE_PURGED = (
    " 已清理 {generations_purged} 个聚类代际（其中的身份决策行随之级联删除）。"
)

# 追加轮 21（批次删除功能 C）：运行记录清理——A/B 之后的第三级终口。
PEOPLE_PAGE_DELETE_RUN_RECORD_BUTTON = "删除该运行记录…"
RUN_DELETE_RECORD_DIALOG_TITLE = "删除该识别运行的残留记录"
RUN_DELETE_RECORD_IMPACT = (
    "将删除该运行的残留记录：识别运行 1 条；残留聚类代际 {generation_count} 个"
    "（含簇 {cluster_count} 个、身份决策 {decision_count} 条，随代际级联删除）；"
    "残留观测 {observation_count} 条；输入快照 {snapshot_count} 条。\n\n"
    "人员、照片登记与磁盘文件一律不动。"
)
RUN_DELETE_RECORD_BUTTON = "删除该运行记录"
RUN_DELETE_RECORD_DONE = (
    "已删除识别运行记录：残留代际 {generations_purged} 个"
    "（决策 {decision_cascade} 条级联清除）、观测 {observation_cascade} 条、"
    "输入快照 {snapshot_cascade} 条。"
)

# 追加轮 22（Owner：两键撤除＋照片库批次查看/删除）：照片库批次轴 +
# 合并删除（照片及记录＝B+C 并入一次确认、单事务）。
LIBRARY_RUN_FILTER_LABEL = "特征批次："
LIBRARY_RUN_FILTER_ALL = "全部照片"
# 2.9.28 批次入口改版：筛选与删除入口视觉分离——危险删除收纳进「批次操作」
# 菜单（次级形态），菜单项写明影响范围（照片及识别记录）。
LIBRARY_BATCH_MENU = "批次操作"
LIBRARY_BATCH_MENU_TOOLTIP = "当前所选批次的影响范围操作；「全部照片」视图下不可用。"
LIBRARY_DELETE_RUN_MENU_ITEM = "删除该批次照片及识别记录……"
LIBRARY_SELECT_ALL_TOOLTIP = "仅选中当前照片墙（当前筛选/批次结果）内的照片；切换筛选或批次将清空旧选区。"
LIBRARY_SELECTION_COUNT = "已选择 {count} 张"
RUN_DELETE_BATCH_DIALOG_TITLE = "删除该识别批次的照片及记录"
RUN_DELETE_BATCH_BUTTON = "删除该批次照片及记录"
RUN_DELETE_BATCH_IMPACT_EXTRA = (
    "\n同时：该批次的聚类代际、簇与身份决策行将一并清理，"
    "识别运行记录将删除（含残留观测与输入快照扫尾）。\n\n"
    "仅移除库内登记，磁盘文件一律不动。"
)
RUN_DELETE_BATCH_DONE_EXTRA = " 识别运行记录已删除。"

# ---- 重复报告处置（Phase E E-4，ADR-034 D6） ----
DUPLICATE_DISPOSE_BUTTON = "按建议处置（每组保留最早一张）"
DUPLICATE_DISPOSE_CONFIRM_TITLE = "确认处置重复照片"
DUPLICATE_DISPOSE_CONFIRM = (
    "共 {group_count} 组重复：每组保留最早注册的一张，其余 {photo_count} 张将从库中移除登记"
    "（级联移除识别 {recognition_count} 条、归档 {archive_count} 条）。\n\n"
    "仅移除库内登记，不删除磁盘文件。"
)
DUPLICATE_DISPOSE_NONE = "当前报告未发现重复组，无需处置。"
DUPLICATE_DISPOSE_DONE = (
    "处置完成：移除 {removed} 张登记（涉及 {groups_affected} 组），拒绝 {rejected} 项。"
)


def task_label(task_name: str) -> str:
    """Map a WorkerTask logic name to its user-visible label (fallback: raw name)."""
    return TASK_LABELS.get(task_name, task_name)
