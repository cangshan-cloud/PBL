# CHG-20261223-004 沪深300次日开盘交易回测

基线 2a7d842，2026-12-23。只更新工程记录。

## 决策过程

研究多空序列按信号日收盘和次日收益检验，无法反映延迟、现金和受限持仓。保留该口径，另建默认关闭的仅做多账户。限定 2024 沪深300行业市值增强包，从合成后、剔除次日无标签记录前取得信号。固定等权覆盖全年，滚动组合只用样本外，调仓频率独立于权重训练间隔。按当日成分得分降序选股，同分按代码。股价缺失的 sh.600837、sh.601989 不入交易账户。

初始 100 万元，目标前 20 只，每 5 个交易日调仓。按前收权益等额定目标，次日开盘先卖后买。以分记账，默认双边佣金 3 bps，非零时每笔最低 5 元，卖出税 5 bps，双边各计 5 bps 滑点，均为可调模拟假设。主板及创业板买入按 100 股，科创板至少 200 股。按最近有效日成交量的 1% 限制成交。主板、主板 ST、科创板及创业板分别模拟 10%、5%、20% 价格限制。未成交买单撤销，目标外持仓受阻后继续尝试卖出。停牌沿用上次收盘估值。最后一天不强平，不使用次年开盘。

## 修改内容与对应位置

- `backend/app/domain/execution.py` 的 simulate、_quote、_lot、_charges 管理匹配、持仓、复权和资金。`backend/app/domain/historical_research.py` 读取开盘，`backend/app/services/historical_exposures.py` 加载全年未复权收盘，`backend/app/domain/walk_forward.py` 保留无标签信号。
- `backend/app/schemas.py` 的 ExecutionConfig 与 `backend/app/services/runs.py` 处理开户参数、数据版本和结果。`backend/app/services/reports.py` 的 _execution_section 生成独立摘要。
- `frontend/src/research-config.ts`、`frontend/src/main.tsx`、`frontend/src/ExecutionPanel.tsx` 负责配置、净值、约束和三类 CSV。
- `tools/verify_historical_recomputation.py` 重放交易。`tools/verify_research_result_consistency.py` 的 verify_execution 独立复核现金与费用。`backend/tests/test_execution.py`、`backend/tests/test_api_journey.py`、`backend/tests/test_historical_research.py`、`frontend/tests/research-config.test.ts` 覆盖撮合、开盘解析和配置边界。

## 验证与结果

增强包 hs300_2024_fda6add82f2a06b7 的可交易行情 78,823 行，按当日后复权收盘与未复权收盘之比还原开盘，全部通过分位精度检查。开盘还原仅使用比例，未按当日收盘收益选股。日线收盘值只参与当日收盘估值和复权比例计算。

| 隔离 HTTP 实测 | 账户日 | 委托 | 有成交 | 期末权益（元） | 最大回撤 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 全年等权，无中性化 | 242 | 1,218 | 1,124 | 983,750.88 | -30.85% |
| 7 月起优化权重、联合中性化 | 125 | 626 | 577 | 1,193,287.24 | -15.35% |

两组区间及策略不同，不据此判断优劣。逐日对账、成分和收益核验、两份审计 CSV、HTML 与 V2 复算均通过。OrbStack 和浏览器再次运行第二组，下载文件对照原始 JSON 逐字段一致。对比此前同参数 Docker 结果只新增 execution。后端 384 项、前端 101 项、构建和黄金样例通过。

## 风险、回退与未决事项

未接券商或发送订单。日线无法还原集合竞价深度、排队顺序或临停。以复权系数变化模拟红利再投资，零碎不足 1 股部分折现，无法精确还原逐笔公司行动、税款和到账日。涨跌停参考价按复权系数推算，未逐证券接入交易所特殊规则。关闭交易模拟即沿用既有研究流程，原始数据及回测导出仅保留在本机。
