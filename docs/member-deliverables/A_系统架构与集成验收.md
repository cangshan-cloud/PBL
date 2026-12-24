# A / M1 平台基础与任务运行模块验收

> 当前模块名称自 2026-11-20 生效；文件名为保持历史链接稳定暂不改名。模块边界见 [`../TEAM_MODULE_DIVISION_2026-11-20.md`](../TEAM_MODULE_DIVISION_2026-11-20.md)。

本次分工决策与修改位置见 [CHG-20261120-001](../changes/2026-11-20-001-team-functional-module-division.md)。

## 基本信息

- 负责人：待填写
- 学号：待填写
- 验收日期：待填写
- 对应责任占比：25%

## 交付清单

- [ ] 平台架构与角色权限说明
- [ ] API与模块接口清单
- [ ] Run状态与异步任务运行记录
- [ ] 数据库迁移记录
- [ ] Docker Compose部署说明
- [ ] 跨模块集成与恢复测试结果
- [ ] 最终版本发布记录

## 验收记录

填写功能范围、运行环境、验证步骤、实际结果、遗留问题和复核人。

## 历史预填证据（2026-10-16，开发者整理）

| 项目 | 已有证据 | 尚未覆盖 |
| --- | --- | --- |
| 架构与接口 | [`../PRD.md`](../PRD.md)、[`../ORBSTACK_DEPLOYMENT.md`](../ORBSTACK_DEPLOYMENT.md)；Web/API/Worker/PostgreSQL/Redis 分层 | 确认架构图、接口列表与当前提交一致 |
| 数据库与任务 | `backend/app/db.py`、`backend/app/tasks.py`、迁移目录；主栈只读预检 Worker `pong` | 记录正式演示环境迁移版本、API/Worker 镜像版本与一次新建 Celery 任务 ID |
| 集成验证 | [`../DEV_REHEARSAL_2026-10-16.md`](../DEV_REHEARSAL_2026-10-16.md)：隔离 inline 浏览器闭环；后端 182 项、前端构建通过 | 在正式环境重跑并保存原始命令输出；不能用 inline 彩排代替队列验收 |
| 发布 | 当前准备基线 `cd3a262`，彩排材料提交后须换为最终提交号 | 写明最终 commit、CI 链接、部署时间和回退办法 |

上述为上一轮开发者准备材料，不能证明 A 本人曾操作。后续按队长约定由开发者代执行记录，不要求个人签收。

## 2026-10-16 异步链路本轮验收（开发者代执行）

- 执行者：Codex；代码基线 `bebf8fc` + 本轮验收脚本增强。隔离 Compose 项目 `factorlab-async-qa-1016` 的 PostgreSQL、Redis、API、Worker 均健康；迁移 `20261010_0004 (head)`。
- 新任务 `c6f2dc2e-a40a-465e-84ac-31d4fa286716` 经 API→Redis→Celery Worker 执行成功，Worker 日志核对任务 ID；进度 100%，报告目录摘要和复现包结果／报告摘要均通过。主 `fbl` 栈未改动，详见 [`../ASYNC_ACCEPTANCE_2026-10-16.md`](../ASYNC_ACCEPTANCE_2026-10-16.md)。
- 本责任包结论：Mac 隔离异步链路通过；Windows 部署、正式演示镜像及个人操作未验。责任占比仍是计划分工，不表示 A 本人完成该测试。

## 2026-10-16 当前 Web→Celery 浏览器验收（开发者代执行）

代码基线 `2f21021`；独立五服务 Compose、PostgreSQL 卷、loopback 端口和 API CORS 均按合并配置核对。浏览器创建 Run `4c05d255-32b8-4e92-b89d-8647e3953448`，Worker 日志确认接收并完成，报告和复现摘要通过。详见 [`../FULL_STACK_BROWSER_ACCEPTANCE_2026-10-16.md`](../FULL_STACK_BROWSER_ACCEPTANCE_2026-10-16.md)。本轮集成通过；Windows、多人负载与备份恢复未验。实际执行者：Codex。

## 2026-10-16 写入式验收工具防误操作（开发者代执行）

两个 Compose 验收入口现均要求显式目标 URL 和 `--acknowledge-writes`；缺少门槛时单测确认不发网络请求。后端 189 项通过。此项仅加固操作入口，不替代前述 Celery 集成证据；主栈本轮未新增任务。实际执行者：Codex。

## 2026-10-16 固定演示快照预检（开发者代执行）

会前只读检查新增目录摘要固定值，并继续由 API 预览触发文件字节核验。后端 190 项、前端生产构建通过；本轮未连接主栈重做 Celery 集成，不能把预检单测视为队列验收。实际执行者：Codex。

## 2026-10-16 排队取消与重试 HTTP 验收（开发者代执行）

隔离 SQLite 接口测试验证 `pending → cancelled`、日志与一次非强制 Celery 撤销调用，以及重试新建 `pending` 任务；后端 191 项通过。Celery 入队/撤销均由 mock 代替，不能当作真实队列或 Worker 验收。实际执行者：Codex。

## 2026-10-16 页面布局隔离联调（开发者代执行）

以临时 SQLite、内联 API 与 Vite 启动独立 Mac 浏览器环境，完成两次演示研究、任务／报告／对比页面检查；前端构建及后端 191 项回归通过。代码位置与宽度测试见 [`../LAYOUT_BROWSER_QA_2026-10-16.md`](../LAYOUT_BROWSER_QA_2026-10-16.md)。本次不是五服务 Celery 或 Windows 集成重验，最终提交号及 CI 仍待填。实际执行者：Codex。

## 2026-10-16 工作台结果归属验收（开发者代执行）

隔离 Mac SQLite 与内联 API 中完成两条任务，前端展示绑定提交时配置与 Run ID；后端 191 项、前端构建和黄金验算通过。历史审计下载目标已改为工作台当前 Run，私有历史包按钮未在浏览器实测；本轮未重做 Celery／Compose 或 Windows 集成。见 [`../RESULT_PROVENANCE_BROWSER_QA_2026-10-16.md`](../RESULT_PROVENANCE_BROWSER_QA_2026-10-16.md)。实际执行者：Codex。

## 2026-10-16 前端配置自动回归（开发者代执行）

CI 已加入 Node 22 前端测试步骤；Mac 本机七项前端测试、生产构建、后端 191 项及黄金验算通过。远端 Ubuntu／Windows CI 尚待核对；本轮未重做 Celery、Compose 或 Windows 部署验收。见 [`../FRONTEND_CONFIGURATION_REGRESSION_2026-10-16.md`](../FRONTEND_CONFIGURATION_REGRESSION_2026-10-16.md)。实际执行者：Codex。

## 2026-10-16 研究参数提交前校验（开发者代执行）

前端在 POST 前拒绝非法配置，后端校验保持最终边界；前端九项测试、构建、后端 191 项和黄金验算通过。本轮未重跑浏览器、Celery／Compose 或 Windows 部署，远端 CI 待逐提交核对。见 [CHG-20261016-022](../changes/2026-10-16-022-research-input-preflight.md)。实际执行者：Codex。

## 2026-10-16 研究轮询会话隔离（开发者代执行）

前端退出登录使旧轮询失效，迟到的研究响应不再写回当前界面或触发收尾刷新；12 项前端测试、构建、后端 191 项和黄金验算通过。未重做浏览器多账号、Celery／Compose 或 Windows 集成，CI 待核对。见 [CHG-20261016-023](../changes/2026-10-16-023-research-poll-session.md)。实际执行者：Codex。

## 2026-10-16 任务／报告详情归属（开发者代执行）

日志、结论与 HTML 预览按当前 Run ID 限定展示，旧请求回调在选择变化时失效；前端 13 项、构建、后端 191 项及黄金验算通过。未重做浏览器、队列或 Windows 集成，CI 待核对。见 [CHG-20261016-024](../changes/2026-10-16-024-selected-detail-identity.md)。实际执行者：Codex。

## 2026-10-16 当前浏览器与跨平台 CI 排查（开发者代执行）

隔离 Mac SQLite／内联 API／Vite 浏览器完成两条 Run 与任务、报告切换，应用控制台错误／警告 0；不是 Celery／Compose 重验。GitHub `4067db9` Ubuntu 成功，Windows 在后端测试失败；新增 `.gitattributes` 固定演示 CSV LF，原因推断须以新提交 CI 核对。前端 13 项、构建、后端 191 项与黄金验算通过。见 [`../CURRENT_BROWSER_AND_CI_QA_2026-10-16.md`](../CURRENT_BROWSER_AND_CI_QA_2026-10-16.md)。实际执行者：Codex。

## 2026-10-17 跨平台 CI 后验（开发者代执行）

`3c926d5` 的 [GitHub Actions 运行 #39011360370](https://github.com/cangshan-cloud/PBL/actions/runs/39011360370) 中 Ubuntu 与 Windows 两个 Verify 作业均成功；Windows 已越过原失败的后端测试并完成前端测试、构建。不能由此宣称 Windows Docker/WSL2 部署通过；本次仅补远端证据，未重做服务联调。见 [CHG-20261017-001](../changes/2026-10-17-001-ci-postcheck.md)。实际执行者：Codex。

## 2026-10-17 研究诊断与对比接口验收（开发者代执行）

共同日期摘要由已存 Run 指标即时生成，不新增任务、服务或数据库表；原始产物不改写。后端 192 项、前端 13 项及构建通过。未启动 Compose/Celery 或进行浏览器点测，不据此声明集成链路验收。见 [CHG-20261017-002](../changes/2026-10-17-002-daily-coverage-and-common-date-ic.md)。实际执行者：Codex。

## 2026-10-17 严格样本产物与兼容性验收（开发者代执行）

新 Run 增加独立校验和观测文件，不改数据库表；旧 Run 对比明确降级。后端 196 项、前端 13 项及构建通过，包含新产物跨 Session 持久化测试。未启动 Compose/Celery 或进行浏览器点测，不能据此声称完整部署通过。见 [CHG-20261017-003](../changes/2026-10-17-003-matched-stock-date-ic.md)。实际执行者：Codex。

## 2026-10-17 时间切分任务链路验收（开发者代执行）

可选切分日随普通/组合实验参数保存，分段摘要随指标产物进入任务、报告和结论；不新增表或服务。隔离 HTTP 任务测试、后端 199 项与前端 13 项及构建通过。未启动 Compose/Celery 或手工点测浏览器。见 [CHG-20261017-004](../changes/2026-10-17-004-chronological-ic-split.md)。实际执行者：Codex。

## 2026-10-17 零观测日期链路验收（开发者代执行）

普通与历史任务统一将候选市场日对齐至研究结果；无须新增数据库表或服务。隔离 HTTP、后端 201 项、前端 13 项及构建通过。未启动 Compose/Celery 或手工点测浏览器。见 [CHG-20261017-005](../changes/2026-10-17-005-zero-observation-coverage.md)。实际执行者：Codex。

## 2026-10-17 结论规则版本验收（开发者代执行）

带时间切分的动态结论方法版本为 `1.0.3`、评分依据为 `validation_ic`；不带切分继续使用 `1.0.2`。隔离 HTTP 与后端 202 项通过；旧报告不改写。本轮未改前端、未做 Compose/Celery 或浏览器联调。见 [CHG-20261017-006](../changes/2026-10-17-006-validation-led-conclusion.md)。实际执行者：Codex。

## 2026-10-17 对比接口兼容验收（开发者代执行）

验证期摘要只读取已存指标，不新增表、任务或服务；旧 Run 字段为空仍可对比。后端 203 项、前端 13 项及构建通过；未做 Compose/Celery 或浏览器联调。见 [CHG-20261017-007](../changes/2026-10-17-007-validation-aware-comparison.md)。实际执行者：Codex。

## 2026-10-17 验证期严格样本接口验收（开发者代执行）

在既有对比响应中新增可降级的验证期严格样本摘要，不新增数据库表或服务。隔离 HTTP 覆盖 JSON、CSV、HTML；后端 205 项、前端 13 项及构建通过。未做 Compose/Celery 或浏览器联调。见 [CHG-20261017-008](../changes/2026-10-17-008-validation-matched-sample-ic.md)。实际执行者：Codex。

## 2026-10-17 严格样本空状态接口验收（开发者代执行）

全区间与验证期严格样本在空交集或无有效 IC 截面时统一返回不可用原因，并保留旧 Run 原指标；不新增表或服务。后端 206 项、前端 13 项及构建通过。未做 Compose/Celery 或浏览器联调。见 [CHG-20261017-009](../changes/2026-10-17-009-empty-matched-ic-guard.md)。实际执行者：Codex。

## 2026-10-17 严格样本证据字段验收（开发者代执行）

对比响应增加最少有效 IC 日与描述性证据等级，CSV/HTML 同步，不新增表或服务。后端 207 项、前端 13 项及构建通过；未做 Compose/Celery 或浏览器联调。见 [CHG-20261017-010](../changes/2026-10-17-010-matched-ic-evidence-level.md)。实际执行者：Codex。

## 2026-10-17 同样本黄金回归纳入验收（开发者代执行）

新增不依赖数据库的固定 3 日 × 3 股对比黄金用例，不修改生产接口；后端 208 项、前端 13 项及构建通过。未做 Compose/Celery 或浏览器联调。见 [CHG-20261017-011](../changes/2026-10-17-011-matched-comparison-golden-oracle.md)。实际执行者：Codex。

## 2026-10-17 交集保留率接口验收（开发者代执行）

对比响应及 CSV/HTML 追加每任务全区间、验证期原观测分母与交集保留率，不新增表或服务。后端 209 项、前端 13 项及构建通过；未做 Compose/Celery 或浏览器联调。见 [CHG-20261017-012](../changes/2026-10-17-012-matched-sample-retention.md)。实际执行者：Codex。

## 2026-10-17 指标产物计数接口验收（开发者代执行）

对比响应及 CSV/HTML 增加观测产物全区间／验证期条数，指标与产物不一致时提示风险，不改写 Run。后端 209 项、前端 13 项及构建通过；未做 Compose/Celery 或浏览器联调。见 [CHG-20261017-013](../changes/2026-10-17-013-observation-metric-count-audit.md)。实际执行者：Codex。

## 2026-10-17 隔离本机对比闭环（开发者代执行）

隔离 SQLite 与数据目录中完成两条研究任务及浏览器对比，接口直连和复测提交成功；前端 13 项测试、构建通过。首次浏览器请求曾瞬时失败，未复现；未测 Compose/Celery。见 [CHG-20261017-014](../changes/2026-10-17-014-comparison-browser-qa-and-copy.md)。实际执行者：Codex。

## 2026-10-17 对比异步会话隔离（开发者代执行）

对比请求与导出使用独立代际及加载状态；勾选变化或退出后晚到响应不再写回。前端 16 项测试与构建通过；未改后端／数据库，未做浏览器或 Compose 联调。见 [CHG-20261017-015](../changes/2026-10-17-015-comparison-session-guard.md)。实际执行者：Codex。

## 2026-10-18 旧任务可比性降级（开发者代执行）

缺逐股产物的旧 Run 不再使对比接口返回绿色“通过”，同时保留原指标及共同日期摘要；不修改 Run 或表结构。后端 209 项、前端 16 项测试与构建通过；未做 Compose 联调。见 [CHG-20261018-001](../changes/2026-10-18-001-legacy-observation-comparability-warning.md)。实际执行者：Codex。

## 2026-10-18 认证会话资源隔离（开发者代执行）

六类只读资源加载只发布当前登录会话结果；退出使旧请求失效，不改变后端权限或 API。前端 20 项测试、构建通过；未做 Compose 或多账号浏览器联调。见 [CHG-20261018-002](../changes/2026-10-18-002-auth-resource-session-guard.md)。实际执行者：Codex。

## 2026-10-18 多账号隔离链路（开发者代执行）

独立临时栈中完成管理员建测试号、A 运行、A→B 切换及 B 直接越权读取；任务和报告详情均为 403，后端 209 项测试通过。未做 Compose/Celery 或 Windows 联调。见 [CHG-20261018-003](../changes/2026-10-18-003-multi-account-browser-qa.md)。实际执行者：Codex。

## 2026-10-18 真实样本只读对比链路（开发者代执行）

内存 SQLite 与临时产物目录运行两条带验证期的真实样本任务并生成对比、CSV、HTML；不写主库。脚本、后端 209 项和黄金验算通过；未测 Compose/Celery。见 [CHG-20261018-004](../changes/2026-10-18-004-real-sample-validation-comparison.md)。实际执行者：Codex。

## 2026-10-18 对比三出口异常一致性（开发者代执行）

重复 Run ID 在 JSON 对比、CSV 与 HTML 导出均返回 400，不生成伪有效文件；后端 210 项、前端 23 项及构建通过。未做 Compose 或浏览器下载联调。见 [CHG-20261018-005](../changes/2026-10-18-005-comparison-export-format-and-invalid-requests.md)。实际执行者：Codex。

## 2026-10-18 隔离浏览器导出链路（开发者代执行）

独立临时 API、前端、SQLite 中完成登录、两任务、对比与 CSV/HTML 浏览器下载，均落盘；未触及主库，未测 Compose/Celery。见 [CHG-20261018-006](../changes/2026-10-18-006-comparison-browser-download-qa.md)。实际执行者：Codex。

## 2026-10-18 导出文件名集成（开发者代执行）

前端导出名由请求时的 Run ID 快照生成，按基准顺序排列；不改后端 API 或持久化。前端 25 项测试及构建通过；未做本轮浏览器复点。见 [CHG-20261018-007](../changes/2026-10-18-007-comparison-export-filenames.md)。实际执行者：Codex。

## 2026-10-18 HTML 导出溯源集成（开发者代执行）

HTML 报告增加基准/候选与完整 Run ID、数据和代码版本；不改接口权限或任务存储。后端 210 项测试通过；未做打印视觉验收。见 [CHG-20261018-008](../changes/2026-10-18-008-comparison-html-provenance.md)。实际执行者：Codex。

## 2026-10-18 数据导入共用校验（开发者代执行）

标准 CSV 和中文字段适配后的 CSV 均通过 `validate_csv` 校验开高低价为正；后端 212 项通过，不改接口、已有数据版本或部署。见 [CHG-20261018-009](../changes/2026-10-18-009-positive-ohlc-validation.md)。实际执行者：Codex。

## 2026-10-18 数据身份导出链路（开发者代执行）

对比判定沿用已有数据版本 ID，CSV/HTML 同步披露完整 ID；不改权限和数据库。后端 212 项通过。见 [CHG-20261018-010](../changes/2026-10-18-010-comparison-dataset-identity-export.md)。实际执行者：Codex。

## 2026-10-18 页面数据身份串联（开发者代执行）

前端对比候选读取任务已有数据版本 ID，详情读取比较结果完整 ID；后端契约和权限未改。前端 26 项与构建通过，未做浏览器联调。见 [CHG-20261018-011](../changes/2026-10-18-011-comparison-dataset-identity-ui.md)。实际执行者：Codex。

## 2026-10-18 窄屏隔离联调（开发者代执行）

独立临时 API/SQLite/UI 中生成两条演示任务并打开对比页；640px 页面无整体横向溢出，表格内部可滚动。前端 26 项及构建通过；临时栈已清理。CSV 附加浏览器下载点测未完成。见 [CHG-20261018-012](../changes/2026-10-18-012-comparison-narrow-layout-qa.md)。实际执行者：Codex。

## 2026-10-18 下载入口共用组件（开发者代执行）

四类文件下载共用 `saveBlobAsFile`，服务端接口和权限不变；前端 28 项测试及构建通过。未做本轮浏览器下载复点。见 [CHG-20261018-013](../changes/2026-10-18-013-deferred-blob-download-release.md)。实际执行者：Codex。

## 2026-10-18 导出跨域链路（开发者代执行）

隔离 HTTP 旅程覆盖 CSV/HTML 的允许来源 OPTIONS→认证 POST 与非白名单来源预检拒绝；后端 212 项通过，未扩大 CORS 配置。浏览器偶发仅预检问题仍未复现。见 [CHG-20261018-014](../changes/2026-10-18-014-comparison-export-cors-journey.md)。实际执行者：Codex。

## 2026-10-18 隔离浏览器导出复测（开发者代执行）

稳定独立 API/前端栈下，研究员账号完成两次运行、对比生成及 CSV/HTML 浏览器真实下载；两文件均落盘。此前仅 OPTIONS 现象未复现，根因仍未知。见 [CHG-20261018-015](../changes/2026-10-18-015-stable-browser-download-retest.md)。实际执行者：Codex。

## 2026-10-18 CSV 摘要输出边界（开发者代执行）

对比 CSV 摘要区统一使用 CSV 写入器和既有公式防护，接口及权限未改；后端 213 项测试通过。见 [CHG-20261018-016](../changes/2026-10-18-016-comparison-csv-summary-safety.md)。实际执行者：Codex。

## 2026-10-18 对比 JSON 快照（开发者代执行）

JSON 文件直接来自当前页面对比对象，无新增服务端接口或持久化；沿用页面已有权限取得的结果与 Blob 下载组件。前端 29 项测试、构建通过；未做本轮浏览器落盘复点。见 [CHG-20261018-017](../changes/2026-10-18-017-comparison-json-snapshot.md)。实际执行者：Codex。

## 2026-10-18 JSON 浏览器集成复测（开发者代执行）

隔离本机栈完成登录、两任务运行、对比与 JSON 实际下载，文件可解析；无新增服务端接口。见 [CHG-20261018-018](../changes/2026-10-18-018-comparison-json-browser-qa.md)。实际执行者：Codex。

## 2026-10-19 JSON 文件格式标识（开发者代执行）

客户端快照新增顶层格式名和版本号，不增服务端接口或持久化；前端 29 项及构建通过，未复测本版浏览器下载。见 [CHG-20261019-001](../changes/2026-10-19-001-comparison-json-format-marker.md)。实际执行者：Codex。

## 2026-10-19 跨格式导出集成复核（开发者代执行）

同源 HTTP 旅程逐任务核对 API JSON、CSV、HTML 的身份与 IC，最新版 JSON 在隔离浏览器成功落盘并含格式版本。首标签登录偶发仅 OPTIONS、重开后成功，根因未定位。见 [CHG-20261019-002](../changes/2026-10-19-002-comparison-export-consistency-qa.md)。实际执行者：Codex。

## 2026-10-19 私有样本只读集成复跑（开发者代执行）

现有验证脚本使用临时内存库和临时数据目录复跑私有快照，并核对当前对比导出；没有改动平台运行库、网络采集或权限配置。见 [CHG-20261019-003](../changes/2026-10-19-003-real-sample-export-consistency.md)。实际执行者：Codex。

## 2026-10-19 对比候选刷新链路（开发者代执行）

对比页仅在可见期间轮询任务列表，离开时清理定时器；不新增后端接口。两标签隔离浏览器复测任务完成后候选自动出现，前端 31 项及构建通过。见 [CHG-20261019-004](../changes/2026-10-19-004-comparison-candidate-refresh.md)。实际执行者：Codex。

## 2026-10-19 报告列表刷新链路（开发者代执行）

报告中心停留期间轮询既有列表接口，离开清理定时器；不新增 API 或改变权限。两标签浏览器复测新报告自动出现且当前预览不抢切；前端 32 项与构建通过。见 [CHG-20261019-005](../changes/2026-10-19-005-report-list-refresh.md)。实际执行者：Codex。

## 2026-10-19 对比导出离线核对（开发者代执行）

新增只读 CLI 在无 API 栈时核对 JSON 及可选 CSV/HTML；不改变服务划分、权限和存储。合成任务三文件正例与篡改反例通过。见 [CHG-20261019-006](../changes/2026-10-19-006-offline-comparison-export-verifier.md)。实际执行者：Codex。

## 2026-10-19 对比数据版本字节身份（开发者代执行）

对比服务沿用已存储的 `DatasetVersion.checksum`，贯通 API 结果、CSV/HTML、前端与离线工具；不增新存储或服务接口。后端 214 项、前端 32 项及构建通过。见 [CHG-20261019-007](../changes/2026-10-19-007-comparison-dataset-checksum.md)。实际执行者：Codex。

## 2026-10-19 对比指纹浏览器联验（开发者代执行）

隔离 SQLite、数据目录和本地前后端栈完成两条研究及三格式下载；只调用既有接口与导出路径，未改变服务边界。离线联验通过，临时服务和目录已清理。见 [CHG-20261019-008](../changes/2026-10-19-008-comparison-checksum-browser-qa.md)。实际执行者：Codex。

## 2026-10-19 HTML 导出身份绑定加固（开发者代执行）

离线校验从 HTML 全文搜索改为首张溯源表逐任务核对，不涉及数据库、API 或部署配置。见 [CHG-20261019-009](../changes/2026-10-19-009-comparison-html-provenance-row-verifier.md)。实际执行者：Codex。

## 2026-10-19 HTML 指标列联验（开发者代执行）

离线工具解析现有 HTML 表结构，将两类 IC 值绑定至 JSON 任务顺序；不新增接口或部署依赖。见 [CHG-20261019-010](../changes/2026-10-19-010-comparison-html-ic-column-verifier.md)。实际执行者：Codex。

## 2026-10-19 对比来源字段贯通（开发者代执行）

沿用数据版本的内部元数据，不增表或迁移；来源类别经对比 API、页面和三格式导出贯通。Mac 隔离栈完成两次研究与浏览器下载，临时服务已清理。见 [CHG-20261019-011](../changes/2026-10-19-011-comparison-dataset-source-disclosure.md)。实际执行者：Codex。

## 2026-10-19 导入质量诊断贯通（开发者代执行）

周末计数存于既有质量报告 JSON，不增数据表或外部日历服务；数据集页只读展示。后端定向测试与前端构建通过，未改任务调度。见 [CHG-20261019-012](../changes/2026-10-19-012-weekend-date-quality-diagnostic.md)。实际执行者：Codex。

## 2026-10-19 适配预览与导入链路核对（开发者代执行）

隔离 HTTP 旅程核对预览、导入和持久化质量报告使用同一周末计数；不增服务、数据库表或任务队列。后端全量 219 项通过。见 [CHG-20261019-013](../changes/2026-10-19-013-weekend-adapter-preview.md)。实际执行者：Codex。

## 2026-10-19 预览—导入字节绑定（开发者代执行）

既有两条上传路由通过原文件 SHA-256 关联，不增数据库表或服务；摘要不符在转换写盘前以 409 拒绝。后端全量 220 项通过。见 [CHG-20261019-014](../changes/2026-10-19-014-adapter-preview-source-binding.md)。实际执行者：Codex。

## 2026-10-19 页面上传契约回归（开发者代执行）

前端表单组装独立封装，无新增服务接口；36 项前端测试和生产构建通过。标准导入不携带旧适配预览摘要。见 [CHG-20261019-015](../changes/2026-10-19-015-adapter-upload-ui-contract-tests.md)。实际执行者：Codex。

## 2026-10-19 数据质量提醒布局（开发者代执行）

仅调整前端展示，不新增数据库字段、服务或任务依赖；顶部提醒仍读取既有质量报告。前端 37 项通过并完成构建。见 [CHG-20261019-016](../changes/2026-10-19-016-dataset-quality-alert-visibility.md)。实际执行者：Codex。

## 2026-10-19 隔离适配链路实测（开发者代执行）

临时 SQLite/API/Vite 栈完成预览、导入、顶部质量提醒与发布；前端换文件保护不改后端协议、数据库表或队列。前端 38 项及构建通过，临时服务已清理。见 [CHG-20261019-017](../changes/2026-10-19-017-adapter-browser-qa-and-changed-file-guard.md)。实际执行者：Codex。

## 2026-10-19 OrbStack 应用服务更新（开发者代执行）

现有 `fbl` 项目仅重建 API、Worker、Web；数据库、Redis 容器和卷未重建。更新后 API/Worker/DB/Redis 健康、Web 运行，宿主机 5173/8000 可达。镜像取自当时未提交工作区，不能以 HEAD 单独复现。见 [CHG-20261019-018](../changes/2026-10-19-018-orbstack-current-worktree-refresh.md)。实际执行者：Codex。

## 2026-10-19 主栈端到端集成验收（开发者代执行）

现有 OrbStack API→数据库数据发布及 API→Redis→Worker→报告链路均由浏览器操作实点，Run `56b06bd9-7d61-4b2b-aa17-19e1b7e101e6` 成功，报告可预览和下载；原有版本保留。未验证 Windows 或并发。见 [CHG-20261019-019](../changes/2026-10-19-019-compose-browser-end-to-end-qa.md)。实际执行者：Codex。

## 2026-10-19 研究输入提醒集成边界（开发者代执行）

所选版本周末提醒只读既有数据质量报告，不增 API、数据库字段、队列或研究任务拦截。前端 38 项与构建通过；尚未部署至 OrbStack 浏览器实点。见 [CHG-20261019-020](../changes/2026-10-19-020-selected-research-dataset-weekend-warning.md)。实际执行者：Codex。

## 2026-10-19 Web 定向更新核对（开发者代执行）

仅重建并替换 Web 容器；API、Worker、DB、Redis 未重建且状态正常。更新后概览仍显示 3 个数据版本、27 个成功任务和 27 份报告。见 [CHG-20261019-021](../changes/2026-10-19-021-research-warning-orbstack-browser-qa.md)。实际执行者：Codex。

## 2026-10-20 公告休市诊断集成边界（开发者代执行）

新规则是代码内离线封存数据，通过既有质量报告 JSON 与适配预览返回，不新增数据库表、服务或队列；旧版本不迁移/回填。本轮只做本机测试与构建，未替换 OrbStack 镜像。见 [CHG-20261020-001](../changes/2026-10-20-001-announced-closure-diagnostic.md)。实际执行者：Codex。

## 2026-10-20 旧版本只读复核架构（开发者代执行）

新增一次性审计 CLI，读取现有 PostgreSQL 与数据文件并验证 SHA-256，不走导入、发布或 Celery；构建 API 镜像但不替换运行中的服务。3 个已发布普通 CSV 读取成功，0 错误。见 [CHG-20261020-002](../changes/2026-10-20-002-existing-dataset-calendar-readonly-audit.md)。实际执行者：Codex。

## 2026-10-20 主栈定向更新验收（开发者代执行）

更新前确认 27 个任务均成功且无在途任务；仅替换 API、Worker、Web，保留 DB、Redis 和数据卷。五服务正常，更新后 3 个数据版本、27 个任务和 27 份报告未变。见 [CHG-20261020-003](../changes/2026-10-20-003-calendar-orbstack-deployment-browser-qa.md)。实际执行者：Codex。

## 2026-10-20 报告风险披露接口验收（开发者代执行）

报告索引增加不可变数据版本 ID/SHA；旧归档 HTML 与校验和不改写。后端 229 项通过，API/Worker/Web 定向替换后数据库仍为 3 版、27 个任务及 27 个报告产物。见 [CHG-20261020-004](../changes/2026-10-20-004-report-dataset-risk-disclosure.md)。实际执行者：Codex。

## 2026-10-20 报告派生交付接口验收（开发者代执行）

披露版接口复用原报告权限和校验，生成派生 HTML 而不改归档；原下载接口保留。后端全量 231 项通过，定向部署后主栈仍为 3 个版本、27 个任务与 27 个报告产物。见 [CHG-20261020-005](../changes/2026-10-20-005-report-disclosed-delivery-copy.md)。实际执行者：Codex。

## 2026-10-20 离线日历扩年集成验收（开发者代执行）

仅扩充服务内离线公告区间与规则版本，不增加表、队列或网络运行时依赖。后端全量 234 项通过；只替换 API/Worker 后五服务正常，主栈 3 版/27 任务/27 报告不变，已发布质量报告不回填。见 [CHG-20261020-006](../changes/2026-10-20-006-2026-announced-closure-coverage.md)。实际执行者：Codex。

## 2026-10-20 适配预览链路验收（开发者代执行）

沿用既有只预览 API 和前端组件，不新增服务或表；定向更新 API/Worker/Web 后，临时 CSV 预览成功且主栈数据数量未变。后端 234 项、前端 42 项通过。见 [CHG-20261020-007](../changes/2026-10-20-007-adapter-calendar-preview-provenance.md)。实际执行者：Codex。

## 2026-10-20 预览实点与定向修复验收（开发者代执行）

浏览器完成本地合成文件选择与只预览；修复后仅更新 API/Worker，DB、Redis、Web 保留。后端 235 项通过，主栈 3 版/27 任务/27 报告不变。见 [CHG-20261020-008](../changes/2026-10-20-008-calendar-preview-browser-qa-and-volume-warning.md)。实际执行者：Codex。

## 2026-10-20 报告风险传递集成验收（开发者代执行）

共用数据版本风险提取，不新增服务、表或队列；仅替换 API、Worker、Web，保留 DB/Redis/数据卷。更新前后 3 个数据版本、27 个成功任务、27 份报告均不变；后端 237 项、前端 42 项通过且构建成功。见 [CHG-20261020-009](../changes/2026-10-20-009-report-calendar-risk-propagation.md)。实际执行者：Codex。

## 2026-10-20 报告风险 HTTP 链路集成验收（开发者代执行）

隔离 SQLite/TestClient 和临时目录跑通预览到交付副本，不触及主栈持久数据；仅替换 Web 容器，API/Worker/DB/Redis 保留。主栈仍为 3 版/27 成功任务/27 报告，五服务运行。后端 238 项、前端 43 项通过。见 [CHG-20261020-010](../changes/2026-10-20-010-calendar-report-http-journey.md)。实际执行者：Codex。

## 2026-10-21 披露版失败边界集成验收（开发者代执行）

隔离端点测试确认披露版复用归档权限和文件完整性控制；越权 403、篡改/结构/编码异常 409、缺失 410。运行时代码及容器未改，后端 239 项、前端 43 项通过。下阶段 P0—P4 见 [开发计划](../DEVELOPMENT_PLAN_2026-10-21.md)与 [CHG-20261021-001](../changes/2026-10-21-001-report-delivery-failure-regression-and-plan.md)。实际执行者：Codex。

## 2026-10-21 离线交付核对工具集成验收（开发者代执行）

新增纯只读四文件 CLI，不依赖运行中 API 或数据库；不改运行服务。后端 241 项、前端 43 项通过且构建成功。正反例覆盖原归档 SHA、数据身份、披露段与正文不变。见 [CHG-20261021-002](../changes/2026-10-21-002-offline-report-delivery-verifier.md)。实际执行者：Codex。

## 2026-10-21 私有样本只读研究集成验收（开发者代执行）

脚本仅在临时目录与内存数据库重跑，不向主栈导入或创建任务；私有 CSV 与采集清单 SHA 一致。后端 242 项、前端 43 项通过且前端构建成功。见 [CHG-20261021-003](../changes/2026-10-21-003-real-sample-independent-ic-audit.md)。实际执行者：Codex。

## 2026-10-21 Mac 浏览器与 Web 替换集成验收（开发者代执行）

只替换 Web 容器，API/Worker/DB/Redis 未重建；只读核对主栈 3 个数据版本、27 个成功任务、27 份报告。前端 45 项、后端 242 项与 Web 构建通过；页面下载提示复点成功，不代表文件落盘。见 [CHG-20261021-004](../changes/2026-10-21-004-mac-browser-readonly-qa-and-download-feedback.md)。实际执行者：Codex。

## 2026-10-21 下载内容守卫集成验收（开发者代执行）

仅替换 Web 容器；API/Worker/DB/Redis 未替换，五服务运行，本地页面 HEAD 返回 200。前端 46 项和构建通过；后端未改且本轮未重跑。见 [CHG-20261021-005](../changes/2026-10-21-005-report-download-payload-guard.md)。实际执行者：Codex。

## 2026-10-21 本机报告 HTTP 核对集成验收（开发者代执行）

只读命令连接现有 API，唯一匹配 Run 后获取四份响应，调用既有离线校验器；未创建任务或部署服务。后端 245 项通过（第三方弃用警告 1 条）。实际报告 `170ef350-457b-4684-a2c8-7dab5f6275cf` 返回 `verified=true`；API 字节核对不等于浏览器保存。见 [CHG-20261021-006](../changes/2026-10-21-006-live-report-delivery-audit.md)。实际执行者：Codex。

## 2026-10-21 浏览器下载与 API 字节集成验收（开发者代执行）

应用内浏览器取得已有报告的实际下载路径，只读核对与本机 API 披露版响应逐字节一致；未替换容器或改数据库。后端 246 项通过。仅闭合这一份报告在 Mac 的落盘核对，不扩大为所有报告或连续新数据流程。见 [CHG-20261021-007](../changes/2026-10-21-007-browser-report-download-byte-qa.md)。实际执行者：Codex。

## 2026-10-21 隔离栈新数据连续集成验收（开发者代执行）

专用 Compose 项目、数据库卷、运行目录及端口均与主栈分离；五服务启动且 API/Worker 健康。同一新版本经浏览器发布、Celery Worker 任务和报告落盘核对；隔离库结束前 2/1/1，主栈仍 3/27/27。测试容器/网络已停止，专用卷和目录保留。见 [CHG-20261021-008](../changes/2026-10-21-008-isolated-new-data-browser-journey.md)。实际执行者：Codex。

## 2026-10-21 隔离栈预检验收（开发者代执行）

只读校验合并 Compose 配置的项目名、15121/18021 本机端口、独立网络/数据库卷、API/Worker 运行目录及 DB/Redis 内网地址；上轮保留配置 PASS，后端全量 249 项通过。本轮不启动服务，运行时隔离仍须另验。见 [CHG-20261021-009](../changes/2026-10-21-009-browser-qa-compose-preflight.md)。实际执行者：Codex。

## 2026-10-21 变更台账结构验收（开发者代执行）

只读检查索引 ID/路径与近期孤儿记录，不触碰运行服务；历史格式保留。它是提交前文档守卫，不证明架构运行正确。见 [CHG-20261021-010](../changes/2026-10-21-010-change-ledger-audit.md)。实际执行者：Codex。

## 2026-10-22 台账 CI 集成验收（开发者代执行）

现有 Ubuntu/Windows 矩阵新增只读台账检查步骤；本机仅验证命令与测试发现，远端 CI 尚待本次代码推送后观察，不宣称跨系统作业已通过。见 [CHG-20261022-001](../changes/2026-10-22-001-change-ledger-ci-integration.md)。实际执行者：Codex。

## 2026-10-22 报告来源状态链路验收（开发者代执行）

新报告生成与动态披露副本共用数据版本质量元数据读取路径；报告定向 14 项、后端全量 254 项通过。旧归档不回填，本轮未做 HTTP/容器链路复测。见 [CHG-20261022-002](../changes/2026-10-22-002-adapter-price-status-report-disclosure.md)。实际执行者：Codex。

## 2026-10-22 适配报告接口链路验收（开发者代执行）

隔离 API 中按预览原文件 SHA 导入、发布并提交 inline 研究任务，报告索引与数据版本 ID/SHA、原归档摘要一致；不触碰主栈，也不代表 Celery/Compose 复测。见 [CHG-20261022-003](../changes/2026-10-22-003-adapter-price-status-http-journey.md)。实际执行者：Codex。

## 2026-10-22 隔离容器来源状态链路验收（开发者代执行）

独立项目预检 PASS，DB/Redis/API/Worker 健康；Celery 任务成功后报告双出口身份一致。仅精确项目 `down`，容器/网络移除，卷与运行目录保留；主栈未执行 Compose 操作。见 [验收记录](../MAC_ISOLATED_PRICE_STATUS_2026-10-22.md)与 [CHG-20261022-004](../changes/2026-10-22-004-isolated-price-status-celery-qa.md)。实际执行者：Codex。

## 2026-10-22 价格口径提交前边界（开发者代执行）

单因子和多因子 API 在创建 Run 前共用复权状态守卫；已复权适配版本的 `factor_adjusted` 返回 400，任务数不增加。执行阶段仍保留防线；本轮没有更新容器或重做 Celery 验收。见 [CHG-20261022-005](../changes/2026-10-22-005-early-double-adjustment-guard.md)。实际执行者：Codex。

## 2026-10-22 页面复权口径集成边界（开发者代执行）

研究页使用已加载的数据版本质量元数据做提交前提示，服务端仍保留独立 400 守卫。前端 47 项及构建通过；本轮未更新 Web 容器或做浏览器联调。见 [CHG-20261022-006](../changes/2026-10-22-006-frontend-price-basis-preflight.md)。实际执行者：Codex。

## 2026-10-22 隔离页面联调边界（开发者代执行）

专用 Compose 预检通过，隔离 API/DB/Redis/Worker 与本机 Vite 页面完成浏览器联调；Web 容器构建停于 `npm install`，故不能称为容器化 Web 验收。精确项目已 `down`，专用卷保留，主栈未动。见 [CHG-20261022-007](../changes/2026-10-22-007-price-basis-browser-qa.md)。实际执行者：Codex。

## 2026-10-22 Web 镜像隔离启动验收（开发者代执行）

锁文件 `npm ci` 镜像构建成功；五服务隔离启动，DB/Redis/API/Worker 健康，Web 入口 HTTP 200。精确项目已 `down` 且未删卷；这只证明容器启动与 HTTP 入口，不证明容器浏览器业务流程。见 [CHG-20261022-008](../changes/2026-10-22-008-web-lockfile-image-build.md)。实际执行者：Codex。

## 2026-10-22 容器化页面联调验收（开发者代执行）

隔离 Compose 预检后启动五服务，容器 Web 完成研究员登录和价格口径页面联调；终止时仅精确项目 `down`，专用卷保留、主栈未动。未提交任务或重验报告链路。见 [CHG-20261022-009](../changes/2026-10-22-009-container-price-basis-browser-qa.md)。实际执行者：Codex。

## 2026-10-22 Web 健康状态验收（开发者代执行）

主/隔离 Compose 预检 PASS；专用隔离五服务启动后均显示 `healthy`，其中 Web 检查容器内首页。精确项目已 `down` 且保留卷，主栈未更新；容器内健康不代表宿主机端口或业务可用。见 [CHG-20261022-010](../changes/2026-10-22-010-web-healthcheck.md)。实际执行者：Codex。

## 2026-10-22 缺列提交前服务边界（开发者代执行）

单因子和多因子共用价格口径守卫；隔离 HTTP 回归中缺 `adj_factor` 列返回 400 且任务数不变。后端全量 258 项通过；本轮未更新容器，执行时逐行校验仍保留。见 [CHG-20261022-011](../changes/2026-10-22-011-missing-adjustment-column-preflight.md)。实际执行者：Codex。

## 2026-10-22 缺列容器链路验收（开发者代执行）

预检通过后隔离五服务重建启动；容器 Web 与 API 均识别新发布的缺列合成版本。单因子/多因子接口返回 400，前后任务/报告各 1；精确项目已 `down`、专用卷保留，主栈未动。见 [CHG-20261022-012](../changes/2026-10-22-012-missing-adj-factor-container-qa.md)。实际执行者：Codex。

## 2026-10-23 部分缺乘数提交边界（开发者代执行）

全样本单因子/多因子调整价请求在已知乘数空值时均于创建前返回 400；指定有效证券子集可完成研究。后端 260 项通过；本轮未部署容器，Worker 仍逐行守卫。见 [CHG-20261023-001](../changes/2026-10-23-001-partial-adjustment-sample-preflight.md)。实际执行者：Codex。

## 2026-10-23 逐证券缺失守卫集成（开发者代执行）

新版本质量报告的逐证券缺失明细被单因子/多因子提交前守卫和页面共用；隔离 HTTP 测试中受影响证券请求 400、有效子集成功。后端 261 项通过；旧版本无明细时保留执行校验，本轮未部署容器。见 [CHG-20261023-002](../changes/2026-10-23-002-symbol-adjustment-missing-evidence.md)。实际执行者：Codex。

## 2026-10-23 逐证券容器页面集成（开发者代执行）

独立 QA 项目预检后启动五服务，完成 Web 导入发布与研究员页面检查；任务/报告前后各 1。验收后仅对该项目 `down`、不删除卷，主栈未动；完整子集未提交 Worker。见 [CHG-20261023-003](../changes/2026-10-23-003-symbol-adjustment-container-browser-qa.md)。实际执行者：Codex。

## 2026-10-23 完整子集 Worker 链路（开发者代执行）

同一专用容器项目预检后启动；完整证券子集任务由 API 接收、Worker 执行成功并自动归档报告，受影响子集 400 不创建额外任务。最终任务/报告各 2；项目已 `down`、保留卷，主栈未动。见 [CHG-20261023-004](../changes/2026-10-23-004-symbol-adjustment-worker-qa.md)。实际执行者：Codex。

## 2026-10-23 浏览器至报告集成闭环（开发者代执行）

专用五服务容器 Web 实点研究提交，Worker 成功；任务中心、报告中心绑定同一 Run `94cf90bd`，披露版 HTML 可下载。项目已 `down` 且卷保留，主栈未动。见 [CHG-20261023-005](../changes/2026-10-23-005-symbol-adjustment-browser-run.md)。实际执行者：Codex。

## 2026-10-23 报告披露参数传递（开发者代执行）

归档报告和交付副本共用价格口径相关风险披露，任务参数传入报告生成与交付逻辑；旧测试模拟对象仍兼容。后端全量 262 项通过；未更新容器，不修改既有归档。见 [CHG-20261023-006](../changes/2026-10-23-006-adjustment-report-scope-disclosure.md)。实际执行者：Codex。

## 2026-10-23 披露 HTTP 链路回归（开发者代执行）

隔离 TestClient 从导入发布走到研究、归档及交付端点，校验披露副本的归档 SHA 头与归档字节不变；后端全量 262 项通过。未更新容器。见 [CHG-20261023-007](../changes/2026-10-23-007-adjustment-report-http-regression.md)。实际执行者：Codex。

## 2026-10-23 报告披露容器集成（开发者代执行）

专用隔离项目重建五服务，新调整价 Run 由 Worker 成功归档；新旧归档及交付副本摘要核对通过。验收后专用项目 `down`、卷保留，主栈未动。见 [CHG-20261023-008](../changes/2026-10-23-008-adjustment-report-container-qa.md)。实际执行者：Codex。

## 2026-10-23 CSV 来源披露规则集成（开发者代执行）

归档生成与动态交付副本共用普通 CSV 来源/授权/日历未认证说明，封存历史包不套用普通 CSV 口径。后端 263 项通过；本轮未更新容器，旧归档不回写。见 [CHG-20261023-009](../changes/2026-10-23-009-imported-csv-provenance-disclosure.md)。实际执行者：Codex。

## 2026-10-23 CSV 来源边界页面集成（开发者代执行）

同一数据版本质量元数据驱动数据集、研究与报告页面提示；报告中心先按版本 ID 和 SHA 绑定，不改任务准入。前端 51 项与生产构建通过，本轮未更新容器。见 [CHG-20261023-010](../changes/2026-10-23-010-imported-csv-provenance-ui.md)。实际执行者：Codex。

## 2026-10-23 CSV 来源提醒容器集成（开发者代执行）

隔离五服务重建后，容器 Web 三处提醒均可见；报告中心文案修正后仅重建专用 Web 复验。项目已 `down`、卷保留，主栈未动；未新建研究任务。见 [CHG-20261023-011](../changes/2026-10-23-011-csv-provenance-container-browser-qa.md)。实际执行者：Codex。

## 2026-10-24 发布前集成核对（开发者代执行）

后端 263 项与前端 51 项、生产构建通过；浏览器工具临时日志已排除版本库。当前工作树未提交/推送，远端 CI 仍待验证。见 [CHG-20261024-001](../changes/2026-10-24-001-release-readiness-audit.md)。实际执行者：Codex。

## 2026-10-24 文档链接 CI 接入（开发者代执行）

新增只读相对链接检查并接入 Ubuntu/Windows CI；本地 883 个链接中无可分发目标缺失，后端 265 项通过，远端仍待提交核对。见 [CHG-20261024-002](../changes/2026-10-24-002-document-link-portability-check.md)。实际执行者：Codex。

## 2026-10-24 合成截图可分发路径（开发者代执行）

近期隔离合成样本的 7 张截图复制到 `outputs/qa-2026-10-22/23`，原本机文件未动；8 处文档页面链接更新后，相对断链仍为 0。见 [CHG-20261024-003](../changes/2026-10-24-003-curated-synthetic-browser-evidence.md)。实际执行者：Codex。

## 2026-10-24 发布候选范围（开发者代执行）

源代码、测试、配置、正式文档及已查看 QA 图纳入候选；本地浏览器日志与未审查 Excel 修改排除。尚未把远端 CI 写为通过。见 [CHG-20261024-004](../changes/2026-10-24-004-release-candidate-scope.md)。实际执行者：Codex。

## 2026-10-24 首个发布提交（开发者代执行）

提交 `1dc0f88` 已推送 `origin/main`；本地全量检查通过，远端 CI 尚不可读，不能标为通过。见 [CHG-20261024-005](../changes/2026-10-24-005-release-push-status.md)。实际执行者：Codex。

## 2026-10-24 跨平台 CI 复核（开发者代执行）

GitHub Actions #107/#108 均显示 Ubuntu 与 Windows `Verify` 作业成功；这证明自动化，不替代 Windows 实机部署。见 [CHG-20261024-006](../changes/2026-10-24-006-cross-platform-ci-postcheck.md)。实际执行者：Codex。

## 2026-10-24 干净导出基础配置（开发者代执行）

提交独立导出副本中台账与文档链接检查通过，基础 Compose 配置可解析；隔离 QA 覆盖配置因未指定独立运行目录而按设计拒绝。本轮未启动容器。见 [CHG-20261024-007](../changes/2026-10-24-007-clean-export-and-link-tracking.md)。实际执行者：Codex。

## 2026-10-24 历史任务加载边界（开发者代执行）

历史封存包发布仍是文件完整性校验，研究任务加载价格行增加非有限数值拒绝；不会静默生成异常任务结果。定向/全量测试与本机私有包加载记录见 [CHG-20261024-008](../changes/2026-10-24-008-historical-nonfinite-load-guard.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-24 历史包摘要与研究加载边界（开发者代执行）

研究加载在解析后核对清单的交易日、成员行、证券及行情行四项摘要；发布仍是文件完整性关口，不误称已做同等业务认证。见 [CHG-20261024-009](../changes/2026-10-24-009-historical-summary-load-check.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-24 历史加载格式边界（开发者代执行）

任务读取封存 CSV 时在哈希通过后进一步核对固定表头和每行列数；平台发布仍不冒充完整业务语义审计。见 [CHG-20261024-010](../changes/2026-10-24-010-historical-csv-schema-guard.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-24 历史价格与日历运行时防线（开发者代执行）

封存包研究加载新增逐行情复权标记、逐日历行标记/顺序校验；注册发布仍只承担文件完整性关口。见 [CHG-20261024-011](../changes/2026-10-24-011-historical-price-basis-calendar-guards.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-24 历史成员时点加载防线（开发者代执行）

研究加载将逐日成员名单的日期和代码语义校验集中处理，拒绝更新日期晚于查询日；平台发布仍是完整性关口。见 [CHG-20261024-012](../changes/2026-10-24-012-historical-roster-time-gate.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-24 历史结果离线复算入口（开发者代执行）

新增只读 CLI 将私有封存包与下载的复现 JSON 绑定后在当前源码下重跑，不创建任务或改数据库。旧导出被正确识别为当前口径不一致；新任务正例仍待最终验收。见 [CHG-20261024-013](../changes/2026-10-24-013-historical-result-recomputation.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 当前历史任务隔离链路（开发者代执行）

新增内存 SQLite + 临时报告目录的隔离入口，真实私有包当前任务生成后与离线复算通过；不连接 OrbStack 主栈或写既有数据库。证据见 [CHG-20261025-001](../changes/2026-10-25-001-current-historical-replay-evidence.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 历史复算严格校验（开发者代执行）

同源复算改为逐值一致；本机 Docker socket 不可用，本轮没有执行隔离 Celery/HTTP，未触碰主栈与数据卷。见 [CHG-20261025-002](../changes/2026-10-25-002-strict-historical-replay-equality.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 审计导出格式门槛（开发者代执行）

离线历史审计校验增加复现包版本检查；Docker socket 仍不可用，没有运行异步容器闭环，也未触碰主栈。见 [CHG-20261025-003](../changes/2026-10-25-003-historical-audit-schema-guard.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 导出 JSON 统一入口（开发者代执行）

普通复现、历史审计及历史复算统一使用严格读取和摘要核验，拒绝重复键；OrbStack 未运行，异步集成待补。见 [CHG-20261025-004](../changes/2026-10-25-004-unambiguous-reproducibility-json.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 历史 API 导出身份关联（开发者代执行）

隔离验收脚本要求下载复现包匹配本次任务、数据集和私有包；本轮仅本机测试，OrbStack 异步联调仍待恢复。见 [CHG-20261025-005](../changes/2026-10-25-005-historical-api-export-binding.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 私有包异步链路隔离验收（开发者代执行）

OrbStack 恢复后，以专用项目、独立数据库卷/网络和只读私有包挂载运行两条真实历史任务；正式 Compose 配置及预检已固化。API、Redis、Worker、HTTP 导出链路通过，主栈五服务仍运行且未改动。见 [CHG-20261025-006](../changes/2026-10-25-006-isolated-historical-async-qa.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 私有历史包五服务页面验收（开发者代执行）

复用专用 Compose 卷启动 Web/API/Worker/DB/Redis，研究员浏览器任务及报告路径通过；仅替换隔离 Web 进行分页复点，主栈未改动。见 [CHG-20261025-007](../changes/2026-10-25-007-daily-coverage-pagination-browser-qa.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 逐日筛选隔离集成验收（开发者代执行）

专用五服务项目中重新构建 Web 并运行真实历史任务；新筛选在研究页生效，主 `fbl` 栈未替换。见 [CHG-20261025-008](../changes/2026-10-25-008-daily-coverage-review-filter.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 逐日诊断导出接口边界（开发者代执行）

导出只读取当前页面已取得的任务结果，不创建后端任务、不修改数据库或历史审计出口；Run ID 写入 CSV。前端构建与测试通过，本轮未容器实点。见 [CHG-20261025-009](../changes/2026-10-25-009-daily-coverage-csv-export.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 CSV 容器页面闭环（开发者代执行）

专用五服务项目成功运行历史任务及两次浏览器下载，之后只关闭专用容器并保留其卷；主 `fbl` 未替换。见 [CHG-20261025-010](../changes/2026-10-25-010-daily-coverage-csv-browser-qa.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 旧任务诊断读取链路（开发者代执行）

隔离 Web/API/DB/Redis 读取已保存任务，无需 Worker 重算；任务中心复用组件且主栈未替换。见 [CHG-20261025-011](../changes/2026-10-25-011-task-center-coverage-revisit.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-25 任务检索范围（开发者代执行）

检索在当前用户已获授权的任务列表上本地执行，不新建接口或扩权；隔离四服务浏览器验收后关闭，主栈未替换。见 [CHG-20261025-012](../changes/2026-10-25-012-task-center-filter.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 任务刷新调度（开发者代执行）

任务/对比页改为请求完成后再安排下一次刷新，活跃 2 秒、空闲 30 秒；隔离四服务页面加载与手动刷新通过，主栈未替换。未实测网络流量。见 [CHG-20261026-001](../changes/2026-10-26-001-adaptive-task-refresh.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 轮询调度时序验收（开发者代执行）

共用调度器的受控时钟测试确认请求未结束不安排下一次、离开页面清除定时器并忽略迟到结果；本轮未重启容器。见 [CHG-20261026-002](../changes/2026-10-26-002-tested-task-poller.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 报告列表调度集成（开发者代执行）

报告页复用顺序轮询生命周期并改为 30 秒间隔，专用四服务页面加载及刷新通过，主栈未替换；未实测请求流量。见 [CHG-20261026-003](../changes/2026-10-26-003-report-list-refresh.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 报告归档检索集成（开发者代执行）

检索只在已获授权列表内进行，不修改 API；隔离四服务旧归档页面实点通过，主五服务未替换。见 [CHG-20261026-004](../changes/2026-10-26-004-report-archive-search.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 报告到任务的同 Run 导航（开发者代执行）

身份卡仅使用现有报告索引；导航按完整 Run ID 过滤已授权任务，不新增服务端关系或权限。隔离四服务页面通过，主栈未替换。见 [CHG-20261026-005](../changes/2026-10-26-005-report-task-link.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 任务到报告的同 Run 导航（开发者代执行）

成功任务入口使用完整 Run ID 和现有报告接口，不新增服务端依赖；隔离四服务两条旧 Run 页面通过，主栈未替换。见 [CHG-20261026-006](../changes/2026-10-26-006-task-report-link.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 每日 IC CSV 导出集成（开发者代执行）

前端只导出已保存的逐日指标，不新增 API 或 Worker 任务；隔离四服务旧 Run 下载落盘，主栈未替换。见 [CHG-20261026-007](../changes/2026-10-26-007-ic-series-csv.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 多空逐日 CSV 集成（开发者代执行）

前端复用当前 Run 已存多空序列，不新增 API、Worker 或数据库结构；隔离四服务旧 Run 下载通过，主五服务未替换。见 [CHG-20261026-008](../changes/2026-10-26-008-long-short-series-csv.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 每日序列离线核对集成（开发者代执行）

新增标准库只读工具，复用原复现包校验器；隔离 API 只读获取旧 Run JSON，主栈与数据库结构不变。见 [CHG-20261026-009](../changes/2026-10-26-009-series-export-verifier.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 各组净值导出集成（开发者代执行）

导出与离线核对只读既有 Run 结果和复现包；隔离四服务浏览器实测通过，主五服务不变，无新 API 或数据库结构。见 [CHG-20261026-010](../changes/2026-10-26-010-group-nav-csv.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 旧 Run 曲线回看集成（开发者代执行）

工作台与任务详情复用同一前端图表组件，不新增 API/Worker/数据库结构；隔离四服务两条旧 Run 实点，主五服务不变。见 [CHG-20261026-011](../changes/2026-10-26-011-task-series-chart-revisit.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 图表日期对齐集成（开发者代执行）

变更仅在前端绘图与测试，未更改 API、任务或数据库；隔离四服务日期标签浏览器实点，主栈未替换。见 [CHG-20261026-012](../changes/2026-10-26-012-chart-date-alignment.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 新报告曲线日期对齐集成（开发者代执行）

仅修改报告生成服务与回归测试，无 API、数据库或 Worker 调度结构变化；未启动容器、未改主栈，旧报告归档不回写。见 [CHG-20261026-013](../changes/2026-10-26-013-report-chart-date-alignment.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 报告逐日核对表集成（开发者代执行）

折叠表由既有报告生成服务读取同 Run 已存结果，不增 API、数据库或队列；仅本机合成报告浏览器排版验收，未改主栈或旧归档。见 [CHG-20261026-014](../changes/2026-10-26-014-report-daily-series-table.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 报告逐日表 API 闭环（开发者代执行）

内存 SQLite 和临时目录完成合成 CSV 导入、任务、报告预览/归档/交付；表格同 Run 绑定与原归档 SHA 通过。未启容器或主服务，不代表 Celery 集成。见 [CHG-20261026-015](../changes/2026-10-26-015-report-table-api-binding.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 报告已知日期集成（开发者代执行）

仅调整报告 HTML 生成与回归，不更改 API、数据库或队列；旧结果缺诊断字段仍可生成序列表，本轮未启动容器或改主栈。见 [CHG-20261026-016](../changes/2026-10-26-016-report-known-date-coverage.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 双端曲线已知日期集成（开发者代执行）

网页与新报告只读取既有 `daily_coverage` 和保存序列，不新增 API/数据库/任务；本轮未启动容器或改主栈，旧报告归档不回写。见 [CHG-20261026-017](../changes/2026-10-26-017-chart-known-date-axis.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 已知日期页面隔离验收（开发者代执行）

专用历史 QA Compose 通过预检，仅运行 db/redis/api/web；旧 Run 页面与临时合成报告检查后均关闭，主 `fbl-*` 服务未操作，卷未删除。本轮无接口、队列或数据库改动。见[浏览器记录](../KNOWN_DATE_BROWSER_QA_2026-10-26.md)及 [CHG-20261026-018](../changes/2026-10-26-018-known-date-browser-qa.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 曲线内部空缺提示集成（开发者代执行）

只在现有前端结果渲染中增加提示，不增加 API、数据库或任务；主服务与隔离容器均未操作。前端构建通过，页面视觉复点留待后续。见 [CHG-20261026-019](../changes/2026-10-26-019-chart-gap-disclosure.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-26 网页缺口提示验收与报告同步（开发者代执行）

专用 QA 项目只启 db/redis/api/web；浏览器模拟仅拦截任务列表响应，不写数据库，检查后关闭会话和 QA 容器、不删卷。报告新增提示只在 HTML 生成层，不加接口/队列/数据库，主服务未操作。见[浏览器记录](../CHART_GAP_BROWSER_QA_2026-10-26.md)及 [CHG-20261026-020](../changes/2026-10-26-020-report-chart-gap-disclosure.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 新报告窄屏布局验收（开发者代执行）

仅生成 `/private/tmp` 合成 HTML 并用本机环回静态服务检查；服务与浏览器均已关闭。修正仅在报告 HTML/CSS 层，不新增 API、数据库或任务，不操作主服务。见[浏览器记录](../REPORT_GAP_MOBILE_QA_2026-10-27.md)及 [CHG-20261027-001](../changes/2026-10-27-001-report-mobile-chart-layout.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 打印报告明细边界集成（开发者代执行）

仅调整新报告 HTML/CSS 打印行为，不增加服务、接口、队列或数据库变更；本机静态服务、浏览器已关闭，主栈未操作。旧归档不回写。见[打印验收](../REPORT_PRINT_QA_2026-10-27.md)及 [CHG-20261027-002](../changes/2026-10-27-002-report-print-detail-disclosure.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 相关性双线图集成（开发者代执行）

工作台与任务回看复用同一前端图组件，只读取现有 Run 结果；无新接口、任务、数据库或主服务变更。前端测试/构建通过，隔离旧 Run 浏览器回看后已关闭 QA 容器和会话。见[浏览器验收](../RANK_IC_WEB_CHART_QA_2026-10-27.md)及 [CHG-20261027-003](../changes/2026-10-27-003-rank-ic-web-chart.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 日期读数区集成（开发者代执行）

核对区只读同一 Run 的保存结果；按 Run ID 重置组件状态，不增加接口、任务或数据库。隔离浏览器/容器检查后关闭，主服务未操作。见[浏览器验收](../IC_DATE_INSPECTOR_QA_2026-10-27.md)及 [CHG-20261027-004](../changes/2026-10-27-004-ic-date-inspector.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 三图日期读数组件复用（开发者代执行）

共用只读前端组件分别服务相关性、多空和分组图，按 Run ID 重置，不增加 API、队列或数据库。隔离 QA 只启 db/redis/api/web，验收后已关闭。见[浏览器验收](../NAV_DATE_INSPECTOR_QA_2026-10-27.md)及 [CHG-20261027-005](../changes/2026-10-27-005-nav-date-inspector.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 时间切分图形提示集成（开发者代执行）

仅读取现有 `result.time_split`，无新接口、任务或数据库变更。隔离浏览器构造字段仅在会话中，退出后消失；QA 容器已关闭，主栈未操作。见[浏览器验收](../IC_SPLIT_DATE_CONTEXT_QA_2026-10-27.md)及 [CHG-20261027-006](../changes/2026-10-27-006-ic-split-date-context.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 逐日诊断离线核对集成（开发者代执行）

现有只读校验脚本扩展一个可选 CSV 参数，不增加服务、数据库或前端接口；四份留存下载与同 Run 复现 JSON 核对通过。未启动容器或改主服务。见[离线验收](../DAILY_COVERAGE_EXPORT_OFFLINE_QA_2026-10-27.md)及 [CHG-20261027-007](../changes/2026-10-27-007-daily-coverage-offline-verification.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 保存结果内部审计集成（开发者代执行）

新增离线只读命令复用复现包 SHA-256 校验，不增加接口、数据库、队列或前端状态；留存真实历史 Run 通过，主服务未操作。见[只读验收](../RESEARCH_RESULT_CONSISTENCY_QA_2026-10-27.md)及 [CHG-20261027-008](../changes/2026-10-27-008-research-result-consistency-audit.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 时间切分审计集成（开发者代执行）

带切分的结果复用已有只读命令，不增加平台接口、队列或数据库迁移；真实小样本研究仅在临时内存库执行，主服务未操作。见[验收](../REAL_SAMPLE_SPLIT_CONSISTENCY_QA_2026-10-27.md)及 [CHG-20261027-009](../changes/2026-10-27-009-time-split-result-audit.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 全区间聚合审计集成（开发者代执行）

只扩展现有离线命令与回归，不新增 API、数据库或队列；留存历史 Run 242 个组间收益日可核对，主服务未操作。见[只读验收](../RESEARCH_RESULT_CONSISTENCY_QA_2026-10-27.md)及 [CHG-20261027-010](../changes/2026-10-27-010-ic-group-aggregate-audit.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 IC 分布审计集成（开发者代执行）

现有离线命令增加十档分布检查，不新增接口、队列、数据库或前端状态；留存旧 Run 通过，主服务未操作。见[只读验收](../RESEARCH_RESULT_CONSISTENCY_QA_2026-10-27.md)及 [CHG-20261027-011](../changes/2026-10-27-011-ic-histogram-audit.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-27 V2 复现包集成（开发者代执行）

新导出增加整包摘要并提升格式版本，不新增接口、数据库或任务；离线与 Compose 验收兼容 V1/V2，严格选项可只收 V2。主服务未更新，隔离容器未重新下载。见 [CHG-20261027-012](../changes/2026-10-27-012-bound-reproducibility-bundle.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-28 V2 隔离复算集成（开发者代执行）

本机内存 SQLite 路径生成当前私有历史任务，严格 V2 JSON/HTML 校验及同代码复算通过；新增未完成包只报整包完整、结果未验证。OrbStack socket 不存在，未作容器 HTTP 验收，也未升级主服务。见 [离线证据](../V2_REPRO_PRIVATE_REPLAY_2026-10-28.md)与 [CHG-20261028-001](../changes/2026-10-28-001-v2-offline-pending-and-private-replay.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-28 隔离 HTTP V2 集成复验（开发者代执行）

OrbStack 恢复后，专用 QA Compose 预检通过；只重建 db/redis/api/web、读取旧 Run 的 V2 下载，验收后仅对 QA 项目 `down` 且保留其独立卷。主 `fbl` 五服务未操作，未验新任务 Celery。见 [HTTP 证据](../V2_REPRO_HTTP_QA_2026-10-28.md)与 [CHG-20261028-002](../changes/2026-10-28-002-v2-http-isolated-qa.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-28 只读 HTTP 验收工具集成（开发者代执行）

新增仅允许 loopback、拒绝跳转的既有 Run V2 验收命令；只发登录 POST 与读取 GET，临时下载自动清理。隔离 Compose 复测通过，QA 已关闭，主 `fbl` 五服务仍在运行。见 [工具实测](../HTTP_REPRODUCIBILITY_TOOL_2026-10-28.md)与 [CHG-20261028-003](../changes/2026-10-28-003-readonly-http-repro-checker.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-28 新任务 Celery/V2 集成（开发者代执行）

专用 Compose 五服务预检后运行新历史任务，Worker 完成且 API 四文件严格 V2 核验通过；验收后仅 QA 项目 `down`，独立卷保留，主 `fbl` 五服务未操作。见 [新任务证据](../V2_HISTORICAL_CELERY_QA_2026-10-28.md)与 [CHG-20261028-004](../changes/2026-10-28-004-v2-new-celery-historical-task.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-28 下游严格 V2 闸门集成（开发者代执行）

四种离线命令可在核对时直接要求 V2，既有新任务/只读验收入口将严格选项下传；默认仍兼容留存 V1。无 API、数据库或队列改动，主服务未操作。见 [严格模式记录](../STRICT_V2_DOWNSTREAM_QA_2026-10-28.md)与 [CHG-20261028-005](../changes/2026-10-28-005-strict-v2-downstream-verifiers.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-28 新 Run 浏览器隔离验收（开发者代执行）

专用 QA 只启 db/redis/api/web，真实浏览器读取既有新 Celery Run 并下载四份 CSV；关闭会话和 QA 容器后，主 `fbl` 五服务仍运行，独立数据库卷保留。见 [浏览器证据](../V2_SERIES_BROWSER_QA_2026-10-28.md)与 [CHG-20261028-006](../changes/2026-10-28-006-v2-series-browser-qa.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-28 私有 Run 独立抽样验算集成（开发者代执行）

标准库工具只读封存 CSV 和同 Run 私有观测产物，支持显式产物 SHA-256；未改 API、Worker、数据库或主容器。三个日期逐股键及数值核对通过。见 [验算证据](../HISTORICAL_COMPOSITE_INDEPENDENT_SPOTCHECK.md)与 [CHG-20261028-007](../changes/2026-10-28-007-independent-composite-run-spotcheck.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-28 独立 IC 只读验收链（开发者代执行）

新标准库验算器仅读取私有观测产物及既有 V2 复现 JSON，不改 API、Worker、数据库或主容器；可要求产物 SHA-256。见 [IC 验算](../INDEPENDENT_IC_RUN_AUDIT_2026-10-28.md)与 [CHG-20261028-008](../changes/2026-10-28-008-independent-ic-run-audit.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-28 分组与多空独立验算集成（开发者代执行）

新增标准库只读工具核对私有观测产物和 V2 保存结果，不修改运行服务或持久化数据；明确限制为 10 bps 固定成本、足够分组的历史模式。见 [分组验算](../INDEPENDENT_GROUP_RUN_AUDIT_2026-10-28.md)与 [CHG-20261028-009](../changes/2026-10-28-009-independent-group-run-audit.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-28 历史固定切分全链路集成（开发者代执行）

历史请求、任务参数、结果、报告、结论与离线同包复算接通固定 2024-07-01 切分；私有封存包在临时内存 SQLite 生成新 Run，严格 V2 校验通过。主 Compose 未重建，页面尚未浏览器实点。见 [验收](../HISTORICAL_FIXED_SPLIT_QA_2026-10-28.md)与 [CHG-20261028-010](../changes/2026-10-28-010-historical-fixed-split.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-29 固定切分隔离五服务真实验收（开发者代执行）

通过端口/卷预检后重建隔离 Web、API、Worker、DB、Redis；浏览器新 Run 成功，HTTP V2 三项校验通过。仅 QA 项目 `down` 且保留卷，主 `fbl` 仍 running(5)。见 [浏览器证据](../HISTORICAL_SPLIT_BROWSER_QA_2026-10-29.md)与 [CHG-20261029-001](../changes/2026-10-29-001-historical-split-browser-qa.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-29 成分同样本 IC 结果集成（开发者代执行）

合成诊断新增 `component_ic`，经既有结构化结果流进入工作台、V2 复现包和新 HTML 报告，不增数据库字段或新服务。私有历史包内存新 Run 严格 V2 与同包复算通过；主容器未部署本轮代码。见 [样本记录](../HISTORICAL_COMPONENT_IC_QA_2026-10-29.md)与 [CHG-20261029-002](../changes/2026-10-29-002-component-common-sample-ic.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-29 成分 IC 隔离异步链路（开发者代执行）

隔离五服务重建并经实际 Worker 完成新历史 Run，任务、工作台、归档报告及 HTTP V2 结果绑定同一 Run；验收后只关闭 QA 项目，主 `fbl` 仍 `running(5)`。见 [浏览器证据](../HISTORICAL_COMPONENT_IC_BROWSER_QA_2026-10-29.md)与 [CHG-20261029-003](../changes/2026-10-29-003-component-ic-browser-qa.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-29 成分 IC 归档回看集成（开发者代执行）

复用一份前端组件展示当前工作台和任务中心已保存结果，未新增服务、接口或数据库字段。隔离五服务浏览器验收新旧 Run 后关闭 QA 栈，主 `fbl` 仍 `running(5)`。见 [回看证据](../HISTORICAL_COMPONENT_IC_ARCHIVE_QA_2026-10-29.md)与 [CHG-20261029-004](../changes/2026-10-29-004-component-ic-task-archive.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-29 成分 IC CSV 归档链路（开发者代执行）

任务详情将已保存的成分 IC 原值直接生成客户端 CSV，完整 Run ID 随行写入；不增接口、服务或数据库字段。隔离浏览器实际下载并核对文件，QA 栈关闭后主 `fbl` 仍 `running(5)`。见 [下载证据](../HISTORICAL_COMPONENT_IC_CSV_QA_2026-10-29.md)与 [CHG-20261029-005](../changes/2026-10-29-005-component-ic-csv-export.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-29 成分逐日 IC 结构化留存（开发者代执行）

新 Run 在既有 `composite` 结果内保存逐日诊断，经现有任务、V2 复现与客户端导出链路传递；不增服务或数据库字段。隔离 Worker 新 Run 与 HTTP V2 通过，关闭 QA 栈后主 `fbl` 仍 `running(5)`。见 [逐日验收](../HISTORICAL_COMPONENT_IC_DAILY_QA_2026-10-29.md)与 [CHG-20261029-006](../changes/2026-10-29-006-component-daily-ic.md)。实际执行者：Codex；队长本人未签收。

## 2026-10-29 成分逐日曲线复用（开发者代执行）

前端复用已有 IC 曲线和日期核对组件读取保存的 `component_ic.daily`，未增加后端服务、接口或数据库字段。隔离五服务验证后关闭 QA 栈，主 `fbl` 仍 `running(5)`。见 [曲线验收](../HISTORICAL_COMPONENT_IC_CHART_QA_2026-10-29.md)与 [CHG-20261029-007](../changes/2026-10-29-007-component-daily-chart.md)。实际执行者：Codex；队长本人未签收。

## 2026-11-21 M1 独立 PBL 作业包（文档代生成）

按最新功能分工，A 的个人题目统一聚焦“M1 平台基础与任务运行模块”，覆盖身份权限、Run 状态、异步 Worker、持久化、报告索引与部署边界。四份成品为：[PBL1 作业1](../../outputs/pbl-assignments-2026-11-20/final/A_平台基础与任务运行_PBL1_作业1.docx)、[PBL1 作业2](../../outputs/pbl-assignments-2026-11-20/final/A_平台基础与任务运行_PBL1_作业2.docx)、[PBL2 作业1](../../outputs/pbl-assignments-2026-11-20/final/A_平台基础与任务运行_PBL2_作业1.docx)、[PBL2 作业2](../../outputs/pbl-assignments-2026-11-20/final/A_平台基础与任务运行_PBL2_作业2.docx)。题目、提交物和事实边界见[总索引](../PBL_INDIVIDUAL_ASSIGNMENTS_2026-11-21.md)及 [CHG-20261121-001](../changes/2026-11-21-001-four-member-pbl-assignment-pack.md)。姓名等信息仍为占位符；实际生成与排版核验者为 Codex，按约定不要求成员另行签收。

## 2026-11-21 M1 PBL 中期报告（文档代生成）

A 的两份中期报告聚焦 RBAC、Experiment/Run、Celery Worker、数据库持久化、部署和审计边界，使用 `backend/app/tasks.py` 真实片段说明任务执行组件。成品为 [PBL1 中期报告](../../outputs/pbl-midterm-reports-2026-11-21/final/A_平台基础与任务运行_PBL1_中期报告.docx)和 [PBL2 中期报告](../../outputs/pbl-midterm-reports-2026-11-21/final/A_平台基础与任务运行_PBL2_中期报告.docx)。结构、事实边界和占位符见[总索引](../PBL_MIDTERM_REPORTS_2026-11-21.md)及 [CHG-20261121-002](../changes/2026-11-21-002-four-member-pbl-midterm-reports.md)。实际生成与核验者为 Codex，按约定不要求成员另行签收。

## 2026-11-21 M1 PBL 中期报告扩写（文档代生成）

A 作为组长的两份报告已重点扩写：除 M1 的认证、Run、异步任务、持久化和部署外，新增模块化单体取舍、PostgreSQL/Redis 分工、完整 Run ID、后端权限、跨模块接口冻结、范围控制、质量管理、风险矩阵和最终交付组织。PBL1/PBL2 分别为 12/13 页，内容量高于其他成员且不占用 M2—M4 的个人成果。见[CHG-20261121-003](../changes/2026-11-21-003-expanded-pbl-midterm-reports.md)和[总索引](../PBL_MIDTERM_REPORTS_2026-11-21.md)。实际生成与排版核验者为 Codex，成员本人尚待填写身份信息并最终查看。

## 2026-11-21 M1 可提交图件（文档代生成）

组长新增 [五服务部署图](../../outputs/pbl-midterm-reports-2026-11-21/assets/A_platform_architecture.png)、[Run 状态机](../../outputs/pbl-midterm-reports-2026-11-21/assets/A_run_state_machine.png)、[异步任务时序图](../../outputs/pbl-midterm-reports-2026-11-21/assets/A_async_sequence.png)及[四模块集成契约图](../../outputs/pbl-midterm-reports-2026-11-21/assets/A_module_integration.png)，均已嵌入两份中期报告的相应章节。用途与代码依据见[图册索引](../PBL_MIDTERM_FIGURE_CATALOG_2026-11-21.md)及 [CHG-20261121-004](../changes/2026-11-21-004-midterm-submission-figures.md)。这些是设计图，不是队长本人实机截图。

## 2026-11-21 M1 中期报告内容深化（文档代生成）

A 的 PBL1/PBL2 均扩展为 17 页，增加权限与资源归属、异步异常分类、部署恢复检查、需求到证据追踪矩阵、8 个集成验收场景、组长阶段工作分解和架构取舍反思。正文提取量约为 9,844/8,851 字符，继续明显高于其他成员。深化内容对应 `backend/app/tasks.py`、Run/Artifact 模型、Compose/迁移/健康检查和最终人工验收边界，不使用空白页凑页数。见 [CHG-20261121-005](../changes/2026-11-21-005-midterm-content-depth.md)及[总索引](../PBL_MIDTERM_REPORTS_2026-11-21.md)。

## 2026-11-21 M1 证据与答辩深化（文档代生成）

A 的 PBL1/PBL2 进一步扩展为 20/19 页，新增认证、版本、Run、取消重试、产物和部署六类代码证据映射，补充单元、API、异步、容器、人工和文档六层验证边界，并形成故障处置、产品接口契约、组长答辩问答和最终提交清单。正文约 12,152/10,564 字符。见 [CHG-20261121-006](../changes/2026-11-21-006-midterm-evidence-and-defense.md)及[总索引](../PBL_MIDTERM_REPORTS_2026-11-21.md)。

## 2026-11-21 M1 权限与恢复设计图（文档代生成）

新增[后端授权路径](../../outputs/pbl-midterm-reports-2026-11-21/assets/A_permission_path.png)和[故障恢复核对顺序](../../outputs/pbl-midterm-reports-2026-11-21/assets/A_recovery_path.png)，分别嵌入 PBL1、PBL2。前者说明角色、Run 归属与派生产物的检查顺序；后者要求服务恢复后核对旧数据及新任务。两份报告均为 20 页，正文约 12,288/10,677 字符；图为代码依据支持的设计说明，不代替实机验收。见 [CHG-20261121-007](../changes/2026-11-21-007-midterm-design-diagrams-and-code-notes.md)。

## 2026-11-21 M1 多类型设计图扩充（文档代生成）

新增[异步任务故障分支](../../outputs/pbl-midterm-reports-2026-11-21/assets/A_task_failure_branches.png)、[研究任务领域模型](../../outputs/pbl-midterm-reports-2026-11-21/assets/A_domain_model.png)、[角色权限矩阵](../../outputs/pbl-midterm-reports-2026-11-21/assets/A_role_matrix.png)和[组长交付放行流程](../../outputs/pbl-midterm-reports-2026-11-21/assets/A_release_gate.png)。前两张嵌入 PBL1，后两张嵌入 PBL2；组长两份报告分别为 21/20 页。两份报告的 Celery 代码节选均补充关键行与验收观察。这些图是架构与验收设计材料，不能替代实际部署恢复记录。见 [CHG-20261121-008](../changes/2026-11-21-008-midterm-figure-expansion.md)。

## 2026-11-22 M1 独立图件附录撤回

此前曾制作独立图件附录，经过见 [CHG-20261122-001](../changes/2026-11-22-001-standalone-figure-appendices.md)。用户明确交付范围仅为四人的八份中期报告，因此附录已撤回；A 的图仍嵌在 [PBL1](../../outputs/pbl-midterm-reports-2026-11-21/final/A_平台基础与任务运行_PBL1_中期报告.docx) 与 [PBL2](../../outputs/pbl-midterm-reports-2026-11-21/final/A_平台基础与任务运行_PBL2_中期报告.docx) 正文。见 [CHG-20261122-002](../changes/2026-11-22-002-withdraw-figure-appendices.md)。

## 2026-12-22 M1 平台基础与任务运行

实际执行者为 Codex，按团队约定代执行本模块验收。对应代码、决策和复核步骤见 [CHG-20261222-001](../changes/2026-12-22-001-course-release-verification.md)。

- 主站更新前完成 PostgreSQL 备份并核对归档目录。迁移后五个服务健康，三种角色登录、Worker 响应和旧报告下载通过。升级前后均有 3 个数据版本、27 个成功任务和 27 份报告。
- 在隔离栈运行中取消 `eda2afc5`，数据库记录为已取消、25%、无产物。重试 `46833241` 完成，进度 100%，生成指标、观测与报告三项产物。另用两个数据库会话验证生成报告期间的取消请求不会被成功状态覆盖。
- 后端 343 项通过。合成 300 股 × 756 日完整任务 3.966 秒，主站六类 HTTP 查询最高 85.7 毫秒。未计并发、网络排队和浏览器渲染。因镜像源返回 403，本次使用清单一致的本地镜像，未做无缓存安装。
- 升级前备份已在断网临时 PostgreSQL 16 中还原，核对旧版号和各表数量。未做主库切换。新增只读产物检查和 3 项回归测试。

## 2026-12-22 M1 研究任务与部署

实际执行者为 Codex，按约定代执行。隔离栈通过端口和挂载检查，真实 Worker 任务 `cfb83837` 成功。主站原有 27 个成功任务，部署前没有活动任务。更新 Web、API 和 Worker，无数据库迁移。已核对主站两个接口默认关闭中性化。

代码位置和复核步骤见 [CHG-20261222-002](../changes/2026-12-22-002-neutralization-and-research-report.md)。

## 2026-12-22 真实行业与市值数据接入

实际执行者为 Codex，代执行本模块验收。隔离栈三次 Worker 任务完成。部署后主站存储核对覆盖 5 个数据版本，无异常。测试任务与原主库隔离。 见 [CHG-20261222-003](../changes/2026-12-22-003-real-a-share-exposures.md)。

## 2026-12-22 滚动 IC 加权与样本外验证

Codex 代执行本模块验收。隔离栈运行研究并核对 V2 复现包。更新主站 API、Worker 和网页后均健康，原有 27 个成功任务及 27 份报告数量不变。 见 [CHG-20261222-004](../changes/2026-12-22-004-rolling-ic.md)。

## 2026-12-22 沪深 300 历史动态池

Codex 代执行本模块验收。隔离栈完成 60 日和 116 日训练任务。主站发布历史包后原有 27 个成功任务和 27 份报告数量不变。 见 [CHG-20261222-005](../changes/2026-12-22-005-dynamic-hs300.md)。

## 2026-12-23 组合风险分析

Codex 代执行本模块验收。隔离任务与主站分开执行。新版和旧版历史快照都通过全量复算，旧版保留原字段。 见 [CHG-20261223-001](../changes/2026-12-23-001-portfolio-risk.md)。

## 2026-12-23 多因子组合权重优化

Codex 代执行本模块验收。普通组合与历史动态池均已接入独立策略配置，隔离运行的复现包、历史复算与 HTML 摘要核对通过。 见 [CHG-20261223-002](../changes/2026-12-23-002-weight-optimization.md)。

## 2026-12-23 沪深300历史动态池行业与市值中性化

Codex 代执行本模块验收。隔离注册、发布、异步执行及 V2 复算通过。主站保留旧包、27 个成功任务和 27 份报告。 见 [CHG-20261223-003](../changes/2026-12-23-003-hs300-neutralization.md)。

## 2026-12-23 沪深300次日开盘交易回测

Codex 代执行本模块验收。隔离任务走完注册、发布、排队、执行与 V2 复算。对照同参数未开模拟的容器快照，原研究结果逐字段一致。 见 [CHG-20261223-004](../changes/2026-12-23-004-next-open-execution.md)。

## 2026-12-23 持仓风险约束与沪深300指数增强回测

Codex 代执行本模块验收。主站启用独立指数包，旧包保持原口径。隔离环境实测异步任务与跨环境复算，旧交易账户快照也通过。 见 [CHG-20261223-005](../changes/2026-12-23-005-index-enhancement.md)。

## 2026-12-23 沪深300六年历史研究

Codex 代执行本模块验收。主站保留 3 个旧版包、27 个成功任务和 27 份报告，新增独立六年版本。验证研究员访问与隔离环境异步执行。 见 [CHG-20261223-006](../changes/2026-12-23-006-multiyear.md)。

## 2026-12-23 公告日财报与基本面因子

Codex 代执行本模块验收。发布独立财报版，保留四个历史版本和 27 份已有报告。统一财报研究的对数市值算法，容器 ROE 联合中性化任务在 Mac 严格复算通过。 见 [CHG-20261223-007](../changes/2026-12-23-007-financial.md)。

## 2026-12-23 量价与基本面混合组合

Codex 代执行本模块验收。核对自选任务创建、参数重试、版本与原有任务保留。隔离环境八因子异步任务回到 Mac 复算一致。 见 [CHG-20261223-008](../changes/2026-12-23-008-mixed.md)。

## 2026-12-23 智能因子筛选与边际贡献

Codex 代执行本模块验收。筛选配置校验与重试通过。主站更新后五个历史版本、27 个成功任务和 27 份报告均保留。 见 [CHG-20261223-009](../changes/2026-12-23-009-screening.md)。

## 2026-12-23 滚动动态筛选

Codex 代执行本模块验收。主站五服务健康，原 27 个任务和报告保留。新配置可重试。 见 [CHG-20261223-010](../changes/2026-12-23-010-dynamic-screen.md)。

## 2026-12-23 V1.0 课程版交付

Codex 代执行本模块验收。五个服务健康。正式任务由研究员账户提交并通过 Worker 完成，主站累计 28 个成功任务和 28 份报告。 见 [CHG-20261223-011](../changes/2026-12-23-011-final.md)。

## 2026-12-24 报告预览与范围复核

Codex 代执行本模块验收。仅重建 Web 后五服务健康，研究员可进入报告中心并在两个任务间切换。 见 [CHG-20261224-001](../changes/2026-12-24-001-report-preview.md)。

## 2026-12-24 Parquet 与 DuckDB

Codex 代执行本模块验收。主站五服务健康，10 个版本巡检无异常，保留 28 个成功任务及 28 份报告。 见 [CHG-20261224-002](../changes/2026-12-24-002-parquet-duckdb.md)。

## 2026-12-24 页面与性能优化

Codex 代执行本模块验收。完成摘要接口鉴权核对，28 项列表响应减少约 99.4%，五项服务健康。 见 [CHG-20261224-003](../changes/2026-12-24-003-workspace-ui.md)。

## 2026-12-24 v1.1.0 最终回归

Codex 代执行本模块验收。恢复主库副本并部署同批镜像，五服务健康，API、Worker 与宿主源码指纹相同。 见 [CHG-20261224-004](../changes/2026-12-24-004-release.md)。
