# CHG-20261222-001 课程版任务取消、数据追溯与同样本检验

- 日期 2026-12-22
- 类型 功能修复、部署及验收
- 状态 已在 Mac 及本机 OrbStack 验证，基线 `919815c`，与本次改动一同提交
- 执行 Codex 代执行 A、B、C、D 模块检查。未代签成员姓名，未修改作业、中期报告或分工表。

## 背景与目标

队长要求检查进度并尽可能完成项目。对照[验收矩阵](../PRD_ACCEPTANCE_MATRIX_2026-10-14.md)，课程流程已经可以运行，但研究轮询会锁住取消按钮，报告生成时收到的取消请求有可能被成功状态覆盖。实验比较还可能把不同日期的 IC 均值并列，成分 IC 导出缺少离线核对。此次优先修复影响结果可信度和交付的问题。

## 决策过程

1. 运行中取消采用阶段检查。强制结束 Worker 容易留下半份报告。先准备文件，最终由同一任务行上的条件更新决定能否发布，数据库只提交一次成功结果。用独立测试目录防止回归测试写入本机历史产物。
2. 数据版本分开记录创建人和首次发布人，账号仅向管理员显示。保留适配前后两个摘要，可以分别核对原始上传和研究实际输入。以往未记录的操作者无法可靠还原，迁移留空。
3. 同一日期、同一证券的观测交集仍可能包含某个任务因子恒定的日期。再次求各任务有效 IC 日期的交集，分别计算全区间和验证期。没有交集时说明原因，不以零代替。
4. 浏览器下载和研究计算分层验证。用同任务复现包检查 CSV，用逐股观测检查指标，再用小样本的原始价格直接验算动量 IC。三个步骤回答不同问题。
5. 镜像源返回 403。检查本地应用镜像的依赖清单与仓库一致后才使用可选覆盖配置，保留正常在线构建入口。测试写入独立的数据库和文件目录，主库备份后迁移，主站只做业务读取验证。

## 修改内容与对应位置

| 作用 | 代码或文档位置 | 改动 |
| --- | --- | --- |
| 任务终态 | `backend/app/services/runs.py` 的 `add_run_log`、`execute_research_run`、`_publish_results`，`backend/app/main.py` 的 `cancel_task` | 记录阶段进度，历史因子间检查取消，暂存观测和 HTML，成功状态、产物引用及日志同事务提交。排队撤销通知失败保留安全警告 |
| 数据迁移与权限 | `backend/alembic/versions/20261222_0005_dataset_actors.py` 的升级及降级，`backend/app/models.py` 的 `DatasetVersion`，`backend/app/schemas.py` 的 `DatasetVersionResponse`，`backend/app/main.py` 的 `_dataset_response` 及导入、登记、列表、详情、发布路由 | 记录操作账号，按角色返回，适配后保留原文件 SHA-256 |
| 输入与发布 | `backend/app/services/datasets.py` 的 `validate_csv`、`import_csv`、`register_hs300_bundle`、`publish_dataset_version`，同目录 `cn_csv_adapter.py` 的 `adapt_cn_stock_csv`、`sample_data.py` 的 `load_price_file` | 严格解析 CSV，限制输入长度，统一日期与证券代码的空白处理，条件更新保护首次发布人 |
| 研究比较 | `backend/app/services/comparisons.py` 的 `_summarize_ic_dates`、`_matched_ic_summary`、`compare_runs`、`comparison_csv`、`comparison_html` | 共同有效天数沿用 `min_valid_ic_dates` 返回，增加 `ic_date_sets_differ`，同步页面及导出提示 |
| 研究工作台 | `frontend/src/main.tsx` 的 `runResearch`、`taskAction`、`openTask`、`focusTask`、`logout`，`frontend/src/research-task.ts` 的 `latestResearchTask` | 拆分轮询与操作状态，取消和重试可用，清除阻挡所选任务的筛选。轮询中断后按任务 ID 恢复，忽略过期响应 |
| 导入页面 | `frontend/src/main.tsx` 的 `uploadDataset`、`previewAdapter` 和版本卡片，`frontend/src/adapter-upload.ts` 的 `csvQualityIssues`，`frontend/src/layout.css` 的 `.dataset-history`、`.csv-issues` | 显示版本信息、两个摘要、至多 20 条具体错误 |
| 交付复核 | `tools/verify_series_exports.py` 的 `verify_series_exports`、`main` | 新增 `--component-ic-csv` 与 `--component-ic-daily-csv`，保留仅有汇总的旧任务兼容性，拒绝缺项、错序及非有限值 |
| 部署 | `docker-compose.cached-build.yml` 的 `api`、`worker`、`web` | 可选源码重建，构建步骤关闭网络，依赖文件不一致即中止 |
| 自动化 | `backend/tests/` 下 `test_api_journey.py`、`test_datasets.py`、`test_persistence.py`、`test_comparisons.py`、`test_matched_comparison_golden.py`、`test_series_exports.py`，`frontend/tests/` 下 `adapter-upload.test.ts`、`research-task.test.ts` | 覆盖权限、并发、畸形 CSV、渲染期间取消、磁盘失败、有效日期差异、导出与页面状态 |
| 测试隔离 | `backend/tests/` 下 `test_comparison_export_verifier.py`、`test_comparisons.py`、`test_composite.py`、`test_conclusions.py`、`test_persistence.py`、`test_reports.py`、`test_reproducibility.py` 的测试初始化 | 使用临时数据根目录并恢复原环境变量 |
| 说明和证据 | `README.md` 首页，`docs/` 下 `PRD_ACCEPTANCE_MATRIX_2026-10-14.md` 的当前进度与矩阵、`TASK_EXECUTION.md` 的取消语义、`DATASET_FORMAT.md` 的版本追溯、`EXPERIMENT_COMPARISON.md` 的同样本统计、`SERIES_EXPORT_VERIFICATION.md` 的成分核对、`ORBSTACK_DEPLOYMENT.md` 的镜像源故障处理、`CHANGE_INDEX.md` 和 `member-deliverables/` 四份 12 月 22 日记录 | 更新查阅入口、可执行步骤和验收边界 |

### 备份恢复与存量复查

在断网的临时 PostgreSQL 16 容器中，用 pg_restore 的 --exit-on-error、--no-owner、--no-privileges 选项从标准输入恢复备份。恢复到迁移前的 20261010_0004，包含 3 个版本、27 个成功任务、27 份报告、27 份指标和 1 条观测产物记录。数据库目录在临时内存盘中，恢复未接触主库，不涉及权限所有者复原。

数据库还原不能证明磁盘文件可读。因此新增 tools/audit_run_artifacts.py 的 audit_run_artifacts、file_problem 和 main，按任务核对登记数量、归属路径与文件 SHA-256。backend/tests/test_run_artifact_audit.py 覆盖历史报告、新观测、文件缺失、篡改、重复、错路径和取消任务误挂产物。操作步骤见 [OrbStack 部署说明](../ORBSTACK_DEPLOYMENT.md) 的升级后只读复查。主站 3 个数据版本、27 份报告和 1 份观测文件核对通过。26 个成功任务未登记逐股观测，单独计数，无法由现有记录恢复其严格同样本分析。检查不会改写历史结果或删除未登记目录。

## 验证与结果

### A · 服务、任务与性能

- 基线后端 329 项通过。修改后 `.venv/bin/python -m unittest discover -s backend/tests -q` 通过 343 项，`npm test --prefix frontend` 通过 92 项，`npm run build --prefix frontend` 和 `.venv/bin/python tools/verify_golden_research.py` 通过。回归覆盖第二会话在报告生成中请求取消和模拟写盘失败，两种情况均无可见成功产物。
- `tools/verify_compose_config.py` 和 `tools/verify_historical_qa_compose.py` 检查通过。独立项目 `factorlab-historical-qa-1222-9wvm70` 使用端口 15122、18022 和只读历史包。浏览器提交并取消 `eda2afc5`，数据库为 CANCELLED、25%、0 项产物。点击重试得到 `46833241`，SUCCESS、100%、3 项产物。验收后停止隔离服务并保留卷。
- 主库迁移前保存本机 `data/runtime/backups/main-predeploy-919815c-20261222-9wvm70.dump`，通过 `pg_restore -l` 检查目录。迁移后主站五服务健康。新旧数据版本均为 3 个，成功任务和报告均各 27 个。`tools/check_demo_readiness.py --require-report-fallback --max-active-age-minutes 10 --check-worker` 复核了三种角色、20 股 2,400 行演示数据、六因子、旧报告下载及 Worker 响应。浏览器成功打开本机 5173 端口登录页。
- `tools/benchmark_prd_scale.py` 在本机 SQLite 测量合成数据 300 股 × 756 日，共 226,800 行，220,500 条有效观测，完整任务 3.966 秒，低于 60 秒目标。不含导入、排队或并发压力。`tools/benchmark_page_queries.py` 对主站六类 HTTP 入口分别预热后测量五次，最大 85.7 ms，来自任务列表。未计入浏览器绘制。

### B · 数据版本

- 临时 SQLite 数据库从 `20261010_0004` 升至 `20261222_0005`、降级再升级，旧记录保留，两项新字段为空。PostgreSQL 主库完成正向升级。接口测试覆盖两个管理员分别创建、发布，过期请求不会覆盖首次发布人，非管理员不显示账号。
- 隔离页面提交含负收盘价和非数值价格的 CSV，HTTP 422，页面定位第 2、3 行。改用修正后的 6 股 138 行中文字段样本，通过预览、导入和发布，原始摘要前缀 `ecbf49bf`、标准化摘要前缀 `84aa3166`。数据库核对 `ede98045` 成功且绑定 `qa_dec_2026` 的 138 行版本。

### C · 研究结果

- `test_matched_comparison_golden.py` 的反例中，两任务取共同证券后各有 4 个有效日，实际共有 3 日。两份摘要的 IC、Rank IC 均值均为 1/3，验证期无共同有效日，不能比较。页面接口、HTML 和 CSV 使用同一判断。
- `tools/verify_real_a_share_sample.py` 读取本机 2024 上半年 10 股、117 日、1,170 行快照，完成五因子检查。从价格独立计算的 96 日动量 IC 最大绝对误差约 2.22×10⁻¹⁶，验证期共同有效日 58 天。
- `tools/verify_historical_api_journey.py --require-v2` 通过隔离 Celery 执行封存包 `hs300_2024_0375298bd2c8ac52`。任务 `c9ff1e4a-7ee1-41f1-989f-6061fb580044` 在 242 个交易日得到 72,366 条有效观测。`tools/verify_independent_ic_from_observations.py`、`tools/verify_independent_groups_from_observations.py` 和 `tools/verify_research_result_consistency.py --require-v2` 通过。IC 与 Rank IC 的最大绝对差约 1.11×10⁻¹⁶，五组及扣费多空结果与逐股观测复算一致。

### D · 浏览器与文件

- 模拟轮询返回 503 后能从任务中心找回原任务。容器浏览器进一步验证运行中取消、重试、中文数据纠错和历史报告下载。重建隔离应用服务后仍能找到原任务。
- 实际下载的复现 JSON 与接口文件一致。`tools/verify_series_exports.py --require-v2` 核对六份浏览器 CSV，共 242 + 242 + 1,210 + 242 + 4 + 968 = 2,908 行。`tools/verify_live_report_delivery.py --browser-file` 验证原归档 124,373 字节，含交付提示的副本 124,927 字节，浏览器文件与交付副本一致。

## 风险、回退与未决事项

- 文件系统和数据库没有跨资源事务，进程在改名后、提交前崩溃可能留下孤立目录。回退时先停止任务写入，备份数据卷和文件，核对任务 ID 后再处理。数据库已在隔离环境完成还原，外部行情和产物需另行备份，尚未做整机灾备切换。降级到 `20261010_0004` 会移除新增账号字段，回退前须另存追溯信息并保留对应源码。
- 本次使用本地受信任镜像及已有私有行情，未验证无缓存安装、全市场财务披露时点、全部成分生效日、行情再分发授权或真实交易收益。私有行情与备份不上库。
- 当前结论适用于 Mac 课程范围。队长本人产品实测仍待补。依现有约定暂缓 Windows 部署和正式演示，完整 PRD 的其他偏差见[验收矩阵](../PRD_ACCEPTANCE_MATRIX_2026-10-14.md)。
