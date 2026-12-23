# CHG-20261223-003 沪深300历史动态池行业与市值中性化

基线 3cd14da，2026-12-23。仅更新工程记录。

## 决策过程

保留原始 2024 年成分、交易日历和后复权行情。用东方财富 RPT_VALUEANALYSIS_DET 的证券代码与当日日期精确关联，按 BOARD_CODE 分行业，以未复权收盘价乘总股本验证人民币总市值。原始估值响应进入新包文件哈希，旧任务保持原有输入。仅服务明确返回 9201 且失败、结果为空时记录整只证券缺失。网络错误、部分日期缺失、错股或金额不符阻止封包。

控制对象为合成得分。启用时先去除无估值证券，训练成分 IC 仍按中性化前的标准化因子计算。对每个信号日的组合分数做等权回归，选择行业、对数总市值或二者，标准化残差后再筛掉次日无收益记录。基准策略同样处理。原始因子审计与额外的估值剔除分开记录。默认不开启，普通任务参数与历史任务隔离。

## 修改内容与对应位置

- `tools/build_hs300_exposures.py` 的 download 和 build 负责增量拉取与封包。`tools/fetch_a_share_exposures.py` 与 `backend/app/services/exposure_data.py` 共享 parse_valuations。`backend/app/services/historical_exposures.py` 的 load_exposures 及 datasets.py 的 register_hs300_bundle 核对完整性、逐日匹配和覆盖。
- `backend/app/schemas.py`、`backend/app/services/runs.py` 的 create_historical_run 和 execute_research_run 处理参数与复验。`backend/app/domain/walk_forward.py` 的 historical_scores、historical_walk_forward、add_historical_controls 处理权重、截面和对照。
- `frontend/src/main.tsx` 的 HistoricalCoverage、历史配置与 `frontend/src/research-config.ts` 管理展示、请求与结果键。`backend/app/services/reports.py` 和 conclusions.py 写入样本边界和诊断。
- `tools/verify_dynamic_universe.py`、`tools/verify_historical_recomputation.py` 核对原始缺口和重算。`backend/tests/test_historical_exposures.py`、test_api_journey.py 与 `frontend/tests/research-config.test.ts` 覆盖错配、文件改动、无标签顺序与配置隔离。

## 验证与结果

- 本地运行 python `tools/build_hs300_exposures.py` data/real/bundles/hs300_2024_0375298bd2c8ac52 data/real/hs300-exposure-20261223 --download，复用 50 份全年缓存。去掉下载开关重放得到同一版本 hs300_2024_fda6add82f2a06b7。904 个文件，242 日，328 只，83 行业。sh.600837 和 sh.601989 各缺 242 日。72,116 / 72,600 条匹配，金额最大差异 0 元。
- 隔离 HTTP 全年等权联合控制有 71,951 条有效观测。两次调仓共核对 28 个调入信号与 28 个调出前标签。7 月起滚动 IC 配行业、ICIR 配市值、优化配联合均为 7 段 125 日 37,111 条。四组通过 V2、逐日及无标签 CSV、HTML 摘要、成分收益独立检查与重算。
- NumPy 读取原始估值和导出得分，独立检查等权 236 日、各滚动 120 日完整截面。适用的组内均值和对数规模相关绝对值均低于 1e-12。剩余日期存在无标签信号，以全信号回归诊断和单测检查。
- OrbStack 隔离浏览器任务复现优化联合结果。Mac 和 Linux 在 7 月 4 日两项近零残差诊断出现小于 1e-16 的差异，仅这两字段在双方均为浮点且绝对值不超过 1e-14 时按数值零比较。IC、权重和收益仍严格比较。主站双版本已发布，原 27 个成功任务与报告未变。后端 377 项、前端 100 项、生产构建及手算黄金样例通过。

## 风险、回退与未决事项

历史行业的当时可见性及修订未得到独立核验。两只缺失证券会引入样本偏差。得分中性不保证持仓中性。切回原包或关闭选项即可恢复原口径。原始数据和任务产物仅保留在本机。
