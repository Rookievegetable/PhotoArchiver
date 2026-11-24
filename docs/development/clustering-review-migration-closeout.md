# 聚类与终审迁移数据处理中心 + 名单口径匹配——实施与验收记录

> 日期：2026-11-22/23
> 分支：`ui/consistency-refinement`
> 基线：`5cd848c`
> 状态：四个实施阶段已提交（`e20f82d` → `c051d09` → `4831672` → 版本/文档收尾）；自动化门禁全绿；真实数据桌面人工验收待 Owner。

## 1. 批准范围

Owner 2026-11-22 提出两项修改目标并经三问裁定（AskUserQuestion 记录于任务计划）：

1. **页面迁移**：聚类与终审功能自「人员与分组」迁至「数据处理中心」；原数据处理中心功能与数据工具合并。裁定＝A 方案——全部簇浏览留数据中心（分组卡墙扩展为全部簇+指派状态），簇导出职责并入数据工具（导出数据弹窗已覆盖同管线）。
2. **名单口径匹配**：聚类与终审界面支持选择特征数据与人员名单；执行人脸聚类时将特征数据与对应名单相匹配。裁定＝「全部名单 + 各导入批次」下拉（复用既有 `source_batch_id` 圈人机制，零迁移零新表）。
3. **终审形态**：保留 `ClusterResultsDialog` 配对工作台对话框（行为零回归）。

匹配语义边界（全程未动摇）：匹配＝生成配对建议（suggested/auto_confirmed），正式归属仍须经人工终审确认（`PROJECTION_SUPPORT_STATUSES = {confirmed}` 归档门不变）。

## 2. 分阶段提交

| 阶段 | 提交 | 主要内容 |
|---|---|---|
| 1 名单口径进聚类链 | `e20f82d` | `StartClusteringRunCommand.roster_batch_id`（None=全库名单）随 `parameters` 快照落库；控制器透传；聚类完成自动建议按命令快照口径执行（点击时刻选择与完成时匹配一致性由快照保证）；批次空名单跳过文案；历史代际回放兼容（缺键/损坏值回落全库名单，不阻断匹配）。 |
| 2 聚类卡迁移 | `c051d09` | `DataProcessingPage` 升级为聚类与终审工作台（特征数据+人员名单双下拉、三按钮、匹配口径提示语；两行布局规避 1200px 最小宽度破限）；人员页回归纯名单管理（tab 壳撤除、构造参数缩减）；匹配标记/统计锚点改**全库最新代际**（`RosterClusterStatsService.latest_generation`）；主窗口接线随迁（入口/CTA/刷新/忙碌/记录清理联动）；簇导出摘要上移窗口层。 |
| 3 全部簇浏览 | `4831672` | 新 DTO `ClusterCardView`；`ClusterResultsService.cluster_cards`（全部簇+最新决策行状态）/`cluster_members`（单簇成员明细）；控制器人名解析同模式；分组卡「簇NN 人名 · 状态 / N 张照片」、墙面改成员明细数据源；副标题全部簇口径；`list_approved_clusters` 保留供数据工具导出弹窗。 |
| 4 收尾 | 本次 | 版本 2.9.16→2.9.17（pyproject + `ui_text.APP_VERSION` + 冒烟断言三处同步）；CHANGELOG；本文档。 |

## 3. 关键设计决策（实施中）

- **自动建议口径取命令快照而非完成时刻页面状态**：聚类为后台任务，完成回调读 `cluster_run.parameters["roster_batch_id"]`——用户在飞行途中改动下拉不影响本次匹配口径；事后「生成建议」按钮则用数据中心页当前所选（实时口径）。
- **锚点切换**：名单页匹配标记/统计的锚点从「所选识别运行的最新代际」改为「全库最新代际」——`list_all_cluster_runs()` 升序末位即全局最新，且必为其所属运行的最新代际，既有 `anchor_generation`/`stats` 方法零改动。
- **两行聚类卡布局**：单行「双下拉+三按钮」实测把窗口最小宽度顶破 1200px（`test_main_window_keeps_requested_1200px_width` 捕获，1252px）——拆为选择器行 + 动作行。
- **展示口径与导出口径分离**：`ClusterCardView.photo_count` = 簇内不同照片数（不过滤导出路径）；`ApprovedClusterView`（导出）维持快照缺失剔除+忽略照片排除口径——浏览不虚高、导出可执行。
- **无 DB 迁移**：名单口径走 `parameters` JSON 扩展键；浏览升级零 schema 变化。

## 4. 门禁与验证终态

- 每阶段独立门禁：定向测试 → **串行**全量 pytest + ruff + mypy 全绿 → 独立提交。
- 最终态：串行全量 **2228 passed / 8 skipped / 1 xfailed**；ruff 全绿；mypy 全绿（305 文件）。
- 已知非阻断失败（与本主线无关，stash 归因干净树同失败）：`test_cluster_rows_render_status_tints`（既有像素采样测试）。
- 测试面变动：新增数据页聚类卡 9 用例 + 服务层 4 用例 + 状态标注 3 用例；人员页 tab/聚类卡用例退役并按新锚点重写；接线/导航/协调/扫描刷新/记录清理用例随迁改写。

## 5. 实机验收清单（待 Owner）

1. 人员与分组页只剩名单管理（无 tab 壳）；拖拽排序/批次筛选/统计面板正常，统计锚点=全库最新代际。
2. 数据处理中心：特征数据下拉 + 人员名单下拉（全部名单 + 各导入批次，标签含时间/状态/人数）；选批次运行聚类 → 状态栏明示按所选名单生成建议条数（含自动确认/阻断原因）。
3. 「查看聚类结果」对话框打开，建议口径=聚类卡当前所选名单；换名单后「生成建议」按新名单生成。
4. 分组卡墙显示全部簇+状态标注；未终审簇可见；点卡 → 缩略图墙 → 大图全链通。
5. 数据工具「导出数据」选代际导出已终审簇无回归；数据处理中心无导出按钮。
6. 概览/照片库「review」下一步跳数据处理中心；删除运行记录入口可用且照片库/人员页/数据中心三处联动刷新。

## 6. 补充修复：批次视图新增人员归属所选批次（2026-11-23，`4490ba4`）

- **现象**：选中「来源批次」后点「新增人员」，新人显示为「手工新增」（`source_batch_id=None`）并落在全部批次视图末尾——批次视图中不可见。
- **根因**：`AddPersonCommand` 无批次字段、`ManagePeopleService.add_person` 固定全局追加（`roster_order=max+1`）、页面新增入口不传批次上下文。
- **Owner 裁定语义**：批次归属＝所选批次；位置＝**批次范围末尾**（插入该批次成员在全库顺序中的最后一员之后，尾部人员经单事务绝对重排顺移——批次成员在「全部批次」视图中始终连续）。空批次追加到全库末尾并归属该批次；所选批次不存在则校验失败不落悬空归属；「全部批次」视图新增行为不变。
- **实现**：`AddPersonCommand.source_batch_id`（默认 None 兼容）；`add_person` 批次路径＝批次存在校验 + 末尾插入位计算 + `reorder_people` 同一 UoW 模式的 add + 全量绝对名次重排；页面 `_on_add_clicked` 携带 `_batch_filter`，状态栏用新文案 `PEOPLE_PAGE_ADDED_TO_BATCH`。
- **测试**：服务 3 新用例（批次末尾插入+尾部顺移/空批次/不存在批次防御）+ 页面 1 新用例（归属/全库连续插入/列表末尾可见/来源批次列/状态文案/筛选保持）。
- **门禁**：定向 67 全绿；串行全量 2232 passed / 8 skipped / 1 xfailed / 1 既有像素失败（基线问题，与本修复无关）；ruff 绿；mypy 绿（305 文件）。版本同步 2.9.17 → 2.9.18（`docs:` 提交随本小节）。

## 7. 交互逻辑全面审计修复（2026-11-23 全修，`9e7a70d`..`35f456d`）

- **触发**：Owner 实机报告「收起统计后没有展开统计按钮」，要求全面检查交互逻辑、先出报告再修。三路并行只读审计（人员页/数据中心/对话框与工作区）+ 逐项复核，确认 19 项缺陷，Owner 批示「全修」。
- **报告项根因（离屏像素取证）**：统计开关 QToolButton 未选中态渲染为全透明/白底白字——展开态切换钮区域 615 非白像素，收起态 **0**（连文本都不渲染）；强制样式可绘；赋 `ROLE_SECONDARY` 后恢复可见（1344 像素）。修复＝`assign_role(self._stats_toggle, ROLE_SECONDARY)` + 像素回归测试。
- **修复包与提交**（按文件分组 5 fix + 1 docs）：
  - `9e7a70d` 人员页：统计开关角色化；选择语义四项（批次切换按 id 集合保存/恢复并清空失效选择、删除后 clearSelection、refresh 多选集合恢复（`setCurrentIndex(..., NoUpdate)` 防 setCurrentCell 清多选）、latest_generation 入降级 try）；按批次删除预选当前批次。
  - `0a88976` 数据中心页：构造期 refresh_clustering 包 try/except；代际下拉 findData 改值扫描（SQLite 新建 UUID 实例致选择丢失）；缩略图墙消费 ignored_photo_ids 打「（已忽略）」徽标；查看结果纳入忙碌门控；簇编号统一 1 基。
  - `20a2fe3` 配对对话框：生成建议名单空前置禁用+协调器 reserve 准入；确认无选中禁用；拒绝按「簇×目标人员」配对状态门控；批量通过空代际刷新状态（只读模式加配对守卫）。
  - `6010a54` 窗口/工作区/文案：调序刷新筛选下拉（轻量路径）；终审 exec 后双刷新（卡片+人员页标记）；archive_guidance 仅在 pending_review_count>0 时指 review（新增 WORKSPACE_NOTHING_PENDING）；数据中心空态/人员页匹配统计说明文案同步。
  - `35f456d` 人员补全：_person_display_names 重名附工号/部门/短 id 后缀区分，映射不再被 setdefault 覆盖成一条。
- **门禁**：串行全量 **2252 passed / 8 skipped / 1 xfailed / 1 既有像素失败**（基线问题，与本轮无关）；ruff 绿；mypy 绿（305 文件）。版本同步 2.9.18 → 2.9.19（`docs:` 提交随本小节）。
- **过程记录**：多选恢复初版被 `setCurrentCell` 清成单选（探针实证后改 `setCurrentIndex(..., NoUpdate)`）；新门控用例踩中 harness `add_generation` 返回 `(run, clusters)` 元组需解包、roster 按 id 字符串排序非插入序、代际下拉需先 `dialog.refresh()` 再切换——均已修用例后全绿。

## 8. 匹配阈值改为「匹配强度」三档（2026-11-24，`db06f2f`）

- **背景**：Owner 认为设置中的数值「匹配阈值 0.40」过于专业，要求改为类似「模型思考强度」的档位调节。先出实施方案经 Owner 批准后实施。
- **档位语义与映射**：严格（0.55，减少误配，可能漏配）/ 标准（0.40，推荐，当前默认）/ 宽松（0.30，提高召回，可能误配）。`MATCH_LEVELS` + `level_from_threshold`（按绝对距离取最近档）承载映射。
- **偏好模型**：新增 `match_level`（默认 standard）；`match_threshold` 退役为仅遗留读取字段——`SettingsService.load()` 在旧库无 `match_level` 键时按最近档位一次性迁移（**两条路径均生效**：`system_settings=None` 的早退路径也覆盖，杜绝双源）。
- **设置对话框**：`QDoubleSpinBox` → `QComboBox` 三档（文案含后果说明与 tooltip），标签键 `SETTINGS_MATCH_LEVEL_LABEL=匹配强度`，保存提示同步。
- **装配链路**：启动快照有效阈值改由 `MATCH_LEVELS[match_level]` 产生（未注入路径保持 AppSettings 回退），同时喂给 `CosinePersonMatcher` 与 `SuggestPairingsService`（新增 `sample_match_threshold` 可选参数，缺省常量保持全部既有调用/测试兼容）。
- **测试**：对话框档位往返/无数值控件/提示文案、偏好校验（非法档位拒绝）、遗留数值映射（0.55→strict/0.30→lenient/0.40→standard）、建议服务阈值注入功能验证（0.45 相似度在 0.40 命中、0.55 不命中）、bootstrap 装配预期按档位映射更新（0.65→strict→0.55）。
- **门禁**：定向 43 全绿；串行全量 **2259 passed / 8 skipped / 1 xfailed / 1 既有像素失败**（基线问题，与本改动无关）；ruff 绿；mypy 绿（305 文件）。版本同步 2.9.19 → 2.9.20（`docs:` 提交随本小节）。
