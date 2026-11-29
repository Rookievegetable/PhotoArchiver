# 界面一致性优化实施与验收记录

> **状态：实施已收口；真实照片库和物理桌面验收待 Owner**。自动化与合成数据验收不能代替真实环境确认。

> 日期：2026-11-22
> 分支：`ui/consistency-refinement`
> 基线：`cb0a6bc`
> 状态：四个实施阶段与实机反馈修复轮已提交；自动化、离屏视觉与合成数据实机检查通过；真实数据桌面人工验收待 Owner。

## 1. 批准范围

按 Owner“按推荐方案”批准 D1–D4 执行：

- 保留现有 PySide6 + 集中 QSS，不更换 UI 框架，不调导航顺序，不改数据中心两级结构。
- 概览主 CTA 继续隐藏。
- 人员页分为“人员名单 / 聚类与终审”；危险按钮继续平铺且保持实底红。
- 交互可信性前置修复与视觉修改分开提交、分开验收。

未纳入：全局搜索、主题热切换、单簇导出新增功能、识别业务规则调整、远端推送。

## 2. 分阶段提交

| 阶段 | 提交 | 主要内容 |
|---|---|---|
| 0 交互可信性 | `9c4dd85` | 数据中心代际刷新与零照片导出；归档/终审/设置引导；当前照片墙 ID 快照导出；多状态与特征批次计数；默认目录和识别偏好真实接线；照片选中文件名对比度；语言禁用和重启提示。 |
| 1 共享视觉 | `3bddecb` | 尺寸 token；输入控件、按钮、复选/单选、菜单和 tooltip 状态；品牌蓝白勾；设置按钮焦点；状态栏空闲收起；共享空态与数据中心恢复入口。 |
| 2 页面减负 | `ea0bd3d` | 人员页分标签、两行工具栏、可折叠帮助/统计；概览五步条；数据工具分组说明卡与动作状态同步；设置三组；筛选批量操作；照片占位卡和无图 HD；数据中心刷新、错误重试、真实计数和失败警示。 |
| 3 可达性与响应式 | `f3e41c2` | 核心列表 StrongFocus；双击/Enter 共用 activated；品牌焦点环；批量计划滚动明细；任务中重试门控；人员表小窗横向滚动；导航加宽消除六字裁切。 |
| 4 实机反馈成熟度 | `428ba4e` | 消除导航项原生焦点黑框；删除运行后复位失效筛选；同步删除/归档后刷新工作区快照；终审入口直达聚类标签；人员页本地动作纳入忙碌门控；数据中心批量解析照片；缩略图回写 id→row；簇导出重名与空路径口径；显式默认识别偏好三态；归档预览滚动；分组框/滚动条/弹层/半选样式。 |
| 5 数值按钮命中区 | `ccef8c8` | SpinBox/DoubleSpinBox/DateTimeEdit 上下按钮改为右侧固定按钮带内两枚独立可见按钮；文本区预留 30px 右内边距；按钮 hover/pressed/disabled 与主题化上下箭头统一；几何探针确认文本区不侵入按钮区，QTest 验证按钮命中和按钮左侧外不误触。 |
| 6 簇导出重定义 | `43a9ef3` | 人名文件夹去掉「簇NN_」前缀，未指派回落簇号；数据工具「导出数据」改为代际选择＋目标文件夹，只提交人工终审通过且已指派人员的簇照片；集成测试同步适配通用导出控制器链与簇导出取消链。 |
| 7 零照片防呆 | `88b4666` | ClusterExportDialog 以“可导出照片总数”决定导出可用性；零照片代际显示空态并禁用导出；提示明确已删除人员回落簇号。 |

## 3. 自动化门禁

每个阶段均运行全量测试；最终结果对应各阶段提交时代码。

| 阶段 | 全量结果 | 独立审查 |
|---|---|---|
| 0 | 2161 passed / 8 skipped / 1 xfailed | PASS WITH OBSERVATIONS，0 BLOCKING |
| 1 | 2174 passed / 8 skipped / 1 xfailed | 最终复核 PASS，0 BLOCKING |
| 2 | 2192 passed / 8 skipped / 1 xfailed | PASS，0 BLOCKING |
| 3 | 2197 passed / 8 skipped / 1 xfailed | PASS WITH OBSERVATIONS，0 BLOCKING |
| 4 | 2221 passed / 8 skipped / 1 xfailed | PASS WITH OBSERVATIONS，0 BLOCKING |
| 5 | 2225 passed / 8 skipped / 1 xfailed | 定向视觉/几何/点击探针通过；全量通过 |
| 6 | 2218 passed / 8 skipped / 1 xfailed | 簇导出命名/对话框/接线/集成取消定向通过；全量通过 |
| 7 | 2219 passed / 8 skipped / 1 xfailed | 零照片导出防呆定向通过；全量通过 |

最终附加检查：

- `ruff check src/photo_archiver/presentation tests/unit/presentation`：通过。
- `mypy src`：304 个源码文件，零错误。
- `git diff --check`：通过。

全量命令：

```bash
PYTHONPATH=src QT_QPA_PLATFORM=offscreen .venv/Scripts/python.exe -m pytest -q
```

## 4. 视觉验证证据

截图均由真实 `MainWindow` / 控件树在临时 SQLite 与合成照片数据上离屏渲染，不接触生产照片库。工具和 PNG 位于本机 `temp/ui_review/`，不纳入仓库。

### 默认尺寸

- `temp/ui_review/stage1_shots/`：共享控件、数据中心空态、状态栏；设置页原生紫色焦点修复后复查通过。
- `temp/ui_review/stage2_shots/`：全部主页面深浅主题；人员页标签和统计开关补齐后复查通过。

### 最终缩放矩阵

使用独立进程并禁用自动屏幕缩放，避免宿主缩放与 `QT_SCALE_FACTOR` 叠乘。PNG 实际尺寸已用 Pillow 复核。

| 主题 | 逻辑窗口 | 缩放 | PNG 实际尺寸 | 目录 |
|---|---:|---:|---:|---|
| 浅色 | 1200×800 | 100% | 1200×800 | `temp/ui_review/stage3_exact/` |
| 浅色 | 1280×860 | 125% | 1600×1075 | 同上 |
| 浅色 | 1920×1080 | 150% | 2880×1620 | 同上 |
| 深色 | 1200×800 | 150% | 1800×1200 | 同上 |
| 深色 | 1280×860 | 100% | 1280×860 | 同上 |
| 深色 | 1920×1080 | 125% | 2400×1350 | 同上 |

矩阵发现的人员页最低宽度与导航裁切已修复。最终 `temp/ui_review/stage3_final/` 中，浅色 100% 与深色 150% 的概览/人员页复查均为 PASS，无剩余视觉阻断。

### 第 4 轮实机反馈

- Owner 实机截图定位到左侧导航选中项内部仍绘制 Windows 原生焦点矩形；`outline: none` 不覆盖该路径。
- 修复采用导航委托仅清除 `State_HasFocus`，保留 StrongFocus、键盘方向键、选中底色与品牌左缘。
- 合成数据真实桌面复核：选中“人员与分组”后无原生黑框；状态栏保持就绪，未触生产数据。
- `temp/ui_review/maturity_shots/` 重新渲染浅色 100% 与深色 150% 人员页；分组框、滚动条、弹层与半选状态已纳入 QSS。

### 第 5 轮数值按钮反馈

- Owner 实机截图定位到设置页“匹配阈值 / 最大工作线程数”的上下按钮边界不清，按钮左缘易误触文本框。
- `QSpinBox / QDoubleSpinBox / QDateTimeEdit` 统一为右侧固定按钮带；上下按钮宽 20px（含边框）、高 12px，上下之间留白，hover/pressed/disabled 有独立状态。
- 文本区固定预留 30px 右内边距；子控件几何探针确认 `edit.right() < up.left()`。
- QTest 点击验证：按钮中心分别加/减 0.05；按钮左缘外一像素点击不改变数值。
- `temp/ui_review/spinbox_shots/` 复查浅/深设置页，两枚按钮边界清晰。

### 第 6 轮簇导出重定义

- Owner 实机截图定位到导出目录为「簇NN_人名」，要求去掉人名前面的簇名。
- `ClusterFolderExportService._cluster_folder_name` 改为人员名优先；同名簇照片合并到同一人员文件夹，文件撞名仍由 `dup-N` 协商兜底。
- 新增 `ClusterExportDialog`：选择聚类代际、显示终审簇/照片摘要、选择目标文件夹；读取失败在对话框内可见，无终审簇时禁用导出。
- 数据工具「导出数据」不再走通用目录台账导出，改为复用数据处理中心簇导出 Worker 管线；任务名/取消/完成摘要统一为簇导出。
- 集成测试中旧通用 UI 导出触发改为直接控制器提交，保留 controller→task→service→exporter 覆盖；取消集成改为簇导出阻塞服务。
- `temp/ui_review/cluster_export_shots/` 浅深主题数据工具卡文案已复查。

### 自动化交互覆盖

- 主导航支持键盘焦点与方向键。
- 数据中心分组卡支持单击与 Enter，双击不重复加载。
- 照片库、数据中心和聚类终审照片使用 activated，双击与 Enter 共用单一详情入口。
- 批量终审计划保留全部执行/跳过信息，完整内容位于原生滚动明细，默认 Cancel。
- 1200px 窗口宽度有回归测试；人员九列保留，窄窗由横向滚动吸收。

## 5. 待 Owner 实机验收

以下不能由合成数据离屏截图替代：

1. 物理桌面上的字体回退、焦点环、Tab/方向键/Enter、真实鼠标双击。
2. 真实照片库、中文路径、长文件名、大量人员与大簇的加载观感和性能。
3. 扫描/聚类/导出任务中的进度、取消、忙碌置灰与终态反馈。
4. 当前源码形成的安装包；本轮未重新打包，也未做安装包实机验收。
5. 是否接受当前深浅色最终观感，尤其是此前标记为建议值的深色 token。

## 6. 交付边界

- 八个实施提交与验收文档提交均只在本地 `ui/consistency-refinement` 分支，未推送远端。
- 第 6/7 轮独立复审均为 0 BLOCKING；剩余 NON-BLOCKING 观察主要是旧通用导出集成测试中的死桩/注释漂移与孤儿 `ExportDialog` 模块，可择机清理，不影响当前功能链。
- 未修改生产数据库、照片原件、导航顺序、终审/归档业务规则或危险确认链。
- 工作树中原有未跟踪资料、安装包目录与其他文档未纳入上述提交。

## 7. 追加轮（2026-11-29，v2.9.22）：主导航栏改版

Owner 开发方案直接下发执行（范围＝主导航栏及其文案、样式与相关测试；
不改业务流程、页面内容、数据逻辑）。以下仅记录本轮新增事实，§1–§6 为
原收口快照，「未修改导航顺序」等表述截至原收口时点。

### 结构与映射

- 侧栏重组为容器 `QWidget#NavSidebar`（WA_StyledBackground + 固定宽 200px）：
  品牌区 `QLabel#NavBrand`（产品名 PhotoArchiver）→ 五个页面导航项
  （`QListWidget#NavRail`，stretch=1 吃满剩余高度）→ `QFrame#NavDivider`
  分隔线 → 底部设置按钮 `QToolButton#NavSettingsButton`。
- 导航行与页面栈一一对应（行号即栈索引，`_NAV_ROW_TO_PAGE` 恒等映射 +
  `_PAGE_WORKBENCH/_PAGE_PHOTO_LIBRARY/_PAGE_PEOPLE_ROSTER/
  _PAGE_RECOGNITION_REVIEW/_PAGE_DATA_TOOLS` 页面常量单源）；页面栈索引
  0–4 不变。设置不再是导航行：旧回弹机制 `_snap_nav_to_page` 撤除。
- 导航更名（仅文案，不改页面）：工作台（原概览）/ 照片库 / 人员名单（原
  人员与分组）/ 识别与复核（原数据处理中心）/ 数据工具；ui_text 常量
  `NAV_WORKBENCH/NAV_PEOPLE_ROSTER/NAV_RECOGNITION_REVIEW` 换名换值，
  `NAV_PHOTO_LIBRARY/NAV_DATA_TOOLS/NAV_SETTINGS` 保持。

### 设置入口

- 底部按钮经 `defaultAction` 镜像既有 `_settings_action`：点击即触发该
  动作（原 `@_exclusive` 准入 + `_open_settings_dialog` 链零变化），
  忙碌置灰随动作联动（`_conflicting_actions` 语义不变）；`Ctrl+,` 保留。
- 点击不切页、不改导航选中态（导航列表选中原页面行）。

### 样式

- 背景与右边框自 rail 上移到容器（rail 透明）；`QLabel#NavBrand`、
  `QFrame#NavDivider`、`QToolButton#NavSettingsButton`（hover/pressed/
  focus/disabled 四态）全部入集中式 QSS，Token 双主题适配。
- 导航项垂直 padding 用 `pa-space-1`：YaHei UI 9pt 行高显著高于 Segoe，
  12px 实测 58px 超规范带、4px 实测 42px（离屏探针逐档实测）；真机实测
  44px，落在 42–46px 规范带内。
- 几何探针（真机字体）实证：侧栏 200px、条目 44px × 5、rail 吃满剩余
  高度（不加 stretch 时 rail 仅 192px 会裁切第五项——旧布局 rail 直挂
  QHBoxLayout 天然占满，VBox 容器需显式 stretch）、设置按钮贴底。
- rail 图标升级 16px（`setIconSize(16,16)`），设置动作补 Fluent settings
  图标（字体缺失降级纯文字）。

### 测试

- `test_main_window_navigation.py`：五页面标签/恒等映射/键盘导航重写；
  设置三项新测试（点击不切页不改选中态、defaultAction 镜像 + 忙碌置灰、
  键盘空格触发）；侧栏结构测试（品牌区/分隔线/底部几何/rail 宽 200/恰
  五行）；`test_longest_navigation_label_fits_rail_content_width` 改用
  `NAV_RECOGNITION_REVIEW`（识别与复核为最长五字标签）。
- 旧行号引用同步：照片库页 `setCurrentRow(2)`→`1`（workspace_state/
  photo_library_page/photo_thumbnail_rendering/visual_system），人员页
  `setCurrentRow(1)`→`2`（cluster_ui_wiring/excel_import_ui_closed_loop）；
  `currentRow()==3`（识别与复核行）两处不变。全项目已无
  `NAV_OVERVIEW/NAV_PEOPLE/NAV_DATA_PROCESSING/_snap_nav_to_page` 残留。
- 版本三处同步：pyproject 2.9.22 + `APP_VERSION` + 冒烟窗口标题断言。

## 8. 追加轮（2026-11-29，v2.9.23）：工作台升级为可操作任务首页

Owner 开发方案直接下发执行（范围＝工作台、主窗口相关 UI、文案、样式及
对应测试；不改业务规则，不新增人员/照片总数查询）。

### 呈现模型（OverviewPresenter / OverviewModel）

- `OverviewStep.done: bool` → `state: StepState` 三分 StrEnum
  （`done/pending/none`）——状态规则唯一来源在 presenter，view 只渲染
  徽章与文案，不从字符串反推业务状态。
- **「已完成」严格受限**：第 4 步（人工审核）仅在待复核=0 **且存在已批准
  成果**（archivable>0）时报完成；第 5 步（安全归档）为 0 一律「暂无」
  （快照无已归档数，无法证实归档链路已完成）；「暂无待复核」「暂无可
  归档」的说明文案如实呈现"可能尚无结果、也可能均已处理"两种可能，
  杜绝把「暂无任务」误报成「已完成」。
- 新增 `status_items`（五项 `OverviewStatusItem`：人员名单/照片库/待补
  特征/待复核/可归档——全部来自既有 WorkspaceStatus 字段）与 `loaded`
  标志（快照未加载 → view 显示明确说明、不渲染无效按钮）。
- 主 CTA 优先级保持既有规则（空库/缺特征→扫描、模型缺失→说明、有待
  复核→前往识别与复核、可归档→归档、缺归档根→设置）。

### 界面（OverviewPage / MainWindow）

- 主 CTA 恢复显示（推翻 2026-10-30「概览页 CTA 不显示」裁决），成为全局
  唯一下一步入口；布局＝标题/欢迎横幅 → 下一步操作卡（按钮＋推荐原因，
  原因取呈现模型 primary_tooltip 上屏）→ 工作区状态卡（五列 label+value）
  → 五步流程卡（每卡恢复状态徽章＝符号＋文字：✓已完成=success、
  ○待办=warning、–暂无=neutral，非仅色）。
- 快照未加载（loaded=False）：CTA 卡整体隐藏、状态卡切换为未加载说明、
  五步卡全隐——无死按钮。
- 照片库页头通用「下一步」按钮退役（`_next_step_button` 与
  `_match_next_button`/`_archive_next_button` 别名、`_on_workspace_next`
  分发一并撤除；`WORKSPACE_NEXT_*` 标签表退役）；该页仅保留照片库特有
  操作（空库扫描 CTA、筛选轴、批次轴、全选/清除、批量归档/删除）。
- **忙碌互斥补漏**：CTA 可见后，忙碌期间的快照刷新不得复活按钮——
  `_refresh_workspace_state` 在 `render_model` 后重申
  `set_busy(coordinator.is_busy, label)`（旧实现只有隐藏按钮时无此问题）。
- 「前往识别与复核」跳转后导航高亮与可见页一致（2.9.22 恒等映射行 3）。

### 文案（ui_text）

- CTA 导航文案纠偏：「前往审核」→「前往识别与复核」（不暗示一键完成）、
  「前往归档设置」→「打开归档设置」（打开的是对话框）。
- 欢迎横幅改为任务首页定位说明；新增状态区五项标签/取值、步骤「暂无」
  态徽章与说明文案、步骤完成态说明（人员已导入/照片已登记）。

### 样式（visual_style）

- 零新增选择器：Badge（severity success/warning/neutral）、StatValue、
  Card、SectionTitle、PageSubtitle 全部复用既有集中式 QSS；双主题探针
  （1200×800 浅/深）实证四块依次下排不溢出、徽章与状态可辨。

### 测试与门禁

- presenter 13 用例：五步状态矩阵×状态组合、状态区五项、loaded 标志、
  「全处理完仍报暂非完成」语义钉死；workspace_state 引导断言整体迁移到
  工作台 CTA（含忙碌禁用/终态恢复/review 跳转导航一致/模型说明/归档链）；
  photo_library 退役断言＋特有操作在位；visual 结构/徽章 severity/未加载
  态/几何（140px 卡高上限保持）。
- 版本三处同步：pyproject 2.9.23 + `APP_VERSION` + 冒烟窗口标题断言。

## 9. 追加轮（2026-11-29，v2.9.24）：照片库状态筛选语义重构

Owner 开发方案直接下发执行（范围＝筛选控件与状态模型、主窗口筛选查询/
批次复位/空态联动、文案样式与对应测试；人员/日期/批次/业务查询服务不
变）。

### 筛选状态契约（新文件 presentation/filter_state.py）

- `FilterState`（frozen dataclass）：人员轴 + 日期轴 + `StatusFilterMode`
  二态（`ALL`/`SELECTED`）+ 已选状态契约键元组 + `person_name`；
  派生属性 `zero_status`（自选零勾选＝显式零结果标记）、
  `has_axis_constraints`、`axes`（人员+日期轴 criteria，状态计数用）、
  `status_criteria(key)`（轴 AND 单状态；"unmatched"＝UNMATCHED 哨兵）。
- 主窗口查询分支只读显式字段，**不再从空元组/None 双义形状反推**（旧契
  约中空元组/None 既代表全部结果又代表匹配为空）。
- `_current_criteria`（单条镜像）保留 hold-point 语义：全部状态＝轴条件
  （无轴约束 → None＝未启用筛选）、单选状态＝该状态 criteria、多选/零选
  ＝None（零选由 `zero_status` 显式表达，下游不得当作未启用筛选）；
  `_current_criteria_list` 退役（由 `_filter_state` + 
  `_criteria_list_from_state` 取代）。

### FilterBar

- 全选/全不选按钮 → 互斥二态模式控件（`QButtonGroup` exclusive，ROLE_
  SECONDARY 可勾选按钮；默认「全部状态」）：全部状态＝复选框全勾选并禁
  用；按所选状态＝启用、勾选并集、零勾选＝零结果；点回全部状态恢复全
  勾选并清除状态限制。
- 信号改名 `criteria_changed` → `filter_changed`（发射 FilterState）；
  新增 `clear_requested`（清除按钮不再自清面板——发信号由主窗口统一协
  调，含批次复位）；新增 `set_status_mode_all()`（空态动作入口）、
  `set_run_filter_part()`（批次摘要段回填，不触发发射）、`status_mode`/
  `last_state` 属性。
- **clear() 单次发射**：全部控件 blockSignals 静默复位（含模式回全部状
  态）后末尾单次 `_emit_state`——旧实现每个控件复位各触发一次发射（4-5
  次刷新），任务书明确要求消除重复刷新。
- 摘要：全部状态无状态段；自选列出已选状态；零选＝「状态：未选择（结
  果为空）」绝不显示"未启用筛选"；无筛选交互但已选批次时摘要如实仅显
  示批次段。

### 主窗口

- `_on_filter_changed`：只接受 FilterState（非 FilterState 发射 warn 忽
  略——旧 raw criteria 测试协议全部迁移）；三态分支 + clearSelection（旧
  选区不残留于新结果）。
- `_refresh_photo_list`：零选状态 → `photos=[]`（绝不 `list_photos()` 兜
  底）；自选 1..N → 逐状态并集（出现序去重）；全部状态 → 轴条件查询/无
  约束 list_all；批次交集随后叠加；批次摘要段随刷新回填。
- `_update_status_counts`：轴条件取自 FilterState——**自选零状态同样保
  留人员/日期轴**（不回退全库计数）；批次交集照常。
- **统一清除入口 `_clear_all_filters`**：批次下拉 blockSignals 复位 +
  `_library_run_filter_id=None` + `FilterBar.clear()`（单次发射 → 单次刷
  新）；筛选面板清除按钮（经 clear_requested）与空结果页清除按钮同走此
  路径。
- 第 4 空态页（栈索引 4）：「尚未选择任何状态，因此没有匹配照片」+
  「显示全部状态」按钮（只切回模式，人员/时间/批次保留，`_on_show_all_
  statuses_clicked` → `set_status_mode_all`）；空态优先级＝库空 > 忙碌 >
  库空态 > 自选零态 > 筛选无结果（库空与忙碌既有行为不变）。
- 批次切换（`_on_library_run_changed`）同样清空旧选区。

### 测试与门禁

- test_filter_bar.py 全面对象化（37 用例）：模式二态/互斥/禁用/恢复、
  零选显式标记、单次发射、批次段回填不发射、清除按钮只发 clear_requested、
  人员轴/时间轴组合、摘要各模式。
- photo_library 新增 6 用例：零态不回退全库（list_photos 断言不可触达）、
  显示全部状态保留其余条件、选区不残留、统一清除（单次刷新 + 批次复位 +
  摘要同步）、摘要区分模式 + 批次段、零选时计数保留轴。**测试坑**：批次
  下拉 itemData 是 UUID 实例（QVariant 按 identity 比较）——测试选中须值
  比较；页头统计共用 `list_photos`，单次刷新断言须包 `_refresh_photo_
  list` 计数而非 list_photos 计数。
- 集成消费者适配：unmatched_ui_filter/filtered_export_combined_criteria
  （模式切换后勾选）、task_terminal_refresh/task_coordination（raw
  criteria → FilterState，镜像改值断言）、export_scope_integration（同
  前）。
- 双主题探针：模式按钮 168px ≤ 面板 248px；默认全勾选禁用；零态页在库
  非空时可达（库空优先级保持既有行为）。
- 版本三处同步：pyproject 2.9.24 + `APP_VERSION` + 冒烟窗口标题断言。

## 10. 追加轮（2026-11-29，v2.9.25）：状态筛选控件改回「全选／取消全选」双键

Owner 指示：「重新修改照片筛选条件状态，只保留全选键与取消全选键」——
对 §9 交互方案的控件层修订（零选＝零结果核心语义保留）。

### 契约（filter_state.py）

- `StatusFilterMode` 枚举退役；`FilterState` 字段简化为
  `person_id/captured_from/captured_to/selected_statuses/person_name`——
  状态语义由**勾选集**直接驱动：空集＝零结果（`zero_status` 保留）、
  全集＝不限制（新增派生属性 `status_unrestricted`，对比单源常量
  `ALL_STATUS_KEYS`）、部分集＝并集。
- 主窗口分支：`status_mode is ALL` → `status_unrestricted`；`_refresh_
  photo_list` 自选分支条件改 `not state.status_unrestricted`；空态动作
  `_on_show_all_statuses_clicked` → `FilterBar.select_all_statuses()`。

### FilterBar

- 互斥模式控件（QButtonGroup + 可勾选按钮）撤除 → 「全选／取消全选」双
  按钮恢复（ROLE_SECONDARY；文案「全选／取消全选」＋ tooltip 说明各自语
  义）；复选框**恒启用**（2.9.24 的模式禁用态随之退役）。
- `_set_all_statuses(checked)`：批量置位 + 单次发射（点击两键均单次刷
  新）；`select_all_statuses()` 公开入口供空态页调用；`status_mode` 属
  性撤除。
- `_emit_state`：`selected = self._checked_statuses()` 无条件取勾选集
  （不再按模式置空）；摘要：零选＝「状态：未选择（结果为空）」、全选＝
  无状态段、部分＝列出剩余状态。
- `clear()`：状态勾选静默恢复全选（原"模式回全部状态+禁用"改为纯勾选
  复位）；单次发射语义不变。

### 测试与门禁

- test_filter_bar.py：模式四测 → 双键四测（全选单次发射/取消全选零标记/
  从零恢复/`select_all_statuses` 保留轴）；`_selected_mode` 全部撤除；
  clear 断言改 `selected == ALL_STATUS_KEYS`。
- photo_library：FilterState 构造去 mode 位；摘要测试改部分勾选路径
  （取消一项 → 列出剩余状态）；统一清除/显示全部状态断言改
  `status_unrestricted`。
- person_search_wiring / task_terminal_refresh / task_coordination /
  export_scope / filtered_export / unmatched：`StatusFilterMode.SELECTED`
  构造位与模式切换行全部移除。
- 双主题探针：双键 132px ≤ 面板 248px；取消全选 → count「0 张照片」+
  摘要零选文案；全选 → unrestricted；部分勾选 → 剩余状态列表。
- 版本三处同步：pyproject 2.9.25 + `APP_VERSION` + 冒烟窗口标题断言。

## 11. 追加轮（2026-11-30，v2.9.26）：「识别与复核」页批次与代际上下文整理

Owner 开发方案直接下发执行（不改聚类算法/匹配规则/业务规则；照片筛选双
键按已验收设计保留）。

### 页面重组（data_processing_page.py）

- 标题 `DATA_CENTER_TITLE` 值改为「识别与复核」（与导航
  `NAV_RECOGNITION_REVIEW` 统一；错误标题/空态/导出/归档相关文案中的页面
  名同步）。
- UI 重组为两卡：**新建聚类**（SectionTitle + 分区说明；特征数据（识别
  批次）下拉 + 人员名单范围下拉 + 运行按钮 + 删除记录按钮——tooltip 动
  态携带目标识别批次标签）与**浏览与复核结果**（聚类代际下拉 + 「打开该
  代际终审工作台」主按钮 + 刷新按钮 + 分区说明）；簇卡/照片墙栈随其后。
  原单卡三按钮行随之拆分（「查看聚类结果」按钮更名并迁入浏览区）。
- 代际完整对象：`self._generations` 缓存 `list_runs()` 返回的
  `FaceClusterRun` 列表；新增只读方法 `selected_generation()`（完整实体：
  id/recognition_run_id/parameters）、`selected_generation_roster_snapshot()`
  （四态解析）、`roster_scope_options()`（(batch_id, 展示名) 序列，供快
  照存在性校验与覆盖选择器）。
- 刷新语义：`refresh(preferred_generation_id=None)`——优先级＝任务终态
  新代际 > 仍存在的当前选择 > 最新可用代际（显式回退；list_runs newest-
  first 首位即最新）。复核按钮门控改按 `selected_generation()`（与新建聚
  类区解耦）；代际切换联动复核按钮；忙碌门控/删除门控/空态/错误重试不变。

### 名单快照解析（新文件 presentation/roster_snapshot.py）

- `RosterSnapshotState` 三态（ALL/BATCH/REQUIRES_SELECTION）+ `RosterSnapshot`
  （batch_id/batch_label/hint）+ 纯函数 `resolve_roster_snapshot(parameters,
  known_batches)` 四态表：键存在且为 None＝全部名单；有效批次＝该批次；
  键缺失/不可解析/批次已删＝REQUIRES_SELECTION（绝不静默回落全部名单）。

### 终审对话框（cluster_results_dialog.py）

- 新增向后兼容可选参数：`initial_cluster_run_id`（首次加载优先选中；一次
  性消费；不属于所传识别运行 → 记日志回退最新代际；后续刷新保留用户当前
  选择）、`roster_scope_options`（None＝旧协议 source_batch_id 单一口径，
  零变化）。
- 传入选项后：代际参数对象随 refresh 缓存（`_generation_runs`），名单口
  径**按当前代际快照解析**（对话框内切换代际随该代际重解析）——有效快照
  ＝只读来源说明（"名单范围：全部名单/批次X（本代际快照）"）；异常快照＝
  显式覆盖选择器（占位哨兵 `_SCOPE_UNSET` 与「全部名单」的 None 数据区分
  ——显式选择全部名单亦为一次明确选择）+ 门控提示。
- 建议口径链：`_resolved_source_batch_id()`（快照 ALL→None / BATCH→批次 /
  REQUIRES→覆盖选择）喂 `_effective_roster` 与 `StartSuggestPairingsCommand`；
  `_update_generate_button_state` 增加 `_roster_scope_resolved()` 门控（占
  位未选＝禁用）。查看结果/终审确认/忽略恢复/批量操作/缩略图不受解析失败
  影响。

### 主窗口（main_window.py）

- `_on_cluster_results_clicked`：复核上下文改读页面 `selected_generation()`
  （对话框锚定该代际的 recognition_run_id + initial_cluster_run_id +
  roster_scope_options）——「新建聚类」区选择不再影响终审口径；无代际时
  状态栏 `CLUSTER_PAGE_NO_GENERATION`。
- 聚类终态：`_refresh_task_results` 增加 `preferred_generation_id` 形参；
  `_on_completed` 从 `FaceClusterRun` 结果取 id 传入（新代际即时成为浏览
  目标）；失败/取消/手动刷新不传＝保留当前选择。
- `_on_cluster_run_clicked`（新运行）继续读新建聚类区两选择器，语义不变。

### 测试与门禁

- data_processing 29 用例：标题/分区/三范围标签、selected_generation 完整
  对象、删除回退最新、终态优选新代际、快照四态表、可用性门控拆分。
- results_dialog 20 用例：初始代际选中/不属于该运行安全回退/刷新保留当前。
- pairing 49 用例：快照批次锁定口径（命令 source_batch_id＝快照批次）、
  None＝全部名单、键缺失/批次已删/无效 → 生成禁用 + 显式选择（全部名单
  亦须显式）后才可生成、异常不阻断只读浏览、对话框内切代际随快照重解析。
  **测试坑**：`isVisible()` 需 dialog.show()——未显示的对话框用
  `isHidden()` 断言；配对 harness 的 `add_generation` 返回 (run, clusters)
  元组须解包。
- ui_wiring 11 用例：页面选中代际＝对话框 run_id + initial id 一致（双识
  别运行锚点各挂一代际）；task_coordination 两用例改 `refresh()`（新契约
  无代际无复核目标——须播种一代）。
- 双主题探针：标题/两分区/三范围标签在位；复核按钮空态禁用；页面 976px
  宽无溢出。
- 版本三处同步：pyproject 2.9.26 + `APP_VERSION` + 冒烟窗口标题断言。

## 12. 追加轮（2026-11-30，v2.9.27）：「人员名单」页操作层级优化

Owner 开发方案直接下发执行（只调界面呈现与必要文案，不改人员管理业务规
则；不触碰 main_window 数据工具删除入口）。

### 布局重组（people_admin_page.py）

- 原**两行平铺**（新增/导入/编辑/上移/下移 ＋ 三个常驻 danger 实底按钮）
  拆为三级：**常用操作栏**（新增 primary＋导入 secondary＋「名单管理」
  QToolButton 菜单，secondary 形态非红色主按钮）；**选区操作栏**（新增
  `_selection_bar`，仅有选中人员时显示——已选择 N 人＋编辑＋上移/下移＋
  删除所选（N）danger）；表格与统计区不动。
- 「名单管理」菜单（QMenu）：`删除导入批次……`｜分隔线｜`清空全部人员…`
  —分别触发既有 `_on_delete_batch_clicked`/`_on_clear_all_clicked`（预选
  当前筛选批次、影响预览＋知悉勾选门槛零变化）；`_delete_batch_button`/
  `_clear_all_button` 按钮成员退役（改为 `_delete_batch_action`/
  `_clear_all_action`）。
- `_render_action_state` 统一驱动：选区栏显示/隐藏、数量文案（仅在选区
  非空时改写，隐藏栏内不出现"删除所选（0）"类无效文案——探针发现的边
  界）、按钮启停（编辑/排序恰选 1 行＋边界门控、删除 1..N、拖拽互斥）、
  菜单按钮与两菜单项忙碌/范围门控（有批次才可删批次、有名单才可清空）。
  忙碌覆盖全部写入口（`set_busy` 路径不变，经本方法重渲染）。

### 样式（visual_style.py）

- 补 `QMenu::item:disabled`（次要文字色，禁用项可辨且不依赖颜色承载语义
  ——菜单项文字本身说明影响范围，确认弹窗承担实际危险拦截）。既有
  QMenu surface/selected/separator 沿用，双主题零新增 Token。

### 测试与门禁

- people_admin 68 用例：层级布局契约（常用栏三入口顺序/角色、选区栏四按
  钮顺序/角色、菜单结构含分隔线、旧按钮成员退役）、无选区隐藏、单选数量
  与状态、多选门控、忙碌覆盖菜单、范围门控（空名单禁清空）、菜单项触发
  原入口（批次预选捕获/清空对话框工厂捕获）、键盘可达；既有边界/选区恢
  复/删除流用例全部保持。**测试坑**：选区栏是挂自身 layout 的 QWidget 容
  器——布局定位 helper 须把 widget 自身 layout 计入（旧 helper 只扫嵌套
  子布局）；多选构造须用既有 `_select_extra_row`（裸 select 无 Rows 旗标
  会被 selectedRows() 漏计）。
- visual_system：QMenu::item:disabled 双主题声明断言。
- 双主题探针：菜单项文案/分隔线、范围门控（无批次禁删批次）、选区栏显
  隐/数量/删除文本/边界置灰、角色（delete=danger/manage=secondary）、
  按钮右缘不越出页面。
- 版本三处同步：pyproject 2.9.27 + `APP_VERSION` + 冒烟窗口标题断言。

## 13. 追加轮（2026-11-30，v2.9.28）：照片库批次入口与选区操作栏优化

Owner 开发方案直接下发执行（只调界面层级与文案；不改筛选/归档/删除/人员
归属规则；状态筛选**「全选／取消全选」双键按已验收设计保留**）。

### 批次筛选区（main_window.py）

- 红色「删除该批次…」按钮（`_library_delete_run_button`）退役 → 次级
  「批次操作」QToolButton 菜单（`_batch_menu` + `_library_delete_run_
  action`），与筛选下拉以 16px 组间距视觉分离；菜单项文案写明影响范围
  （删除该批次照片及识别记录……），触发既有 `_on_library_delete_run_
  clicked`（RunPhotosDeletionDialog：影响预览/知悉确认/级联/`delete_run_
  record=True` 零变化——测试捕获断言 run_id/名称/旗标）。
- `_render_batch_ops_state()` 统一驱动：全部照片视图或忙碌 → 入口与菜单
  项禁用；选中批次 → 可用。四个同步点＝`_refresh_library_runs`（下拉重
  填/批次被删回退"全部照片"并清内部 id）、`_on_library_run_changed`、
  `_on_task_state_changed`（忙碌翻转）、`_clear_all_filters`（统一清除）。

### 选区操作区（main_window.py）

- 左侧＝常驻「全选」（新增 tooltip：只作用于当前照片墙/当前筛选结果，切
  换筛选清空旧选区）＋「已选择 N 张」计数标签＋清除选择；右侧＝归档所选
  （primary）→ 指定人员归档（success，预检/阻止 tooltip 不变）→ 移除登
  记（danger）。计数由 `_collect_selected_photo_ids()` 实际结果驱动，与
  批量动作同现同隐。
- **0 选区不显示无效"（0）"文案**：批量按钮与数量标签的文本仅在 count>0
  时改写（2.9.27 人员页同一教训——探针在隐藏态发现"归档所选（0）"）。

### 文案（ui_text）

- 新增 `LIBRARY_BATCH_MENU`/`LIBRARY_BATCH_MENU_TOOLTIP`/
  `LIBRARY_DELETE_RUN_MENU_ITEM`/`LIBRARY_SELECT_ALL_TOOLTIP`/
  `LIBRARY_SELECTION_COUNT`；`LIBRARY_DELETE_RUN_BUTTON` 退役。沿用既有
  删除确认文案（入口与对话框披露范围一致）。

### 样式（visual_style.py）

- 零新增——2.9.27 已补 `QMenu::item:disabled`，既有 QMenu surface/
  selected/separator 与按钮角色体系覆盖本轮需求。

### 测试与门禁

- batch_view 5 用例：全部照片/选中批次/刷新保留/批次删除回退的菜单契约、
  菜单项文本、删除动作捕获（run_id/可读名称/delete_run_record=True）、忙
  碌门控与恢复。photo_library：数量文案同现同隐、全选 tooltip；既有全选
  范围/清空/归档预检/零态用例保持。**测试坑**：monkeypatch 须打在**消费
  方模块**（main_window 的导入名）而非源模块——模块级 from-import 在导
  入时已绑定符号。探针幂等化（IntegrityError 容忍）后双主题过两遍。
- 版本三处同步：pyproject 2.9.28 + `APP_VERSION` + 冒烟窗口标题断言。
