# CHG-20261223-010 滚动动态因子筛选

2026-12-23，基线 18ed72b。

## 决策过程

固定候选对训练区间敏感。新增独立组合权重模式，保留固定候选作对照。历史自选至少两项、跨年验证、训练 60 至 240 日，每 1 至 60 日重选。每段隔离前一市场日，按单项日 Rank IC 均值的绝对值排序，沿用已有强度、冗余和覆盖规则。只缓存逐日统计量，逐窗重算决策。已实现的早期验证收益可进入后续训练。

入选项按当段训练符号定向等权，未入选权重为零，无入选项则用输入方向全量等权并标注回退。维持全因子共同截面，消除样本变化影响。权重作用于已按用户方向处理的信号，另列相对因子定义的方向。原回测及边际分析实际使用逐段权重。

## 修改内容与对应位置

- `backend/app/domain/screening.py` 的 rank_history、dynamic_fit 和 analyze 处理训练、进出名单与归因。`backend/app/domain/walk_forward.py` 的 walk_forward 生成权重、日相关与段内信号。
- `backend/app/schemas.py`、`backend/app/domain/weight_optimizer.py`、`backend/app/services/catalog.py` 和 `backend/app/services/runs.py` 注册滚动筛选及约束。`backend/app/services/reports.py` 和 `backend/app/services/conclusions.py` 展示决策与回退。
- `frontend/src/main.tsx`、`frontend/src/research-config.ts` 控制参数联动。`frontend/src/rolling-panel.tsx` 和 `frontend/src/ScreeningPanel.tsx` 展示逐段明细、CSV 与固定候选口径。
- `tools/verify_research_result_consistency.py` 的 _verify_dynamic 独立检查逐段决策、权重与调整率。`tools/verify_historical_recomputation.py` 核验原始包。测试位于 `backend/tests/test_screening.py`、`backend/tests/test_mixed_historical.py`、`frontend/tests/research-config.test.ts`。

## 验证与结果

后端 410 项、前端 107 项、生产构建与手算基准通过。覆盖时间隔离、空集回退、篡改和重试。浏览器核验 59 日不能运行，120 日自动关联筛选与 2025 年验证。主站五个服务健康，27 个成功任务和报告保留。

真实沪深 300 财报包 2020—2025，八项、行业市值中性化、指数增强账户、120 日训练、20 日重选。2025 年 243 日 68,203 条观测，13 段各 4 至 8 项，无回退。日均 Rank IC 0.03347，原方向全量等权 0.00808。模拟账户 1,280 笔成交，收益 8.19%，同期指数 21.19%。逐日审计、历史成分、独立分段校验与原始包复算均通过。四份模块验收记录同步。

## 风险、回退与未决事项

反复使用 2025 年验证存在选择偏差。筛选不能保证超额收益。无入选时仍承担基线风险。切回其他组合方式可关闭动态筛选，旧任务无需迁移。真实数据与派生报告仅保存在本机。
