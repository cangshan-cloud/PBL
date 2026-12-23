export const weightingNames = {equal:"等权", rolling_ic:"滚动 IC 加权", rolling_icir:"滚动 ICIR", optimized:"ICIR 约束优化", rolling_screen:"滚动动态筛选"} as const;
export type Weighting = keyof typeof weightingNames;
export type ResearchMode = "single" | "composite" | "historical";
export const controlNames = { none: "不做中性化", industry: "行业中性化", size: "市值中性化", industry_size: "行业与市值联合中性化" } as const;
export type Neutralization = keyof typeof controlNames;
export type PriceBasis = "source_close" | "factor_adjusted";

export const executionDefaults = { capital: 1000000, top_n: 20, interval: 5, commission_bps: 3, stamp_bps: 5, slippage_bps: 5 };
export type ExecutionConfig = typeof executionDefaults & {
  enhancement?: {stock_cap_pct: number; industry_band_pct: number};
};
export const executionFields: [keyof typeof executionDefaults, string, number, number][] = [
  ["capital", "初始资金（元）", 10000, 100000000], ["top_n", "目标持股数", 1, 100],
  ["interval", "调仓间隔（交易日）", 1, 60], ["commission_bps", "佣金（bps）", 0, 100],
  ["stamp_bps", "卖出印花税（bps）", 0, 100], ["slippage_bps", "单边滑点（bps）", 0, 100],
];

export const mixedNames: Record<string,string> = {
  momentum_20d:"20日动量", reversal_5d:"5日反转", volatility_20d:"20日波动率", turnover_20d:"20日平均换手率",
  pe:"静态 PE", pb:"市净率 PB", roe:"净资产收益率 ROE", netprofit_yoy:"归母净利润同比"
};
export const mixedKeys = Object.keys(mixedNames);
export type ResearchConfigurationInput = {
  execution?: ExecutionConfig;
  hasBenchmark?: boolean;
  mode: ResearchMode;
  datasetId: string | null;
  factorId: string | null;
  factorDefaultLookback: number | null;
  compositeFactors: string[];
  weighting?: Weighting;
  maxWeight?: number;
  correlationPenalty?: number;
  turnoverPenalty?: number;
  holdingPenalty?: number;
  trainingWindow?: number;
  rebalanceInterval?: number;
  lookback: number;
  groups: number;
  winsorize: boolean;
  standardize: boolean;
  transactionCostBps: number;
  priceBasis: PriceBasis;
  neutralization?: Neutralization;
  sourceAdjustmentFlags?: unknown;
  datasetColumns?: string[];
  missingAdjustmentCount?: number;
  missingAdjustmentBySymbol?: Record<string, number>;
  sampleStart: string;
  sampleEnd: string;
  validationStart: string;
  historicalFactorSet?: string;
  historicalFactors?: string[];
  historicalInverted?: string[];
  historicalYears?: { start: number; end: number; validation: number };
  historicalSplitEnabled?: boolean;
  screening?: {min_abs_rank_ic:number; max_correlation:number};
  historicalNeutralization?: Neutralization;
  hasHistoricalExposures?: boolean;
  sampleSymbols: string;
};

export function validateResearchConfiguration(
  input: ResearchConfigurationInput,
  datasetStart: string | null = null,
  datasetEnd: string | null = null,
): string | null {
  if (!Number.isInteger(input.groups) || input.groups < 2 || input.groups > 10) return "分组数量须为 2～10 的整数";
  const custom = input.mode === "historical" && input.historicalFactorSet === "custom";
  const chosen = input.historicalFactors ?? [];
  if (input.weighting === "rolling_screen" && (!input.screening || (input.trainingWindow ?? 60) < 60))
    return "滚动筛选需要启用跨年自选筛选，训练窗口至少 60 日";
  if (input.screening) {
    if (!custom || !input.historicalYears || !input.historicalSplitEnabled || chosen.length < 2)
      return "筛选需要跨年验证和至少两个自选因子";
    const {min_abs_rank_ic: min, max_correlation: max} = input.screening;
    if (!(min >= 0 && min <= 1 && max > 0 && max <= 1)) return "强度下限须在 0～1，相关上限须大于 0 且不超过 1";
  }
  if (custom) {
    if (!chosen.length || chosen.some(k => !mixedKeys.includes(k)) || new Set(chosen).size !== chosen.length)
      return "请至少选择一个因子，且不能重复";
    const reversed = input.historicalInverted ?? [];
    if (reversed.some(k => !chosen.includes(k)) || new Set(reversed).size !== reversed.length)
      return "反向因子应为已选因子的子集";
  }
  if (input.mode !== "single" && input.weighting && input.weighting !== "equal") {
    if (input.weighting === "optimized") {
      const count = input.mode === "historical" ? (custom ? chosen.length : 4) : input.compositeFactors.length;
      const cap = input.maxWeight ?? .5;
      if (!Number.isFinite(cap) || cap > 1 || cap * count < 1) return "单因子绝对权重上限不能超过 100%，上限乘以因子数须至少为 100%";
      if ([input.correlationPenalty ?? 1, input.turnoverPenalty ?? .5, input.holdingPenalty ?? 0].some(v => !Number.isFinite(v) || v < 0 || v > 10)) return "各惩罚系数须为 0～10";
    }
    const window = input.trainingWindow ?? 60, step = input.rebalanceInterval ?? 20;
    if (input.mode === "composite" && !input.standardize) return "滚动 IC 加权需要开启标准化";
    const limit = input.mode === "historical" ? (input.historicalSplitEnabled && !input.historicalYears ? 116 : 240) : 252;
    if (!Number.isInteger(window) || window < 20 || window > limit) return "训练窗口须为 20～" + limit + " 天的整数";
    if (!Number.isInteger(step) || step < 1 || step > 60) return "权重更新间隔须为 1～60 天的整数";
  }
  if (input.mode === "historical") {
    if (input.historicalFactorSet && input.historicalFactorSet !== "price") {
      if (!input.historicalYears) return "请选择含公告日财报的跨年数据包";
      if ((custom ? chosen.length === 1 : input.historicalFactorSet !== "fundamental") && input.weighting && input.weighting !== "equal")
        return "单因子不支持滚动组合权重";
    }
    const years = input.historicalYears;
    if (years) {
      const valid = (value: number) => Number.isInteger(value) && value >= 2020 && value <= 2025;
      if (!valid(years.start) || !valid(years.end) || years.start > years.end) return "请选择有序的研究年份";
      if (input.historicalSplitEnabled && (!valid(years.validation) || years.validation <= years.start || years.validation > years.end))
        return "验证年份须在研究首年之后且不超过结束年";
    }
    if (input.execution) {
      if (!input.hasHistoricalExposures) return "交易回测需要行业市值增强包";
      if (input.execution.enhancement) {
        if (!input.hasBenchmark) return "请选择指数增强数据包";
        const {stock_cap_pct: cap, industry_band_pct: band} = input.execution.enhancement;
        if (!(cap > 0 && cap <= 100)) return "个股上限须大于 0 且不超过 100%";
        if (!(band >= 0 && band <= 100)) return "行业偏离须在 0 到 100 个百分点之间";
      }
      for (const [key, label, min, max] of executionFields) {
        const value = input.execution[key];
        if (!Number.isInteger(value) || value < min || value > max) return label + "须为 " + min + "～" + max + " 的整数";
      }
      if (input.weighting && input.weighting !== "equal" && !input.historicalSplitEnabled && input.trainingWindow === 240
          && (!years || (years.start === years.end && [2022, 2023, 2024].includes(years.start))))
        return "请将训练窗口缩短至 239 日以内，为下一交易日留出成交时间";
    }
    return input.historicalNeutralization && input.historicalNeutralization !== "none" && !input.hasHistoricalExposures
      ? "请选择含行业市值的历史包" : null;
  }
  const fields = input.mode === "single" ? [input.factorId] : input.compositeFactors;
  const absent = fields.filter(k => k && ["pe", "pb", "roe", "netprofit_yoy"].includes(k) &&
    input.datasetColumns && !input.datasetColumns.includes(k));
  if (absent.length) return "数据缺少 " + absent.join("、") + "，请选择含公告日财报的历史包或导入相应字段";
  const control = input.neutralization ?? "none";
  if (input.datasetColumns && control !== "none") {
    const missing = [
      ...(control !== "size" && !input.datasetColumns.includes("industry") ? ["industry（行业）"] : []),
      ...(control !== "industry" && !input.datasetColumns.includes("total_mv") ? ["total_mv（总市值）"] : []),
    ];
    if (missing.length) return "中性化缺少 " + missing.join("、") + "，请更换数据版本或关闭中性化";
  }
  if (input.priceBasis === "factor_adjusted" && input.sourceAdjustmentFlags &&
      (!Array.isArray(input.sourceAdjustmentFlags) ||
       (input.sourceAdjustmentFlags.length > 0 &&
        (input.sourceAdjustmentFlags.length !== 1 || input.sourceAdjustmentFlags[0] !== "3")))) {
    return "当前数据版本的来源价格已复权或复权状态不明确，不能再次选择 close × adj_factor；请使用导入的 close";
  }
  if (input.priceBasis === "factor_adjusted" && input.datasetColumns && !input.datasetColumns.includes("adj_factor")) {
    return "当前数据版本缺少 adj_factor 列，不能选择 close × adj_factor；请使用导入的 close";
  }
  if (input.priceBasis === "factor_adjusted" && !input.sampleSymbols.trim() &&
      typeof input.missingAdjustmentCount === "number" && input.missingAdjustmentCount > 0) {
    return "当前数据版本有缺失的 adj_factor；研究全部证券会失败。请选择乘数完整的证券样本，或使用导入的 close";
  }
  if (input.priceBasis === "factor_adjusted" && input.sampleSymbols.trim() && input.missingAdjustmentBySymbol &&
      input.sampleSymbols.split(/[\s,;]+/).some(symbol => (input.missingAdjustmentBySymbol?.[symbol.trim()] ?? 0) > 0)) {
    return "所选证券存在缺失的 adj_factor；请选择乘数完整的证券，或使用导入的 close";
  }
  if (input.mode === "single" && input.factorDefaultLookback !== null &&
      (!Number.isInteger(input.lookback) || input.lookback < 2 || input.lookback > 120)) return "回看窗口须为 2～120 的整数";
  if (input.mode === "composite" && (input.compositeFactors.length < 2 || input.compositeFactors.length > 8)) return "多因子组合须选择 2～8 个因子";
  if (!Number.isFinite(input.transactionCostBps) || input.transactionCostBps < 0 || input.transactionCostBps > 100) return "单边成本须在 0～100 bps 之间";
  if (input.sampleStart && input.sampleEnd && input.sampleStart > input.sampleEnd) return "因子起始日不能晚于结束日";
  if (input.validationStart && input.sampleStart && input.validationStart <= input.sampleStart) return "验证起始日必须晚于因子起始日";
  if (input.validationStart && input.sampleEnd && input.validationStart > input.sampleEnd) return "验证起始日不能晚于因子结束日";
  if (datasetStart && input.validationStart && input.validationStart <= datasetStart) return `验证起始日必须晚于数据起点 ${datasetStart}`;
  if (datasetEnd && input.validationStart && input.validationStart > datasetEnd) return `验证起始日不能晚于数据终点 ${datasetEnd}`;
  if (datasetStart && input.sampleStart && input.sampleStart < datasetStart) return `因子起始日不能早于数据起点 ${datasetStart}`;
  if (datasetEnd && input.sampleStart && input.sampleStart > datasetEnd) return `因子起始日不能晚于数据终点 ${datasetEnd}`;
  if (datasetStart && input.sampleEnd && input.sampleEnd < datasetStart) return `因子结束日不能早于数据起点 ${datasetStart}`;
  if (datasetEnd && input.sampleEnd && input.sampleEnd > datasetEnd) return `因子结束日不能晚于数据终点 ${datasetEnd}`;
  return null;
}

export function buildResearchConfiguration(input: ResearchConfigurationInput): {
  parameters: Record<string, unknown> | null;
  key: string;
} {
  const { mode, datasetId, groups } = input;
  const symbols = input.sampleSymbols.split(/[\s,;]+/).map(value => value.trim()).filter(Boolean);
  const sample = {
    start_date: input.sampleStart || null,
    end_date: input.sampleEnd || null,
    ...(input.validationStart ? { validation_start_date: input.validationStart } : {}),
    symbols: symbols.length ? symbols : null,
  };
  const ordinary = {
    dataset_version_id: datasetId,
    groups,
    winsorize: input.winsorize,
    standardize: input.standardize,
    mad_scale: 3,
    transaction_cost_bps: input.transactionCostBps,
    price_basis: input.priceBasis,
    ...(input.neutralization && input.neutralization !== "none" ? { neutralization: input.neutralization } : {}),
    ...sample,
  };
  const weighting = input.weighting && input.weighting !== "equal" ? {
    ...(input.weighting === "optimized" ? {max_weight: input.maxWeight ?? .5,
      correlation_penalty: input.correlationPenalty ?? 1, turnover_penalty: input.turnoverPenalty ?? .5, holding_penalty: input.holdingPenalty ?? 0} : {}),
    weighting: input.weighting, training_window: input.trainingWindow ?? 60,
    rebalance_interval: input.rebalanceInterval ?? 20,
  } : {};
  const parameters: Record<string, unknown> | null = !datasetId ? null : mode === "historical"
    ? { dataset_version_id: datasetId, groups, ...weighting,
        ...(input.execution && input.hasHistoricalExposures ? { execution: input.execution } : {}),
        ...(input.hasHistoricalExposures && input.historicalNeutralization && input.historicalNeutralization !== "none"
          ? { neutralization: input.historicalNeutralization } : {}),
        ...(input.historicalFactorSet && input.historicalFactorSet !== "price" ? {factor_set: input.historicalFactorSet} : {}),
        ...(input.historicalFactorSet === "custom" ? {
          ...(input.screening ? {screening:input.screening} : {}),
          factors: mixedKeys.filter(k => input.historicalFactors?.includes(k)),
          ...(input.historicalInverted ? {inverted_factors: mixedKeys.filter(k => input.historicalInverted?.includes(k))} : {})
        } : {}),
        ...(input.historicalYears ? {start_year: input.historicalYears.start, end_year: input.historicalYears.end} : {}),
        ...(input.historicalSplitEnabled ? { validation_start_date: input.historicalYears ? input.historicalYears.validation + "-01-01" : "2024-07-01" } : {}) }
    : mode === "composite"
    ? { factors: [...input.compositeFactors], ...ordinary, ...weighting }
    : !input.factorId ? null
    : { factor: input.factorId, ...ordinary, ...(input.factorDefaultLookback !== null ? { lookback: input.lookback } : {}) };
  return { parameters, key: JSON.stringify({ mode, parameters }) };
}

export function resultForConfiguration<T>(task: T | null, submittedKey: string, currentKey: string): T | null {
  return submittedKey === currentKey ? task : null;
}

export function longShortGroupLabel(groups: number): string {
  return Number.isInteger(groups) && groups >= 2 && groups <= 10 ? `Q${groups} − Q1` : "—";
}
