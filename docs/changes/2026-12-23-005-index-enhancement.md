# CHG-20261223-005 持仓风险约束与沪深300指数增强回测

基线 103b3a8，2026-12-23。仅更新工程与模块验收记录。

## 决策过程

BaoStock 本次连接中断，改用腾讯证券 sh000300 日线，截取历史序列，避免随行情变化的实时元数据改变版本。2024 年共 242 个成分日，首尾收盘为 3386.35 与 3934.91。价格指数用于实际对比。没有取得官方逐日权重，[中证指数编制方案](https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/000300_Index_Methodology_cn.pdf)采用调整股本，因此行业配置单独标示为可用历史成分总市值代理。每天缺失的两只证券不进入代理分母。也可导入完整逐日权重，未能匹配行业的权重单列为未分类。

默认不开启。增强模式先满足各行业最低持仓名额，再按信号排名填充并在各行业区间内分配。个股上限及行业上限造成的余款留在现金，下限不可行时报错。开盘买入时计入卖出受阻持仓与费用。逐日按收盘权益复核，调出持仓沿用最近可见行业。首轮 124 个收益日行业越界 99 日，多数因紧贴下限后整手取整。对有下限的行业尽量预留一半下行空间，资金可充分配置时将个股与行业上行额度分别收紧至 95% 和 90%。复测越界 15 日。属于同样本调整，不能视为新独立验证。

同信号、同交易模型另跑无持仓约束账户。超额等于账户与价格指数累计收益之差。跟踪误差为每日收益差的样本标准差乘根号 252，信息比率为日差均值除以日差样本标准差再乘根号 252。数据不足或零方差时信息比率为空。

## 修改内容与对应位置

- `tools/build_hs300_benchmark.py` 的 build 创建独立快照。以 hs300_2024_fda6add82f2a06b7 目录为输入，--source 可指定缓存 JSON，--weights 可指定 date,code,weight 三列的逐日小数权重文件。`backend/app/services/benchmark.py` 的 load_benchmark、`backend/app/services/datasets.py` 与 `backend/app/services/historical_exposures.py` 验证、注册及传递行业名称。
- `backend/app/domain/enhancement.py` 的 allocate、Enhancement 和 `backend/app/domain/execution.py` 的 simulate 处理目标、开盘额度和收盘对照。`backend/app/schemas.py`、`backend/app/services/runs.py`、`backend/app/services/reports.py` 处理配置、调度、复验和 HTML。
- `frontend/src/main.tsx`、`frontend/src/research-config.ts` 和 `frontend/src/ExecutionPanel.tsx` 增加开关、三曲线、行业偏离及目标 CSV。`tools/verify_historical_recomputation.py` 和 `tools/verify_research_result_consistency.py` 重放并复核账户。`backend/tests/test_enhancement.py` 与 `frontend/tests/research-config.test.ts` 验证边界和参数隔离。

## 验证与结果

本机发布 hs300_2024_0a787133fb32340b，905 个文件。原有两个历史版本、27 个成功任务和 27 份报告保留。初始 100 万，目标 20 只，每 5 日调仓，个股上限 8%，行业偏离 ±5 个百分点。手续费、税和滑点同上一版。

| 区间和模型 | 约束收益 | 无约束收益 | 指数收益 | 超额百分点 | 年化跟踪误差 | 信息比率 | 行业越界 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 全年等权 | 9.75% | -1.62% | 16.20% | -6.45 | 12.47% | -0.355 | 24 / 241 |
| 7 月起优化联合中性化 | 18.45% | 19.33% | 13.13% | +5.31 | 8.40% | 1.172 | 15 / 124 |

原始名单和估值独立核对 49 + 25 个调仓日，最大目标行业偏离分别为 4.9931、4.7192 个百分点。两组实际个股越界均为零。逐日账本、成分收益、审计 CSV、HTML 摘要、V2 复算和旧版回放通过。浏览器四份下载与隔离任务逐字段对照，目标按日期与证券匹配。后端 388 项、前端 102 项、生产构建、黄金样例通过。

## 风险、回退与未决事项

账户含红利再投资近似，价格指数不含同口径红利。行业历史可见性未独立核验。实际收盘偏离可能由停牌、整手、价格变化与调仓间隔造成。关闭增强保留原交易模拟。行情和回测明细仅留本机，不推送。
