# CHG-20261222-003 真实 A 股行业和历史总市值接入

- 2026-12-22，基线 `2f6bc3c`。本记录与代码一同提交。
- 按队长最新安排，正式文档与 PDF、Word 导出留到项目收尾。本轮只维护工程记录，不生成提交材料。此前文档依赖试装仅涉及本机虚拟环境，没有修改项目依赖清单，字体未入库。

## 决策过程

原有 BaoStock 样本使用后复权价格，不能直接乘总股本。按交易所、证券代码和日期连接东方财富估值明细 `RPT_VALUEANALYSIS_DET`，采用 `TOTAL_MARKET_CAP`，另用同一条记录的 `CLOSE_PRICE × TOTAL_SHARES` 验算人民币元。来源示例见[东方财富估值分析](https://data.eastmoney.com/gzfx/detail/600519.html)。保留来源 JSON、输入与输出摘要，复算不依赖联网。两项数值来自同一供应商，数值一致不能证明供应商数据准确。

BaoStock 行业查询断连并超时，协会源表未能下载。使用历史估值行中的 `BOARD_CODE` 和 `BOARD_NAME`，不按当前行业自行倒填。接口没有提供分类公告时间和修订史，故 `industry_point_in_time_verified=false`。标签期内没有变化也不足以证明当时可见。

原 10 股回归最小自由度为 2，新增固定样本。对 2024-01-02 当天 300 个成分的原始小写代码按 SHA-256 升序取前 50 个，未按收益或后续留存筛选。600837.SH 两次查询无数据，保留上游 9201 响应，明确列为缺失，不替补。只允许对该类空响应显式排除，默认遇缺失报错。两套样本用于普通 CSV 路径，原历史股票池研究逻辑保持不变。

## 修改内容与对应位置

| 位置 | 变更 |
| --- | --- |
| `tools/fetch_a_share_exposures.py` 的 `request_url`、`parse_valuations`、`combine`、`fixed_50_prices` 和 `build` | 下载、验证券与分页、校验本地日历及原始行情摘要、精确合并、封存和重放。选股范围固定，停牌与 ST 行不进入计算 |
| `backend/app/services/exposure_data.py` 的 `ExposureCheck`，`datasets.py` 的 `_validate_csv` 和 `cn_csv_adapter.py` 的 `_adapt_cn_stock_csv` | 校验声明格式、代码、日期、股本及市值，阻止二次适配丢弃审计字段，记录有效覆盖与缺失 |
| `backend/app/services/runs.py` 的 `execute_research_run`、`conclusions.py` 的 `build_run_conclusion` 与 `reports.py` 的 `_dataset_risk_disclosures` | 现有结果保留数据版本的市值核对摘要，自动披露来源及固定样本限制 |
| `frontend/src/dataset-alerts.ts` 的 `importedCsvProvenanceNotice`、`main.tsx` 的 `ExposureAudit` 与 `ExposurePanel`、`layout.css` 的 `.market-audit` | 展示行业数、数据缺口、总市值误差、自由度与单股行业日。低于 5 个自由度只做提示 |
| `backend/tests/test_market_exposures.py` 和 `frontend/tests/dataset-alerts.test.ts` | 校验错日、错股、缺行、篡改、停牌、缺失证据、重建与页面提示 |
| `docs/CHANGE_INDEX.md` 与 `docs/member-deliverables/` 各模块本日记录 | 记录决策和四模块代执行结果 |

## 验证与结果

- 数据只在本机 `data/real/`。复核两个快照分别使用 `.venv/bin/python tools/fetch_a_share_exposures.py data/real/exposures-2024h1-20261222 --verify` 和 `.venv/bin/python tools/fetch_a_share_exposures.py data/real/exposures-fixed50-2024-20261222 --fixed50 --allow-unavailable 600837.SH --verify`。均逐字节重建成功。重采时使用新目录并将 `--verify` 改为 `--download`。网络来源可能更新，未获授权不得再分发。
- 10 股 117 日，1,170 行，7 个行业。全年 49 股 242 日，34 个行业，11,841 行。原 50 股中两只各有 17 个停牌日，剔除一只无估值证券后可用股票中排除 17 行。两套数据的最大市值差均为 0.00 元。
- 隔离项目 `factorlab-browser-qa-exposure-kk0tml` 实测浏览器导入、发布、联合中性化和 Celery。`757d6325` 与 `8d3958ce` 分别覆盖 96 和 221 个有效信号日，960 和 10,791 条观测。NumPy 从行情重建连续 20 日动量、MAD 裁剪、全套行业指示变量与对数市值回归。与 Worker 的标准化残差最大差分别约 3.90×10⁻¹²、7.52×10⁻¹³，次日收益逐条一致。全年等权组合 `37671074` 也成功，最小自由度 13，单股行业日 5,304 个。
- `.venv/bin/python -m unittest discover -s backend/tests -q` 355 项、`npm test --prefix frontend` 95 项及前端生产构建通过。重建主站的三个应用服务，原库新增 `cn_daily_exposures` 和 `cn_fixed50_2024`，文件摘要与对应清单相同。主站 5 个数据版本的存储核对无异常，研究员可选择全年版本并使用联合中性化。验收任务只在隔离栈运行。

## 风险、回退与未决事项

固定样本缺失一只股票，行业分布不均，不能代替完整指数和全市场检验。全年文件不含 PE，不支持市盈率因子。上传校验只验证文件内部一致性，完整来源核实需保留本机原始响应和清单。无需迁移数据库，回退时保留现有数据版本、快照和源代码，切回旧数据版本即可。暂不制作正式文档。
