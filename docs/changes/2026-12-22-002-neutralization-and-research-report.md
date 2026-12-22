# CHG-20261222-002 行业、市值中性化和研究报告

- 日期 2026-12-22
- 基线 `ae8dc83`，功能和记录同次提交，Mac 本机验证
- 实际执行者为 Codex。按四个功能模块记录，未修改个人作业文件。

## 决策过程

用户要求优先实现中性化和专业研究报告。普通 CSV 已可保留总市值，增加逐日行业列即可按当时的分类建模，无需新数据库表。为避免用当前行业回填历史，按信号日期和证券精确连接。字段不足时明确拒绝，保留原任务默认行为。历史沪深 300 封存包缺少两个字段，继续按原口径运行。

单因子在 MAD 后处理，组合先按既有定义合成，再剔除组合的暴露。用组内中心化及单斜率求解等权最小二乘，可独立手算并避免新运行依赖。严格交集比较复用最终得分，不重复加工。调整前后只比较共同可计算的日期。新报告直接取已归档序列构造研究要点和月度表，保留原 HTML 的下载校验与打印能力。

## 修改内容与对应位置

| 内容 | 代码或文档位置 |
| --- | --- |
| 数据读入与接口 | `backend/app/domain/research.py` 的 `PriceRow`、`backend/app/services/sample_data.py` 的 `load_price_file`、`cn_csv_adapter.py` 的字段映射与版本 1.4.0、`backend/app/schemas.py` 的三种研究请求 |
| 计算、预检及复现 | `backend/app/domain/neutralization.py` 的 `check_exposures`、`prepare_signal`、`neutralize`、`paired_summary`，`backend/app/services/runs.py` 的创建和执行函数，`comparisons.py` 的 `compare_runs` 与 `_matched_ic_summary` |
| 研究结论与报告 | `backend/app/services/conclusions.py` 的 `build_run_conclusion`，`reports.py` 的 `_dataset_risk_disclosures`、`_research_brief`、`_exposure_section`、`build_report_html` |
| 操作和样本 | `frontend/src/research-config.ts` 的请求身份与预检、`frontend/src/main.tsx` 的风险暴露选择、`ExposurePanel` 和实验对比，`frontend/src/layout.css` 的结果布局、`frontend/public/neutralization-demo.csv` 与 `.gitattributes` 的换行约定 |
| 自动化 | `backend/tests/test_neutralization.py` 的手算与异常样本、`test_cn_csv_adapter.py` 的版本断言、`test_api_journey.py` 的单因子及组合分段、对比与报告用例，`frontend/tests/research-config.test.ts` 的请求校验 |
| 文档 | `README.md`、`docs/NEUTRALIZATION.md` 的操作与口径，`docs/` 下 `DATASET_FORMAT.md`、`CN_DATA_ADAPTER.md`、`SINGLE_FACTOR_ANALYSIS.md`、`MULTI_FACTOR_ANALYSIS.md`、`EXPERIMENT_COMPARISON.md` 的对应规则，PRD 验收矩阵、变更总索引及四份模块记录 |

## 验证与结果

- `.venv/bin/python -m unittest discover -s backend/tests -q` 通过 349 项。`npm test --prefix frontend` 通过 93 项，`npm run build --prefix frontend` 成功。手算覆盖两行业、单位变更、行业迁移、残差全零、自由度不足和共线市值。
- 独立项目 `factorlab-browser-qa-neutral-ev5ey9` 通过隔离预检。浏览器导入发布 756 行模拟 CSV，选市盈率、5 组、联合控制、2025-03-03 起验证，Worker 任务 `cfb83837-6813-4eda-ac5d-0f86a4b09595` 成功。三个月共同有效 62 日，744 条观测，调整前后 IC 为 0.1774 和 −0.0916，Rank IC 为 0.2058 和 −0.1253。
- 本机 NumPy 2.5.4 将每个行业编码成一列指示变量，追加一列对数总市值。逐日对 MAD 裁剪后的市盈率用 `numpy.linalg.lstsq` 求解，残差按总体标准差缩放后逐条对照 Worker 观测文件。最大绝对差约 9.38×10⁻¹³。相关系数复核沿用观测文件的收益标签，未独立重建价格收益。NumPy 只用于验收。
- 报告中心的浏览器预览与下载均成功。核对任务 ID、模拟数据提示、方向反转说明和月度表。安装到主站后，两个普通研究接口的 OpenAPI 均返回四项选择且默认关闭，下载样本与仓库字节一致。三项应用服务使用缓存构建，无数据库迁移。部署后再次执行 tools/audit_run_artifacts.py，主站 27 份报告及 1 份已登记的逐股文件核验通过，26 个旧任务无观测记录。隔离服务已停止并保留卷。

## 风险、回退与未决事项

本轮验证使用模拟行业与模拟行情。实际研究还需同一信号日可用的行业归属、总市值和授权证据，未接入新的真实行业数据源。控制因子分数不能保证持仓中性。报告提供离线 HTML，PDF 沿用浏览器打印，未新增服务端 PDF。旧报告不回写。需要恢复原研究口径时选择关闭中性化并创建新任务。版本回退应同时恢复 API、Worker 和前端，保留新任务的结果和对应源码。
