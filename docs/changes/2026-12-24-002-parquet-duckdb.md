# CHG-20261224-002 Parquet 行情与 DuckDB 查询

2026-12-24，基线 3295c7b。

## 决策过程

保留 PostgreSQL 管理权限、版本与任务。新行情版本同时保存来源版本文件和类型固定的列式快照，以便核对原始输入并按条件读取研究字段。DuckDB 嵌入 API 和 Worker，使用服务端固定语句、绑定参数和单文件访问权限。按证券筛选之前先确定全样本交易日期，避免缺行证券改变收益期。历史包已有独立清单和校验，保持原文件和计算方式。保留旧观测格式供实验对比，另存可下载矩阵。

## 修改内容与对应位置

- `backend/pyproject.toml` 固定 DuckDB 2.0.1。`backend/app/services/columnar.py` 的 parquet_source、write_table、research_rows 和 query_prices 实现受限解析、分批写入、研究读取和条件查询。
- `backend/app/services/datasets.py` 的 import_prices、verify_dataset_file 统一导入与双文件核验。`backend/app/services/market_calendar_audit.py` 和 `backend/app/services/storage_audit.py` 处理日历与文件巡检。
- `backend/app/services/runs.py`、`backend/app/services/observation_artifact.py` 的 _matrix、`backend/app/services/reproducibility.py`、`backend/app/schemas.py` 保存和传递矩阵摘要。`backend/app/main.py` 提供行情筛选和鉴权下载。`backend/app/services/reports.py` 与 `tools/verify_report_delivery.py` 区分来源和核对风险披露。
- `frontend/src/main.tsx`、`frontend/src/dataset-alerts.ts`、`frontend/src/layout.css` 提供格式选择、快照信息、查询、矩阵下载和窄屏布局。样本见 `data/sample/daily_prices.parquet`，操作见 [数据格式](../DATASET_FORMAT.md)。
- `backend/tests/test_columnar.py`、`backend/tests/test_storage_audit.py`、`frontend/tests/dataset-alerts.test.ts` 覆盖格式一致性、权限、损坏、孤立文件和页面提示。

## 验证与结果

Mac 后端 417 项、前端 109 项、生产构建和手算基准通过。300 × 756 合成基准完整运行 4.565 秒。隔离 Compose 中的 2024 年固定样本含 49 只证券、11,841 行，CSV 与 Parquet 快照 SHA-256 一致。000157.SZ 在 1 月 2 至 8 日命中 5 行。四因子联合中性化、滚动 IC 训练 30 日、调仓间隔 10 日，cbea16e0 与 44f4a210 的全部结果字段一致，9,272 × 8 矩阵双向 EXCEPT ALL 差异为零，结果一致性和 HTML 交付核验通过。

2020—2025 年历史包回放 20530743 与原任务 8a82e8b9 结果相同，矩阵 68,203 × 12，下载摘要一致。浏览器完成合成样本导入发布、查询与真实任务矩阵下载，390、820、1280 像素页面均无水平溢出。主站使用本地缓存镜像与固定版本安装包更新，五个服务健康，10 个版本巡检无异常，28 个成功任务和 28 份 HTML 报告保持不变，旧报告下载与原文件相符。

## 风险、回退与未决事项

旧任务没有新矩阵，旧版本不自动转换。回退前暂停新任务，备份数据库和数据目录，旧代码不能读取新上传的 Parquet 输入。此次未改变数据库结构，未进行全站版本冻结。下一步复核主要页面与最终全链路。
