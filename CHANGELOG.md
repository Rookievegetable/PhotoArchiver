# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Commit-level history lives in git — this file is the user-facing digest.

## [Unreleased]

### Added

- **照片库批次入口与选区操作栏优化（Owner 2026-11-30 需求，v2.9.28）**：
  批次删除与筛选控件视觉分离——红色「删除该批次…」按钮撤除，改收纳进次
  级「批次操作」菜单，菜单项写明影响范围（**删除该批次照片及识别记录……**
  ，仍触发既有删除对话框：影响预览/知悉确认/级联信息/`delete_run_record=
  True` 零变化）；「全部照片」视图与任务忙碌时菜单入口及菜单项禁用（批次
  被删后回退"全部照片"并同步禁用）。选区操作栏集中呈现——左侧＝常驻
  「全选」（tooltip 明示只作用于当前照片墙/当前筛选结果）＋「已选择 N 张」
  ＋清除选择（0 选区时数量与清除隐藏）；右侧＝归档所选（主操作）→ 指定
  人员归档（success，资格预检与阻止原因 tooltip 不变）→ 移除登记（danger
  ）；批量按钮计数仅在有选区时改写（0 选区不显示无效"（0）"文案）。状态
  筛选**「全选／取消全选」双键保持不变**；筛选组合查询、全选范围、选区清
  空规则、空态区分与任务协调全部不变。

- **「人员名单」页操作层级优化（Owner 2026-11-30 需求，v2.9.27）**：操作
  栏按影响范围分级——**常用操作栏**＝新增人员（主操作）＋导入名单＋「名
  单管理」菜单（收纳「删除导入批次……」与「清空全部人员……」，不再以三
  个常驻红色实底按钮平铺；忙碌/无可删批次/空名单时对应入口禁用，菜单项
  禁用态有次要文字色样式）；**选区操作栏**（新增）＝仅有选中人员时显示
  「已选择 N 人」＋编辑＋上移/下移＋删除所选（N）（危险样式；数量与启
  用状态由选区唯一驱动，编辑/排序仅恰选 1 行且按边界置灰）。人员表格、
  复选框镜像、表头全选、批次筛选、排序与三种删除的既有处理路径/确认对话
  框/影响预览全部不变；批次删除对话框仍默认预选当前筛选批次；清空名单仍
  保留影响预览与知悉勾选门槛。QMenu 补充禁用项样式（集中式 QSS，双主题）。

- **「识别与复核」页批次与代际上下文整理（Owner 2026-11-30 需求，
  v2.9.26）**：页面标题与导航统一为**识别与复核**（原"数据处理中心"），
  UI 重组为两个清楚的区域——「**新建聚类**」（特征数据（识别批次）+
  人员名单范围 + 运行按钮 + 记录删除入口，两选择器只决定**新运行**的输
  入；删除入口 tooltip 与确认内容明确携带目标识别批次）与「**浏览与复
  核结果**」（聚类代际选择器 + 代内簇卡/照片墙 + 打开该代际终审工作台 +
  刷新）。**终审上下文以选中的聚类代际为权威**：页面可取得选中代际的完
  整 `FaceClusterRun`（id/识别运行锚点/参数快照），终审工作台按其识别运
  行锚定、首次打开即选中该代际（新增向后兼容参数
  `initial_cluster_run_id`；后续刷新保留用户当前选择）；建议生成的名单
  口径以**代际参数快照**为准——新增 `presentation/roster_snapshot.py` 四
  态解析（键存在且为 None＝全部名单；有效批次＝该批次；键缺失/不可解析/
  批次已删＝要求显式选择，绝不静默回落全部名单），对话框内有效快照显示
  只读来源说明、异常快照出现显式覆盖选择器并门控「生成建议」；对话框内
  切换代际随该代际快照重解析；快照异常不阻断只读浏览。聚类完成后刷新代
  际列表并**优先选中新创建的代际**（任务结果携带代际 id；手动刷新保留
  当前选择）；当前代际被删除后刷新回退到最新可用代际。新建聚类区的名单
  选择不再覆盖已有代际快照。样式沿用集中式 QSS 与既有 Token。

- **状态筛选控件按 Owner 指示改回「全选／取消全选」双键（v2.9.25）**：
  撤除 2.9.24 的「全部状态／按所选状态」互斥模式控件，状态轴语义改为由
  复选框勾选集直接驱动（复选框恒启用）——「全选」＝不限制照片状态、
  「取消全选」＝明确零结果（**2.9.24 核心语义保留**：零勾选绝不隐式回退
  全库）、部分勾选＝逐状态并集。筛选契约对象 `FilterState` 随之简化
  （`StatusFilterMode` 枚举退役，新增 `status_unrestricted` 派生属性，
  契约键全集 `ALL_STATUS_KEYS` 单源）；主窗口三态查询分支、统一清除、
  摘要（全选无状态段／部分列出剩余状态／零选表明"未选择（结果为空）"）
  与第 4 空态页语义全部保持。双主题探针：双键 132px ≤ 面板 248px。

- **照片库状态筛选语义重构（Owner 2026-11-29 需求，v2.9.24）**：状态轴改
  为互斥二态模式控件——「全部状态」（默认，不限制状态，复选框全勾选并禁
  用）／「按所选状态」（复选框启用，多选按并集查询）；**自选模式零勾选
  ＝明确零结果**（新增第 4 空态页「尚未选择任何状态」＋「显示全部状态」
  动作，只切回模式并保留人员/时间/批次条件），旧"全不选仍显示全部"的隐
  式回退全库契约退役。新增 Presentation 层筛选状态契约
  `FilterState`（人员/日期轴 + 状态模式 + 已选状态 + 零选显式标记）——
  主窗口查询三态分支只读显式字段，不再从空元组/None 的双义形状反推；
  自选零状态时状态计数仍按人员/日期轴查询（不回退全库计数）。**清除筛
  选统一入口**：人员 + 状态（模式与勾选）+ 日期 + 识别批次一次协调、单
  次刷新（FilterBar.clear 静默复位控件后单次发射；批次下拉复位并入窗口
  统一路径），筛选面板与空结果页的清除按钮同走该路径；切换筛选/批次时
  清空旧选区。摘要区分模式（全部状态无状态段；自选列出已选状态；零选
  表明"未选择（结果为空）"，绝不显示"未启用筛选"）并新增批次段（主窗
  口回填）。样式沿用集中式 QSS 与既有 Token（ROLE_SECONDARY 互斥按钮 +
  全局 :disabled 规则）。

- **工作台升级为可操作任务首页（Owner 2026-11-29 需求，v2.9.23）**：首页
  新布局＝标题/欢迎横幅 → 下一步操作卡（主按钮＋推荐原因说明，原因来自
  工作区指引而非仅 tooltip）→ 工作区状态卡（人员名单/照片库/待补特征/
  待复核/可归档五项现有快照事实，不新增总数查询）→ 五步流程卡（状态徽章
  ＝符号＋文字三分：已完成/待办/暂无）。主 CTA 恢复显示并成为全局唯一的
  下一步入口（推翻 2026-10-30「概览页 CTA 不显示」裁决）——照片库页头通
  用「下一步」按钮退役，该页仅保留照片库特有操作（空库扫描、筛选、批次、
  选区归档/删除）。步骤状态严格区分「已完成」与「暂无任务」：待复核/可
  归档为 0 不再误报完成（快照无法区分"均已处理"与"尚无结果"，文案如实
  呈现）；跳转类 CTA 文案纠偏（前往审核→前往识别与复核、前往归档设置→
  打开归档设置）；任务忙碌期间 CTA 禁用且快照刷新不会复活按钮；深浅色
  主题沿用集中式 QSS 与既有 Token（Badge/StatValue/Card 零新增选择器）。

- **主导航栏改版：五页面入口 + 底部独立设置（Owner 2026-11-29 需求，
  v2.9.22）**：主窗口侧栏重组为「品牌区（产品名）+ 五个页面导航项 + 底部
  设置按钮」——导航更名：工作台（原概览）、照片库、人员名单（原人员与
  分组）、识别与复核（原数据处理中心）、数据工具；页面导航行与页面栈
  一一对应，工作台下一步引导等程序化跳转同步更新。设置移出导航列表，
  固定侧栏底部（点击打开原设置对话框：不切页、不改导航选中态；`Ctrl+,`
  快捷键与任务忙碌置灰语义不变）。侧栏加宽至 200px，导航项高度规范
  42–46px（YaHei 9pt 实测 44px），新增品牌区、分隔线、悬停/按压/焦点/
  禁用态样式（沿用集中式 QSS 与主题 Token，深浅色双主题适配）。

- **重启生效设置项的「立即重启/稍后重启」弹窗（Owner 2026-11-25 需求，
  v2.9.21）**：保存设置时，仅当主题、匹配强度、最大工作线程数相对加载
  快照真实变更才弹出重启选择弹窗（列出变更字段标签）；「立即重启」以同一
  可执行文件与参数重启应用（开发态 `python main.py` 与打包 exe 同构）并退出
  当前进程，「稍后重启」仅关闭弹窗（默认焦点，非破坏性防误触）。旧的主题
  重启信息提示由本弹窗统一取代。

- **聚类与终审迁移数据处理中心 + 名单口径匹配（Owner 2026-11-22 裁决，
  v2.9.17，四阶段）**：
  - **阶段 1（聚类链携带名单口径）**：执行人脸聚类时可选**人员名单**——
    「全部名单」或指定导入批次；名单口径随聚类命令进代际参数快照（可回
    溯），聚类完成后的自动建议按同一名单口径执行（"点击时刻的选择"与
    "完成后的匹配"一致）；历史代际无快照键回落全库名单（回放兼容）。
  - **阶段 2（页面迁移）**：聚类与终审功能自「人员与分组」迁至「数据处理
    中心」——人脸聚类卡（特征数据下拉 + 人员名单下拉 + 运行/查看聚类结果
    /删除该运行记录）+ 聚类结果两级浏览；人员页回归纯名单管理（tab 壳撤
    除），匹配标记与统计面板锚点改为全库最新代际；簇导出职责并入「数据工
    具 · 导出数据」（页内导出入口撤除，摘要弹窗上移窗口层）；概览/工作区
    「review」下一步改跳数据处理中心。
  - **阶段 3（全部簇浏览）**：数据中心分组卡墙浏览口径从「仅已终审」升级
    为当前代际**全部簇**+指派状态标注（已确认/自动确认（待终审）/已建议/
    未匹配；人工簇标记忽略/陌生人优先）——机器结论仅作展示标注，归档支撑
    口径（confirmed 门）不变；墙面数据源改为簇成员明细。

### Fixed

- **交互逻辑全面审计修复（Owner 2026-11-23 全修，v2.9.19）**：全项目只读
  交互审计（三路并行+逐项复核）确认的 19 项缺陷全部修复——
  - 统计开关收起后不可见（QToolButton 未选中态渲染为全透明/白底白字，
    离屏像素取证）→ secondary 角色化；
  - 名单调序后照片库人员筛选下拉停在旧序 → 调序随顺序重填；
  - 数据中心页构造期读取失败逃逸阻断主窗口构建 → 降级到内联错误页；
  - 人员页选择语义：批次切换选中落错人/删除后选中留后继/refresh 多选塌缩/
    latest_generation 读取失败中断刷新；
  - 终审后人员页标记与数据中心卡片陈旧、代际下拉 findData 丢选择、缩略图
    墙不标被忽略照片；
  - 配对工作台按钮门控：生成建议空名单可用、确认/拒绝无选中也可用、批量
    通过空代际保持可用、忙时仍可写入建议 → 全部前置门控（含协调器准入）；
  - 按批次删除不预选当前批次（误删防护）；
  - 簇编号 0 基/1 基不一致 → 统一 1 基；空态与匹配/统计说明文案陈旧、全处理
    完毕仍指引「完成终审」→ 文案与指引同步；
  - 人员补全同名映射取首个 id → 重名附工号/部门后缀区分。

- **批次视图新增人员归属所选批次（Owner 2026-11-23 现象修复，v2.9.18）**：
  选中「来源批次」后点「新增人员」，新人此前显示为「手工新增」并落在全部
  批次视图末尾（批次视图中不可见）。现按 Owner 裁定修复：新人归属所选批
  次并插入**批次范围末尾**（全库顺序中该批次最后一员之后，尾部人员经单
  事务绝对重排顺移——批次成员在「全部批次」视图中始终连续）；批次视图
  立即可见于列表末尾、状态栏提示「加入当前批次」；空批次追加到全库末尾
  并归属该批次；所选批次不存在则校验失败不落悬空归属。「全部批次」视图
  新增行为不变（手工新增、排全库末尾）。

### Changed

- **匹配阈值改为「匹配强度」三档调节（Owner 2026-11-24 裁决，v2.9.20）**：
  设置对话框中的数值阈值控件（0.40）过于专业——替换为用户友好的三档
  下拉：严格（0.55，减少误配，可能漏配）/ 标准（0.40，推荐，当前默认）/
  宽松（0.30，提高召回，可能误配）。有效阈值由档位映射产生，重启后生效，
  同时覆盖样本匹配与 1:N 识别两条链路；旧库存的自定义数值按最近档位一次性
  迁移（杜绝双源）。`SuggestPairingsService` 新增 `sample_match_threshold`
  可选注入参数（缺省常量保持既有行为）。

- **数据处理中心展示形式二轮（Owner 2026-11-04）：树形改为两级浏览**——进入
  页面只展示分组（文件夹卡片墙，不含照片）；点击分组进入组内**照片缩略图
  墙**（复用照片库 PhotoWall 管线：PhotoListModel + PhotoThumbnailDelegate
  + 缩略图缓存 + 状态角标）；点击缩略图打开详情对话框看高清（按需加载）。
  导出语义不变（当前代际全部簇）。

### Fixed

- **数据处理中心树行左侧出现系统色竖条（实机截图取证）**：Win11 原生样式对
  选中/current 行在行左缘 branch 沟槽绘制**系统 accent 色**圆角指示条（Owner
  机器系统 accent 为紫色）——该位置在条目矩形之外，委托与 ::item QSS 均不可
  达。治理：树改为只读浏览语义（点击即清 current、NoSelection、NoFocus），
  原生指示条无从谈起（无交互渲染 0 紫像素实证）；行悬停反馈由委托自绘品牌
  蓝圆角底补足。

### Removed

- **审核中心页面与审批队列（2.9.16，Owner 裁决：批量确认已覆盖其职责）**：
  `ReviewCenterPage`/`ReviewPreviewDialog`/`ReviewController` 及其测试整体
  移除；导航入口更换为数据处理中心。「待审核」数据口径与概览页审核步骤卡
  保留（仍是数据事实）；`IdentityDecisionService` 不动（指定人员归档链仍在
  使用）。特征引导链的"review"下一步现指向「人员与分组」（终审动作所在页）。

### Added

- **数据处理中心（2.9.16，替代审核中心）**：导航第 3 页更换为数据处理中心——
  人工终审通过（最新指派行 `status=confirmed`）的簇以**树形文件夹**列出
  （簇=文件夹节点带照片数、照片=子行、双击照片开大图），代际下拉默认最新
  聚类代际；**按簇导出**：每个簇复制为一个文件夹（`簇NN_人名/`，Windows
  文件名净化），照片复制不移动、目标已存在即跳过（幂等续导）、计划内撞名
  协商 `.dup-N`、逐项失败不中断整批，导出走后台任务并在完成时弹摘要。
- **照片库选中态可视化**：选中缩略图增加内缘描边（跟随系统主题高亮色）与左上角
  勾选章（几何绘制对勾，不依赖字体），选中文件名沿用高亮文本色——三重反馈使
  选中状态在任意主题/平台下清晰可辨；无缩略图的异常行按文档化降级处理。
- **照片库多选操作入口**：「全选」按钮常驻（作用于当前筛选结果，0 选区时也能
  建立首次选区）；「清除选择」按钮在有选区时出现；选择操作靠左、业务批量动作
  （归档所选/移除登记）右对齐分组。
- **拖拽框选矩形可见反馈**：照片墙开启框选矩形显示（框选能力本就存在，
  此前拖拽选区无任何视觉反馈）。
- **审核中心固定页面**：「审核待处理识别结果」由模态弹窗改为导航内常驻页面
  （业务语义不变：D-1 身份选择器、通过/拒绝/全部通过、空队列保持可检视）；
  页面顶部新增身份建立路径引导条（冷启动配对工作台 vs 本页个别处理）并附
  「前往人物配对工作台」跳转；动作按钮在任务运行期间置灰，审核后照片墙
  即时刷新。
- **审核双击查看高清图**：审核列表双击待审核项直接打开该照片的高清预览
  （打开即自动受控解码，复用照片详情的 EXIF/DPR/竞态防护）。
- **高清审片闭环**：审核高清预览内新增「上一张 / 下一张」侧边导航
  （←/→ 键等价，导航即重启受控解码）与「通过本条 / 拒绝本条」（按单条
  待审核结果操作，身份取页面当前选择器并只读展示，未指定身份有确认
  告警）；审核后停留原地、按钮转已处理态，由人工继续导航。
- **预览内指定人员**：审核高清预览的身份选择由只读展示改为可直接下拉
  改选（初始值为页面选择器当前值，改选后按新身份提交并回写页面选择器，
  连续双击时身份保持连续）。
- **身份下拉智能搜索与放大**：审核中心两处身份选择（页面与高清预览内）
  支持输入搜索，按名称智能排序（与筛选栏人员搜索同一套逻辑），并放大
  下拉右侧的展开按钮。

### Fixed

- **照片详情大图模糊**：预览数据源由 256px 缩略图放大改为用户点击【查看大图】后
  异步受控解码原图（640×480 逻辑包围盒 × 设备像素比、保持宽高比、
  **EXIF 旋转照片按转置后尺寸推导，方向正确且完整显示、不被包围盒裁剪**；
  中文路径可用；小尺寸原图不放大解码）。加载失败保留缩略图并轻提示；对话框关闭
  与过期请求结果无竞态。打开详情默认不读取原图，照片墙缩略图管线与业务链路不变。

## [2.8.1] - 2026-09-30

> 2026-09-30 owner 裁决切版：v2.8.0（2026-09-13）之后 64 个提交的主要变更——
> 「人员名单导入与人脸分组匹配」阶段 A–F 全部实施完成（业务基线见
> `docs/business-baseline/`）、全面工程健康体检整改链（Stage 10–13D）与
> Stage 14 跨平台 CI 收口。tag / GitHub Release / 安装包产出为 owner 后续操作。

### Added

- **两段式人员导入**（阶段 A）：选文件先解析为可编辑草稿（编码自适应、字段映射、
  拆分建议、冲突分类），经「导入预览与确认」核对/编辑/拆分后才写入正式人员名单；
  取消不写库、草稿可回溯。名单顺序（roster_order）随确认持久化（migration 003）。
- **「人员与分组」页**（阶段 B）：名单可编辑列表（新增/编辑/删除、拖拽行或上移下移
  调整顺序并即时保存）、来源批次回看；主导航 5→6 项。
- **可追溯识别运行**（阶段 C）：识别以"运行"为单位记录逐脸证据（检测框、质量分、
  特征向量，migration 004/005），支持重跑与仅重试失败照片；同一运行的历史保留。
- **人脸聚类**（阶段 D）：两段式聚类（贪心候选 + 层次合并，阈值 0.5/0.4），聚类结果
  按拍摄时间排序并可查看成员明细（migration 006）。
- **配对工作台**（阶段 E）：聚类组 → 人员的建议/确认/拒绝/解除；已确认人员的样本库
  会自动生成相似度建议（多样本最大余弦 ≥ 0.40，仅作建议、仍需人工确认）；确认后整组
  成员沉淀为人员样本库（migration 007），并在识别结果中生成可直接归档的归属。
- **历史数据与运维**（阶段 F）：历史人员一次性回填（幂等）、失败照片重试入口、
  失败清单导出；归档记录补充人员身份列（migration 008）。

### Changed

- **归档去重语义**：由"每张照片全局只归档一次"改为**按（人员, 照片）判定**——
  同一张照片可分别归入多个被确认归属的人员目录；重名人员互不干扰，人员改名后
  不会重复归档（E-SG-6 + BLK-1）。
- **置信度语义三态化**（BLK-5）："无相似度证据"（位置配对/人工指派）不再显示为
  0.0，明确表达为"无证据"；数值置信度 = 真实余弦相似度。
- **人工身份即最终结果**（D-1）：审核批准时可直接指定/修改人员身份；未指定身份的
  批准会明确提示"该结果暂不可归档"，不再静默产出无法归档的记录。
- **匹配阈值统一为 ≥ 0.40**（D-2，含等号命中）。
- **应用层文件访问改为能力端口**：归档复制/目标校验、名单批次哈希、失败清单
  导出现在经业务语义端口完成（应用层只表达"做什么"，实现位于基础设施层）；
  对用户行为、归档一致性与冲突策略无变化。

### Fixed

- **归档原子复制**：归档文件复制改为经临时副本原子落位——进程中断不再
  在目标位置遗留半写文件（此前该形态会被标记为"已跳过"成功态并锁定
  重新归档）；中断后重试可幂等收敛。
- **取消响应延迟修复**：识别运行取消后不再把剩余已排队的照片全部跑完
  （此前千张级批次取消需等待约 1 分钟）；取消后未开始的条目立即跳过、
  进行中的条目完成当前单张即停止，已完成部分照常保留，可重试续跑。
- **聚类时间排序接缝修复**：识别运行快照此前未携带照片拍摄时间，聚类排序在真实
  链路中退化为创建顺序；现快照携带 captured_at，按最早拍摄时间排序真实生效。
- **跨平台视觉回归探针修复**：UI 视觉系统的渲染探针此前要求按钮采样像素与期望
  颜色逐位相等，该断言只在 Windows 渲染路径下成立（Linux/macOS 原生样式会按平台
  调制明暗但保留色相），导致首次 Linux/macOS CI 运行失败；探针已收敛为平台无关
  视觉契约（无文字按钮内区多点采样、相对活调色板的色相族/饱和度/明度窗口、与
  普通按钮的饱和度差），回归防御不降级（规则删除、整表被拒、与普通按钮无异仍会
  被捕获）。
- **识别结果状态值构造时校验**：`RecognitionResult` 只接受域枚举状态（此前
  dataclass 不强制类型，非法状态可直达数据库）。
- **归档冲突策略执行器防御纵深**：未知策略不再静默落入复制分支（等同未授权
  覆盖已有目标），改为该项失败并给出原因。

### Docs

- 覆盖率基线改为可复现声明（命令 / 测量范围 / 包含与排除 / 分子分母 / CI 门禁命令）。
- 移除空置的 `common/` 包并同步架构规则（零代码行为变化）。
- 业务基线入库 `docs/business-baseline/`（Stage1–3 现行有效 + Stage4 冻结审查链）；
  `.ai/` 状态文档恢复与代码一致；架构决策补登记 ADR-042~046；依赖矩阵对齐实际架构
  与守卫测试（v1.2.0）。

## [2.8.0] - 2026-09-13

Windows desktop delivery round (ADR-031 plan B triggered): the app is now
installable without a repository checkout, and the macOS scan-stability
investigation concluded with an in-repo fix.

### Added

- **Windows installer**（Windows 安装包，ADR-031 方案B 落地）: PyInstaller
  onedir bundle wrapped in a per-user Inno Setup installer — no admin rights,
  user data untouched by upgrades or uninstall. Released as two artifacts:
  an online installer and an offline installer with the buffalo_l model pack
  bundled (sha256-verified at build time).
- **`download-models` CLI**: fetches and verifies the recognition model pack
  into the configured model directory (sha256 fail-closed) — packaged builds
  gain first-run model acquisition without a repository checkout.
- **Frozen-build adaptations**: Alembic migrations bundled with the
  executable (frozen-aware runner), model directory anchored to the install
  location — packaged apps are fully self-contained.

### Fixed

- **Offline-installed models were ignored**（离线模型被无视，真机验收发现）:
  two stacked defects made the offline installer's bundled models invisible.
  First, the model zip has a top-level `buffalo_l/` folder, so extraction
  double-nested it (`models/buffalo_l/buffalo_l/*.onnx`); extraction now
  flattens the pack. Second, insightface appends its own `models` segment
  below the root it is given, so it searched `models/models/<pack>` and
  silently downloaded from GitHub (unverified) instead of using the
  installed copy; the loader now passes the parent directory. Installed and
  `download-models`-fetched packs are found without any network access. The
  pack-availability check now requires actual onnx files (misplaced layouts
  fail loudly with actionable guidance instead of a confusing downstream
  error).
- **macOS scan stability**（macOS 扫描稳定性，ADR-041）: directory
  enumeration and path resolution for photo scanning moved to the UI thread
  (a ~0.1 s one-shot per 2,000 files before the background pipeline takes
  over). This reduces the intermittent native segfault exposure on macOS
  arm64 (investigated as LIMIT-006; independent of the enumeration API,
  PySide6 version, thread type, and stack size). macOS remains
  **experimental support** — see the user-guide known-issues section.

### Internal

- **LIMIT-006 investigation record**: five experiment rounds excluded the
  enumeration API, the PySide6 version, the worker thread type, and the
  thread stack size — the residual crash requires a background thread doing
  native calls while the main thread runs the Qt event loop on macOS
  runners, faulting below Python frames. Full record in KNOWN_ISSUES.md;
  upstream issue draft kept at
  `docs/archive/development/limit006-upstream-issue-draft.md`.
- **CI self-healing**: pytest retries once-per-run SIGSEGV flakes (exit 139)
  up to 3 times on runner environment drift; real assertion failures still
  fail fast. Failed test names and native stacks surface as public
  annotations.
- **Coverage gate**: CI (Linux job) enforces `--cov-fail-under=90`.

## [2.7.0] - 2026-09-12

Phase G operator round: the CLI now covers the entire pipeline, the archive
root leaves `.env`-only configuration, and the photo wall reads at a glance.

### Added

- **`recognize` CLI**: headless face detection/recognition/matching over
  registered photos — same resume semantics as the UI (only photos without a
  recognition result by default; `--all` re-matches, `--limit` caps the
  batch), friendly guidance when the model pack is missing. The CLI now
  covers the entire pipeline: import-people → scan → recognize → review →
  archive → export.
- **Archive root in Settings**（归档根目录进设置）: the settings dialog
  gains an archive-root field (folder picker); a saved preference overrides
  `ARCHIVE_ROOT` from `.env`, and when neither is set the archive entry keeps
  its honest "not configured" guidance. FEAT-14's last real gap closed.
- **Photo wall status badges**（照片墙状态角标）: every thumbnail carries a
  corner badge — 待审核 / 已通过 / 已拒绝 / 未匹配, with `· 已归档` appended
  for archived photos — so the recognition workflow is readable at a glance
  from the wall itself.

### Internal

- **LIMIT-006 D-3 experiments**: a dedicated macOS job runs the 2000-file
  scan stress through a real QThreadPool **without qtbot** — it passes
  stably, narrowing the intermittent native segfault to the qtbot
  main-thread wait interaction. `PYTHONFAULTHANDLER` is always on in CI, the
  darwin skips carry a `PA_ALLOW_LIMIT_006=1` evidence-collection override,
  and a consecutive-pass streak counter tracks the downgrade criterion.
- **Coverage gate**: CI (Linux job) enforces `--cov-fail-under=90`; local
  baseline is 93%.
- **Architecture layer boundaries** are enforced by permanent AST-based tests
  on every push (health-check T-1).

## [2.6.0] - 2026-09-12

Post-release hardening round: the audit backlog closed completely (plugins
reach users, parallel matching stops losing batches on crashes, thumbnail
cache and model-digest debt cleared) and two operator-facing capabilities
land — the "未匹配" filter and a legacy-database migration command.

### Added

- **Plugin directory loading**（插件目录生产接线，ADR-038）: set
  `PLUGINS_DIRECTORY` to a folder of plugin modules and startup runs the full
  chain — discover, enable, mount one toolbar action per plugin action.
  Opt-in by design (plugins are trusted Python code); load/enable failures
  are isolated per plugin and never block the app.
- **`migrate` CLI**: copies a legacy CWD database (`data/photo_archiver.db`)
  into the anchored user-data location via a `VACUUM INTO` consistent
  snapshot — dry-run by default, copy-not-move, and it safely takes over a
  bootstrap-created empty target. The startup migration hint now points at
  it.
- **`cleanup-thumbnails` CLI**: removes orphaned thumbnail cache entries
  (content-addressed entries only — foreign files are never touched);
  dry-run by default.
- **"未匹配" filter**（未匹配筛选）: the status filter now offers an
  `未匹配` option backed by the ADR-036 D6 sentinel — the photo wall shows
  only photos that have no recognition results yet (real SQL LEFT JOIN …
  IS NULL push-down).

### Fixed

- **Parallel matching no longer loses the whole batch on a crash**（ADR-037）:
  recognition results flush every 50 aggregates instead of one giant
  end-of-run write — the crash window shrinks from the full batch to at most
  49 computed results (closes the last 2026-09-10 health-check finding
  affecting the recognition pipeline).
- **antelopev2 model digest pinned**: the fail-closed download script now
  verifies the alternate pack against a digest computed from the canonical
  release archive (previously only buffalo_l was pinned).

### Internal

- Layer boundaries are enforced by permanent AST-based tests on every push
  (health-check T-1); shared SQLite test fixture; Linux CI one-off native
  crash (run #65) was a runner flake — re-run green.

## [2.5.0] - 2026-09-12

Phase F correctness closeout (ADR-035/036): the library survives hostile
filenames and linked directories, filtered results stop duplicating rows,
long tasks became cancellable, and the CLI reaches parity with the GUI —
including the same startup-backup safety net.

### Added

- **CLI parity**（CLI 对等）: `import-people` brings the Excel/TXT people
  import pipeline to the command line; `export` writes xlsx/csv/html with
  `--scope filtered` driven by `--status` / `--person` / `--captured-from` /
  `--captured-to`. Both run through the same Application services as the UI.
- **CLI startup backup**: write-capable CLI commands now take the same
  `VACUUM INTO` snapshot as the GUI before touching the database (best-effort,
  never blocks the run) — revised the documented "CLI skips backup" behavior.
- **"未匹配" filter sentinel**: `PhotoSearchCriteria` accepts an `UNMATCHED`
  sentinel so "photos with no recognition results at all" can be selected
  programmatically (LEFT JOIN … IS NULL push-down; not yet a UI radio).
- **Coverage visibility**: pytest-cov added as a dev dependency; baseline
  recorded at 92% line coverage (no gate enforced yet).

### Fixed

- **Filtered results no longer duplicate rows**: a photo with several faces
  (multiple recognition rows) appeared once per row in person/status-filtered
  lists — the recognition JOIN is now DISTINCT.
- **Windows reserved filenames**（Windows 保留名）: person names like `con`
  and source files like `nul.jpg` made archiving fail systematically. The
  three naming segments are now sanitized (illegal characters and control
  characters → `_`, trailing dots/spaces removed, reserved device names
  prefixed with `_`); sanitized values are what previews and records show,
  and each replacement leaves a warning in the log.
- **Scanner link-loop guard**（扫描环防护）: scanning no longer follows
  symlinked or junctioned directories (realpath loop detection + depth cap),
  so a self-referencing junction can neither recurse out of control nor
  register the same photos twice. Discovery itself got ~6× faster on a
  2000-file tree by switching from `glob("**/*")` to iterative `os.scandir`.
- **Cancellable import & export**: cancelling an import no longer leaves the
  UI stuck at "Cancelling …"; exports can be cancelled cooperatively at task
  boundaries. Terminal events now also clear the window's active-run handle.
- **README contradictions removed**: the stale "待实现" section that listed
  finished steps (Export, Plugins, Alembic) is gone; test counts now point to
  `.ai/PROJECT_STATUS.md` instead of an outdated snapshot.

### Changed

- The people-file picker now also lists `.xlsm` (the reader always supported it).
- Review rows display the photo file name and person name instead of bare
  UUIDs; a deleted person renders as 未知人员.
- The photo wall shows an empty-state hint when the library (or the current
  filter) has no rows.
- The settings language dropdown is annotated as Out-of-Scope instead of
  silently doing nothing.

## [2.4.0] - 2026-09-08

Library management (Phase E, ADR-034): the photo library is no longer
append-only — photo and person registrations can be removed safely,
duplicate groups can be disposed of, and re-scans now reconcile changed
files. Every deletion is preview-confirmed, transactional, idempotent and
audit-logged; disk files are never touched, and the startup backup remains
the recovery path.

### Added

- **Delete photo registrations** (删除登记): multi-select photos in the wall
  and remove their registry entries. The confirmation dialog previews the
  cascade (recognition results and archive records removed with the photo)
  and explicitly states that disk files are never touched. Idempotent —
  ids that are no longer in the library are skipped.
- **Delete persons** (删除人员): pick a person from a dropdown with a live
  cascade preview. Face embeddings are removed with the person, their
  recognition results stay but lose their attribution (rendered as
  "未知人员"), and all of the person's photos — and disk files — are
  preserved.
- **Duplicate disposal** (按建议处置): the duplicate report now offers a
  dispose action. Each group keeps its earliest-registered photo (id as the
  deterministic tiebreak) and the rest of the registrations are removed
  after a second confirmation; the executor re-validates every id against
  the current proposal so keepers and unique photos can never be removed.
- **Rescan reconciliation** (重扫对账): re-scanning a folder detects changed
  files — strong comparison by content hash, falling back to modification
  time + size for legacy registrations without a hash — and refreshes their
  metadata through the new `PhotoRepository.update_metadata`. Snapshot
  columns (captured_at, created_at) are never rewritten. Scan output now
  reports `updated=<n>` alongside registered/skipped.
- **`prune-missing` CLI**: list registry entries whose disk file is gone —
  dry-run by default, printing the expected path for each entry.
  `--execute` removes those registrations. Files that disappear are never
  deleted from the library automatically during scans (protecting against
  unmounted drives), and unresolvable relative paths are conservatively
  skipped.

### Changed

- `python main.py scan` output now includes `updated=<n>` (rescan
  reconciliation count).
- The duplicate report dialog is no longer strictly read-only: with the
  disposal use case wired it offers the dispose action described above;
  without it (legacy/CLI wiring) it stays read-only.

## [2.3.2] - 2026-09-06

Desktop-review fixes: photo-wall layout, reliable filter placeholder, and
the EXIF capture-time correction for real camera photos.

### Fixed

- **EXIF capture time for real camera photos (ISSUE-019)**: the metadata
  reader only looked at tag 36868 in the IFD0 top level, while the EXIF
  standard places DateTimeOriginal(36867)/DateTimeDigitized(36868) inside
  the Exif sub-IFD — real camera/phone photos silently fell back to the
  file modification time, so archive date bucketing and date filters used
  the wrong date. The reader now resolves, in order: sub-IFD
  DateTimeOriginal → sub-IFD DateTimeDigitized → IFD0 top-level 36868
  (legacy compatibility) → mtime. Photos already registered keep their
  stored captured_at (no backfill); new scans get the true capture time.
- **Person filter placeholder was never drawn**: the editable person
  combo's "全部人员" hint was not rendered by the Windows style; it is now
  carried by the internal line edit and displays reliably (owner-verified
  on the real desktop).

### Changed

- **Photo grid layout**: the photo list switched from one giant thumbnail
  per row to a wrapped multi-column photo wall (~160 px cells with the
  file name beneath); the delegate cell size is constant so the layout
  stays stable while thumbnails load asynchronously.

## [2.3.1] - 2026-09-05

Desktop UI polish (owner-directed rounds after v2.3.0): Chinese
localization, a production-only toolbar, and a searchable person filter —
folded into v2.3.1 per owner decision (no separate version).

### Changed

- **Settings dialog**: the Theme and Language dropdowns now show Chinese
  labels (跟随系统 / 浅色 / 深色; 跟随系统 / 中文 / 英语) while their stored
  contract values (`system` / `light` / `dark`, `system` / `zh` / `en`) are
  unchanged — persisted preferences stay compatible.
- **Qt standard texts localized**: the app installs PySide6's bundled
  `qtbase_zh_CN` translation at startup, so standard buttons (保存 / 取消 /
  确定 / 关闭) and system dialogs (file pickers) render in Chinese. If the
  catalog is missing the app logs a warning and falls back to English.
- **Searchable person filter**: the person dropdown accepts typing — the
  completion list filters instantly with smart ranking (exact match →
  prefix → contiguous containment by leftmost position → in-order
  subsequence by smallest window span; e.g. "ab" ranks `ab`, `abxxx`,
  `xabx`, `xxab`, `axbx`, `axxb`). Typing alone never changes the filter —
  picking an entry (dropdown or completion) applies it; Clear resets.
- **Filter dropdowns show only real options**: the status dropdown lists
  待审核 / 已通过 / 已拒绝 and the person dropdown lists imported people —
  no more "全部" / "全部人员" entries inside the list. An unselected combo
  (grey placeholder text in the closed box) means "no constraint on this
  axis"; the Clear button returns both axes to that state. Filter semantics
  are unchanged (unselected = full listing).

- **Chinese desktop UI**: all user-visible text across the main window
  (toolbar, filter bar, status bar) and every dialog (import, scan, review,
  archive preview, export, settings, duplicate report, plugin report) is now
  Chinese. Logic identifiers (worker task names, enum and strategy values)
  are unchanged — only display text moved. All strings live in a single
  catalog (`presentation/ui_text.py`), prepared for future translation
  (ui-rules §24).
- Conflict-strategy and status filter options now show Chinese labels;
  the underlying contract values (`skip` / `overwrite` / `rename`,
  `pending` / `approved` / `rejected`) are unchanged.

### Removed

- Example plugins are no longer auto-loaded into the production toolbar
  ("Say Hello" / "Import People (Demo)" / "Stats Report" no longer appear in
  the main window). The plugin mechanism is fully retained as an external
  extension point (`PluginRegistry.load_from_path`); the example files stay
  in `examples/plugins/` for developer reference.

## [2.3.0] - 2026-09-02

Data-safety floor, runtime correctness, and flake elimination
(health-check-derived phases A/B/C + release engineering form-1; owner
authorized per phase, decisions D-B1~D-B8 and D-0 recorded in
`.ai/PROJECT_STATUS.md`).

### Added

- **Data-safety floor (Phase B)**: WAL journal mode + 5 s busy_timeout on
  every connection (a long scan no longer blocks concurrent review writes);
  startup integrity gate — a corrupted database fails fast with Chinese
  recovery guidance instead of a traceback (never rebuilt or swapped);
  `VACUUM INTO` snapshot backup on every GUI start (3 rolling copies in
  `data/backups/`); people import is batch-atomic (500 rows/batch — a crash
  leaves only fully committed batches) with identity-less rows deduplicated
  by name + department.
- **Model supply-chain pinning (P0-8)**: the buffalo_l release zip SHA-256 is
  pinned (`EXPECTED_SHA256`); CI dropped `--allow-unverified` and now fails
  closed on any mismatch.
- **Launch path warnings (P0-9)**: relative configured paths (database /
  models / outputs / logs) log a warning with the resolved absolute location
  at startup — launching from a different directory no longer silently
  switches databases unnoticed.
- **Thumbnails in the photo list**: a delegate now renders the cached
  thumbnail per row (previously generated but never displayed).
- **Plugin actions in the toolbar**: the example plugins' actions actually
  load and appear (a path bug had silently skipped them).
- **Excel people import**: `.xlsx` workbooks are routed to the openpyxl
  reader (previously parsed as text); the picker no longer advertises the
  unsupported legacy `.xls`.
- **Atomic exports**: CSV/XLSX/HTML exports write via a temp file and
  atomic swap — an interrupted export leaves the previous file intact.

### Fixed

- **Model download TLS (clean Windows)**: the downloader passed no SSL
  context, so CPython's default CA loading applied — on a clean Windows
  machine (no issuer for the github.com chain) the model bootstrap failed
  with `CERTIFICATE_VERIFY_FAILED`. The TLS context is now anchored to
  certifi's CA bundle (certificate and hostname verification stay fully
  enabled), and certifi is a declared runtime dependency so a clean machine
  always has the bundle.
- **Terminal events lost to late signal wiring (macOS CI race)**: a task
  that terminated between the executor's `submit()` and the view's signal
  wiring fired its terminal event with zero receivers connected — the UI
  never learned the task ended and the affected action stayed disabled
  forever (surfaced as the export e2e 15s timeout on macOS CI). The worker
  runnable now retains its terminal event, and all four connect sites
  replay it right after the wiring completes.
- **Scan cancellation**: cancelling a scan now resets the UI to the
  cancelled state (previously stuck at "Cancelling ..."), and a second scan
  cannot start while one is running (single-flight guard on controller and
  UI levels).
- **Plugin loading**: the toolbar plugin directory anchor pointed at a
  nonexistent path, silently skipping the whole plugin UI chain.
- **To date-picker placement**: the filter bar's To edit was never added to
  the layout and floated over the Person axis, blocking its clicks.
- **Person filter order**: the people dropdown ordered same-batch imports
  randomly (UUID tiebreak); ordering is now deterministic (creation time,
  then name).
- **Match e2e test stability**: the two real-thread-pool match e2e tests
  poll the single-flight guard release instead of asserting immediately
  after the terminal signal (robust to cross-thread delivery ordering). The
  underlying guard-race was subsequently root-caused as a real production
  race and fixed via terminal-event replay (see above).

### Changed

- Export file picker no longer advertises legacy `.xls` (openpyxl cannot
  read it); tests and CI run the model download with pinned-digest
  verification (no escape hatch).

## [2.2.0] - 2026-08-29

Dead-weight model removal in the recognition pipeline (phase7 / ADR-033;
three pre-gate decisions confirmed 2026-08-29, all option A).

### Performance

- **~2× end-to-end recognition throughput**: the buffalo_l pack's two landmark
  models (1k3d68 + 2d106det, 35.4 ms/photo) and genderage (9.8 ms/photo) were
  pure dead weight — zero consumers in the codebase (grep-verified; the
  `Person` domain entity has no gender/age fields). The loader now passes
  `allowed_modules=("detection", "recognition")`, so `FaceAnalysis` loads and
  runs only the detection and recognition models (3 fewer ONNX sessions,
  faster startup; every photo skips ~45 ms of dead inference).
- Re-benchmarked full grid (`tools/bench_recognition.py`, same machine as the
  phase6 baseline): 2,600-photo serial 656.94 s → 332.02 s (**1.98×**);
  production 4-worker 5.06 → 11.22 photos/s (**2.22×**); 600×4 2.45×. Every
  cell 100% results / all PENDING — output equivalence invariants hold
  (bbox/kps/embedding byte-identical). Remaining non-inference segments
  (~38 ms/photo) deliberately deferred (ADR-033 W2-3=A).

## [2.1.0] - 2026-08-29

Recognition-pipeline throughput hardening round (phase6; five pre-gate
decisions recorded 2026-08-28, all per default recommendation).

### Added

- **Batched persistence**: `RecognitionRepository` gains `add_many` — the
  SQLite implementation commits a batch in a single transaction (round trips
  O(N) → O(1)); the in-memory implementation stays per-item equivalent.
- **Benchmark tool** `tools/bench_recognition.py`: library-scale × worker-count
  grid (100/600/2600 × 1/2/4) driving the real InsightFace adapters and the
  real `MatchPersonsService` path; baseline numbers recorded in its docstring
  (anti-regression convention, same as `bench_plugin_search.py`).

### Changed

- **Parallel recognition analysis**: the per-photo inference stage of
  `MatchPersonsService` now runs on a thread pool (reusing `MAX_WORKERS`).
  The parallel section is restricted to pure inference (detect+embed+cosine
  match); persistence stays on the main thread. Results are field-for-field
  equivalent to the serial path (locked by new equivalence tests); progress
  reporting semantics and per-photo failure isolation are unchanged, and the
  `max_workers=1` path is byte-for-byte the previous serial behavior.
- Measured scaling is modest (1.28× at 4 workers on the 2,600-photo CPU
  baseline): the onnxruntime session's internal intra-op pool already
  saturates cores during a single call, so worker threads mostly overlap
  Python-side overhead. Batch inference (phase6 §8 A-2=B) is the recorded
  follow-up candidate for real throughput gains — pending owner decision.



## [2.0.0] - 2026-08-27

Breaking release executing the destructive window scheduled by ADR-030
(one-version deprecation grace promised by ADR-026 has elapsed).

### Removed (**BREAKING**)

- **Plugins: legacy `enable(context)` signature support dropped.** The plugin
  registry no longer detects or dispatches the deprecated one-parameter
  `enable(context)` signature. External plugins must implement the standard
  `ContextAwarePlugin` lifecycle (`set_context(context)` + no-arg `enable()`)
  or a plain no-arg `enable()`.
  - Impact: plugins still carrying the old signature with a required positional
    parameter fail to enable and are skipped with a logged error while the host
    keeps running; plugins whose old signature merely defaults the parameter
    (e.g. `context=None`) still enable through the no-arg call but receive no
    host context (misbehavior surfaces at execute_action time).
  - Migration guide: `docs/development/plugin-guide.md` §6.
  - Zero production/example consumers were affected (grep-verified, ADR-030).

### Changed

- Version chain bumped to 2.0.0 (`pyproject.toml`; `.env.example` example).

## [1.0.0] - 2026-08-25

First official release. Includes the complete 15-step product roadmap,
the Phase B business enhancements (B1–B5) and post-completion hardening
phases 0–4 (ADR-024 through ADR-030).

### Added

- **Desktop workbench** (PySide6): people import, recursive folder scan with
  thumbnail list, review dialog, archive preview, duplicate report, export
  dialog and settings (theme / language / match threshold / max workers,
  persisted via native QSettings).
- **Face pipeline**: InsightFace detection → embedding → 1:N Top-1 matching
  with a user-review lifecycle (`pending / approved / rejected`) and atomic
  persistence.
- **Archiving engine**: Planner → Plan → Executor split with dry-run mode,
  EXIF-based `{ARCHIVE_ROOT}/{person}/{date}/{file}` target paths and conflict
  strategies (`skip` / `overwrite` / `rename`).
- **Duplicate detection** via SHA-256 content hash with grouped read-only
  reporting and an idempotent one-time backfill CLI subcommand.
- **Search & filtering** pushed down to SQL (person / review status /
  capture-date range) with an in-memory parity implementation.
- **Export** to Excel / CSV / HTML across selectable data scopes.
- **Plugin system**: sandboxed-by-convention `PluginContext` facade
  (search_photos, detect_duplicates, import_people), ContextAwarePlugin
  lifecycle, structured plugin reports and three example plugins
  (hello, stats report, import demo).
- **Schema migrations** managed by Alembic from an empty stamp through full
  DDL ownership; structured Loguru logging; pydantic-settings configuration.
- **CI**: three-OS pytest matrix with model-pack cache, AI/UI non-skip
  assertions, plus a tag-triggered release pipeline building sdist & wheel.

### Changed

- Plugin photo queries resolve recognition statuses in ONE batched repository
  round trip instead of per-photo lookups (measured 18.2× faster on a
  2,600-photo library; ADR-029).

### Deferred by decision

- Export plugin write capability was closed as YAGNI (ADR-030); the host
  approval gate stays deferred until a high-risk plugin write use case
  appears. (The `enable(context)` removal once scheduled here was executed
  in v2.0.0 — see the [2.0.0] section above.)
