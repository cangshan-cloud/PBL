import assert from "node:assert/strict";
import test from "node:test";
import { buildResearchConfiguration, longShortGroupLabel, resultForConfiguration, validateResearchConfiguration } from "../src/research-config.ts";
import type { ResearchConfigurationInput } from "../src/research-config.ts";

const base: ResearchConfigurationInput = {
  mode: "single",
  datasetId: "data-1",
  factorId: "momentum_20d",
  factorDefaultLookback: 20,
  compositeFactors: ["momentum_20d", "reversal_5d"],
  lookback: 20,
  groups: 5,
  winsorize: true,
  standardize: true,
  transactionCostBps: 10,
  priceBasis: "source_close",
  sampleStart: "2025-01-01",
  sampleEnd: "2025-06-30",
  validationStart: "",
  sampleSymbols: "000001.SZ, 600000.SH",
};

test("single-factor key is built from the exact submitted parameters", () => {
  const { parameters, key } = buildResearchConfiguration(base);
  assert.deepEqual(parameters, {
    factor: "momentum_20d",
    dataset_version_id: "data-1",
    groups: 5,
    winsorize: true,
    standardize: true,
    mad_scale: 3,
    transaction_cost_bps: 10,
    price_basis: "source_close",
    start_date: "2025-01-01",
    end_date: "2025-06-30",
    symbols: ["000001.SZ", "600000.SH"],
    lookback: 20,
  });
  assert.deepEqual(JSON.parse(key), { mode: "single", parameters });
});

test("result is hidden when factor, dataset, sample, groups, price basis, or preprocessing changes", () => {
  const original = buildResearchConfiguration(base);
  const task = { id: "run-1" };
  assert.equal(resultForConfiguration(task, original.key, original.key), task);
  const changed: Partial<ResearchConfigurationInput>[] = [
    { factorId: "reversal_5d" },
    { datasetId: "data-2" },
    { sampleStart: "2025-02-01" },
    { sampleEnd: "2025-05-31" },
    { validationStart: "2025-04-01" },
    { sampleSymbols: "000001.SZ" },
    { groups: 3 },
    { lookback: 25 },
    { priceBasis: "factor_adjusted" },
    { winsorize: false },
    { standardize: false },
    { transactionCostBps: 15 },
  ];
  for (const change of changed) {
    const current = buildResearchConfiguration({ ...base, ...change });
    assert.notEqual(current.key, original.key);
    assert.equal(resultForConfiguration(task, original.key, current.key), null);
  }
});

test("ordinary symbol separator differences normalize to the same submitted payload", () => {
  const comma = buildResearchConfiguration(base);
  const whitespace = buildResearchConfiguration({ ...base, sampleSymbols: "000001.SZ;600000.SH" });
  assert.equal(comma.key, whitespace.key);
});

test("historical mode uses only its actual API parameters", () => {
  const original = buildResearchConfiguration({ ...base, mode: "historical", factorId: null });
  const hiddenOrdinaryChange = buildResearchConfiguration({ ...base, mode: "historical", factorId: "other", priceBasis: "factor_adjusted" });
  assert.deepEqual(original.parameters, { dataset_version_id: "data-1", groups: 5 });
  assert.equal(original.key, hiddenOrdinaryChange.key);
  const split = buildResearchConfiguration({ ...base, mode: "historical", historicalSplitEnabled: true });
  assert.deepEqual(split.parameters, { dataset_version_id: "data-1", groups: 5, validation_start_date: "2024-07-01" });
  assert.notEqual(split.key, original.key);
  assert.equal(validateResearchConfiguration({ ...base, mode: "historical", historicalSplitEnabled: true }), null);
});

test("mode and composite component changes produce distinct result keys", () => {
  const single = buildResearchConfiguration(base);
  const composite = buildResearchConfiguration({ ...base, mode: "composite" });
  const changedComponents = buildResearchConfiguration({ ...base, mode: "composite", compositeFactors: ["momentum_20d", "volatility_20d"] });
  assert.notEqual(single.key, composite.key);
  assert.notEqual(composite.key, changedComponents.key);
  assert.deepEqual(composite.parameters?.factors, ["momentum_20d", "reversal_5d"]);
});

test("single-factor without a lookback and missing prerequisites", () => {
  const noWindow = buildResearchConfiguration({ ...base, factorDefaultLookback: null });
  assert.equal("lookback" in noWindow.parameters!, false);
  assert.equal(buildResearchConfiguration({ ...base, datasetId: null }).parameters, null);
  assert.equal(buildResearchConfiguration({ ...base, factorId: null }).parameters, null);
});

test("group label follows the selected group count", () => {
  assert.equal(longShortGroupLabel(3), "Q3 − Q1");
  assert.equal(longShortGroupLabel(5), "Q5 − Q1");
  assert.equal(longShortGroupLabel(0), "—");
  assert.equal(longShortGroupLabel(NaN), "—");
});

test("invalid numeric research inputs are rejected before submission", () => {
  for (const groups of [NaN, 1, 11, 2.5]) assert.match(validateResearchConfiguration({ ...base, groups })!, /分组数量/);
  for (const lookback of [NaN, 1, 121, 2.5]) assert.match(validateResearchConfiguration({ ...base, lookback })!, /回看窗口/);
  for (const transactionCostBps of [NaN, Infinity, -1, 101]) assert.match(validateResearchConfiguration({ ...base, transactionCostBps })!, /单边成本/);
  assert.equal(validateResearchConfiguration({ ...base, factorDefaultLookback: null, lookback: NaN }), null);
  assert.equal(validateResearchConfiguration({ ...base, mode: "historical", lookback: NaN, transactionCostBps: NaN }), null);
});

test("adjusted adapter prices cannot be adjusted again before submission", () => {
  for (const mode of ["single", "composite"] as const) {
    for (const flag of ["1", "2"]) {
      assert.match(validateResearchConfiguration({ ...base, mode, priceBasis: "factor_adjusted", sourceAdjustmentFlags: [flag] })!, /不能再次选择/);
    }
    assert.equal(validateResearchConfiguration({ ...base, mode, priceBasis: "source_close", sourceAdjustmentFlags: ["2"] }), null);
    assert.equal(validateResearchConfiguration({ ...base, mode, priceBasis: "factor_adjusted", sourceAdjustmentFlags: ["3"] }), null);
    assert.match(validateResearchConfiguration({ ...base, mode, priceBasis: "factor_adjusted", sourceAdjustmentFlags: "3" })!, /状态不明确/);
  }
  assert.equal(validateResearchConfiguration({ ...base, mode: "historical", priceBasis: "factor_adjusted", sourceAdjustmentFlags: ["2"] }), null);
});

test("factor-adjusted basis requires the multiplier column before submission", () => {
  for (const mode of ["single", "composite"] as const) {
    assert.match(validateResearchConfiguration({ ...base, mode, priceBasis: "factor_adjusted", datasetColumns: ["trade_date", "symbol", "close"] })!, /缺少 adj_factor 列/);
    assert.match(validateResearchConfiguration({ ...base, mode, priceBasis: "factor_adjusted", datasetColumns: ["close"], sourceAdjustmentFlags: ["3"] })!, /缺少 adj_factor 列/);
    assert.equal(validateResearchConfiguration({ ...base, mode, priceBasis: "factor_adjusted", datasetColumns: ["close", "adj_factor"], sourceAdjustmentFlags: ["3"] }), null);
    assert.equal(validateResearchConfiguration({ ...base, mode, priceBasis: "source_close", datasetColumns: ["close"] }), null);
  }
});

test("missing multiplier values block only an unfiltered adjusted-price study", () => {
  for (const mode of ["single", "composite"] as const) {
    const input = { ...base, mode, priceBasis: "factor_adjusted" as const, datasetColumns: ["close", "adj_factor"], missingAdjustmentCount: 1, sampleSymbols: "" };
    assert.match(validateResearchConfiguration(input)!, /研究全部证券会失败/);
    assert.equal(validateResearchConfiguration({ ...input, sampleSymbols: "000001.SZ,000002.SZ" }), null);
    assert.equal(validateResearchConfiguration({ ...input, priceBasis: "source_close" }), null);
    assert.equal(validateResearchConfiguration({ ...input, missingAdjustmentCount: 0 }), null);
  }
});

test("new dataset symbol-level multiplier evidence rejects only affected selections", () => {
  const input = { ...base, priceBasis: "factor_adjusted" as const, datasetColumns: ["close", "adj_factor"],
    missingAdjustmentCount: 2, missingAdjustmentBySymbol: { "000002.SZ": 2 }, sampleSymbols: "000001.SZ;000002.SZ" };
  assert.match(validateResearchConfiguration(input)!, /所选证券存在缺失/);
  assert.equal(validateResearchConfiguration({ ...input, sampleSymbols: "000001.SZ,000003.SZ" }), null);
  assert.equal(validateResearchConfiguration({ ...input, missingAdjustmentBySymbol: undefined }), null);
  assert.equal(validateResearchConfiguration({ ...input, priceBasis: "source_close" }), null);
});

test("invalid samples and component counts are rejected before submission", () => {
  assert.match(validateResearchConfiguration({ ...base, sampleStart: "2025-07-01" })!, /起始日不能晚于结束日/);
  assert.match(validateResearchConfiguration({ ...base, sampleStart: "2024-12-31" }, "2025-01-01", "2025-06-30")!, /早于数据起点/);
  assert.match(validateResearchConfiguration({ ...base, sampleStart: "2025-07-01", sampleEnd: "" }, "2025-01-01", "2025-06-30")!, /起始日不能晚于数据终点/);
  assert.match(validateResearchConfiguration({ ...base, sampleStart: "", sampleEnd: "2024-12-31" }, "2025-01-01", "2025-06-30")!, /结束日不能早于数据起点/);
  assert.match(validateResearchConfiguration({ ...base, sampleEnd: "2025-07-01" }, "2025-01-01", "2025-06-30")!, /晚于数据终点/);
  assert.match(validateResearchConfiguration({ ...base, mode: "composite", compositeFactors: ["momentum_20d"] })!, /2～8 个因子/);
  assert.match(validateResearchConfiguration({ ...base, validationStart: "2025-01-01" })!, /验证起始日必须晚于/);
  assert.match(validateResearchConfiguration({ ...base, validationStart: "2025-07-01" })!, /验证起始日不能晚于/);
  assert.equal(buildResearchConfiguration({ ...base, validationStart: "2025-04-01" }).parameters?.validation_start_date, "2025-04-01");
  assert.equal(validateResearchConfiguration(base, "2025-01-01", "2025-06-30"), null);
});

test("neutralization binds results to the specific exposure controls and rejects missing columns", () => {
  const controlled = { ...base, neutralization: "industry_size" as const, datasetColumns: ["total_mv", "industry"] };
  assert.equal(validateResearchConfiguration(controlled), null);
  assert.match(validateResearchConfiguration({ ...controlled, datasetColumns: ["industry"] })!, /total_mv/);
  assert.match(validateResearchConfiguration({ ...controlled, datasetColumns: ["total_mv"] })!, /industry/);
  assert.notEqual(buildResearchConfiguration(controlled).key, buildResearchConfiguration(base).key);
  for (const mode of ["single", "composite"] as const) {
    assert.equal(buildResearchConfiguration({ ...controlled, mode }).parameters?.neutralization, "industry_size");
  }
  assert.equal(buildResearchConfiguration({ ...controlled, mode: "historical" }).parameters?.neutralization, undefined);
});

test("rolling composite fits and cutoff bind the result to its submitted configuration", () => {
  const input = {...base, mode: "composite" as const, weighting: "rolling_ic" as const, validationStart: "2025-05-02"};
  const built = buildResearchConfiguration(input);
  assert.equal(built.parameters?.weighting, "rolling_ic");
  assert.equal(built.parameters?.training_window, 60);
  assert.equal(built.parameters?.rebalance_interval, 20);
  assert.equal(built.parameters?.validation_start_date, "2025-05-02");
  for (const change of [{trainingWindow: 19}, {rebalanceInterval: 1.2}, {standardize: false}]) {
    assert.ok(validateResearchConfiguration({...input, ...change}));
  }
  for (const change of [{trainingWindow: 90}, {rebalanceInterval: 5}, {weighting: "equal" as const}]) {
    assert.notEqual(buildResearchConfiguration({...input, ...change}).key, built.key);
  }
  assert.equal(buildResearchConfiguration({...base, weighting: "rolling_ic" as const}).key, buildResearchConfiguration(base).key);
});

test("historical rolling uses only sealed components, windows and the optional July boundary", () => {
  const cfg = {...base, mode:"historical" as const, weighting: "rolling_ic" as const, historicalSplitEnabled:true,
    trainingWindow:116, rebalanceInterval:10, standardize:false, validationStart:"2030-01-01"};
  assert.equal(validateResearchConfiguration(cfg), null);
  assert.deepEqual(buildResearchConfiguration(cfg).parameters, {
    dataset_version_id:"data-1", groups:5, weighting:"rolling_ic", training_window:116,
    rebalance_interval:10, validation_start_date:"2024-07-01",
  });
  assert.ok(validateResearchConfiguration({...cfg, trainingWindow:117}));
  assert.equal(validateResearchConfiguration({...cfg, trainingWindow:240, historicalSplitEnabled:false}), null);
  assert.ok(validateResearchConfiguration({...cfg, rebalanceInterval:0}));
  assert.equal(buildResearchConfiguration({...cfg, weighting: "equal" as const}).parameters?.training_window, undefined);
});

test("optimization knobs bind only to optimized ordinary and historical submissions", () => {
  const cfg = {...base, mode:"composite" as const, weighting:"optimized" as const,
    maxWeight:.4, correlationPenalty:1.5, turnoverPenalty:0, holdingPenalty:1.2};
  assert.ok(validateResearchConfiguration(cfg));
  const valid = {...cfg, compositeFactors:[...cfg.compositeFactors, "market_cap"]};
  assert.equal(validateResearchConfiguration(valid), null);
  const built = buildResearchConfiguration(valid);
  assert.equal(built.parameters?.max_weight, .4);
  assert.equal(built.parameters?.turnover_penalty, 0);
  assert.equal(built.parameters?.holding_penalty, 1.2);
  assert.notEqual(built.key, buildResearchConfiguration({...valid, correlationPenalty:2}).key);
  const historical = {...cfg, mode:"historical" as const, standardize:false};
  assert.equal(validateResearchConfiguration(historical), null);
  assert.equal(buildResearchConfiguration(historical).parameters?.correlation_penalty, 1.5);
  for (const p of [{turnoverPenalty:11}, {maxWeight:.24}, {correlationPenalty:NaN}]) {
    assert.ok(validateResearchConfiguration({...historical, ...p}));
  }
  const plain = {...cfg, weighting:"rolling_icir" as const};
  assert.equal(validateResearchConfiguration(plain), null);
  assert.equal(buildResearchConfiguration(plain).parameters?.max_weight, undefined);
  assert.equal(buildResearchConfiguration(plain).key, buildResearchConfiguration({...plain, maxWeight:.8}).key);
});

test("historical controls require a verified pack and change the result key", () => {
  const input = { ...base, mode: "historical", historicalNeutralization: "industry_size" } as const;
  assert.match(validateResearchConfiguration(input) ?? "", /行业市值/);
  const active = { ...input, hasHistoricalExposures: true };
  assert.equal(validateResearchConfiguration(active), null);
  const result = buildResearchConfiguration(active);
  assert.equal(result.parameters?.neutralization, "industry_size");
  assert.notEqual(result.key, buildResearchConfiguration(input).key);
});

test("trade simulation is historical only and isolated in the result key", () => {
  const execution = { capital: 1000000, top_n: 20, interval: 5, commission_bps: 3, stamp_bps: 5, slippage_bps: 5 };
  const active = { ...base, mode: "historical", hasHistoricalExposures: true, execution } as const;
  assert.equal(validateResearchConfiguration(active), null);
  assert.deepEqual(buildResearchConfiguration(active).parameters?.execution, execution);
  assert.notEqual(buildResearchConfiguration(active).key, buildResearchConfiguration({...active, execution: undefined}).key);
  assert.equal(buildResearchConfiguration({...base, execution}).parameters?.execution, undefined);
  assert.match(validateResearchConfiguration({...active, hasHistoricalExposures:false}) ?? "", /增强包/);
  assert.match(validateResearchConfiguration({...active, execution:{...execution, top_n:0}}) ?? "", /持股数/);
});

test("index enhancement validates caps and requires a benchmark snapshot", () => {
  const execution = { capital: 1000000, top_n: 20, interval: 5, commission_bps: 3, stamp_bps: 5, slippage_bps: 5 };
  const enhancement = { stock_cap_pct: 8, industry_band_pct: 5 };
  const input = { ...base, mode:"historical", hasHistoricalExposures:true, hasBenchmark:true, execution:{...execution, enhancement} } as const;
  assert.equal(validateResearchConfiguration(input), null);
  assert.notEqual(buildResearchConfiguration(input).key, buildResearchConfiguration({...input, execution}).key);
  assert.match(validateResearchConfiguration({...input,hasBenchmark:false}) ?? "", /指数增强/);
  assert.match(validateResearchConfiguration({...input,execution:{...execution,enhancement:{...enhancement,stock_cap_pct:0}}}) ?? "", /个股/);
  assert.match(validateResearchConfiguration({...input,execution:{...execution,enhancement:{...enhancement,industry_band_pct:-1}}}) ?? "", /行业/);
});

test("multi-year research controls use January cutoffs and preserve legacy behavior", () => {
  const input = {...base, mode:"historical", weighting:"optimized", trainingWindow:240,
    historicalSplitEnabled:true, historicalYears:{start:2020, end:2025, validation:2023}} as const;
  assert.equal(validateResearchConfiguration(input), null);
  const params = buildResearchConfiguration(input).parameters!;
  assert.equal(params.start_year, 2020);
  assert.equal(params.end_year, 2025);
  assert.equal(params.validation_start_date, "2023-01-01");
  assert.ok(validateResearchConfiguration({...input, historicalYears:{start:2023,end:2025,validation:2023}}));
  assert.ok(validateResearchConfiguration({...input, historicalYears:{start:2024,end:2022,validation:2025}}));
  assert.equal(buildResearchConfiguration({...input,historicalYears:undefined}).parameters?.validation_start_date, "2024-07-01");
});

test("financial research preserves the selected direction and separates result keys", () => {
  const hist = {...base,mode:"historical",historicalYears:{start:2020,end:2025,validation:2025}} as const;
  const pe = {...hist,historicalFactorSet:"pe"};
  assert.equal(buildResearchConfiguration(pe).parameters?.factor_set, "pe");
  assert.notEqual(buildResearchConfiguration(pe).key, buildResearchConfiguration({...hist,historicalFactorSet:"fundamental"}).key);
  assert.ok(validateResearchConfiguration({...pe,weighting:"rolling_ic"}));
  assert.equal(validateResearchConfiguration({...hist,historicalFactorSet:"fundamental",weighting:"rolling_ic"}),null);
  assert.equal(buildResearchConfiguration({...hist,historicalFactorSet:"price"}).parameters?.factor_set, undefined);
  assert.match(validateResearchConfiguration({...base,factorId:"roe",datasetColumns:["close"]})!,/roe/);
});

test("custom history normalizes selection order, preserves signs and checks the real cap", () => {
  const custom = {...base, mode:"historical" as const,historicalFactorSet:"custom",
    historicalYears:{start:2020,end:2025,validation:2025}, historicalFactors:["roe","momentum_20d","pe"],
    historicalInverted:["pe"], weighting:"optimized" as const, maxWeight:.33};
  assert.ok(validateResearchConfiguration(custom));
  assert.equal(validateResearchConfiguration({...custom,maxWeight:.34}),null);
  const result = buildResearchConfiguration(custom);
  assert.deepEqual(result.parameters?.factors,["momentum_20d","pe","roe"]);
  assert.deepEqual(result.parameters?.inverted_factors,["pe"]);
  assert.equal(result.key,buildResearchConfiguration({...custom,historicalFactors:["pe","roe","momentum_20d"]}).key);
  assert.notEqual(result.key,buildResearchConfiguration({...custom,historicalInverted:[]}).key);
  for (const values of [[],["pe","pe"],["unknown","pe"],["roe","pb"]])
    assert.ok(validateResearchConfiguration({...custom,historicalFactors:values,weighting:"equal"}));
  const keys=["momentum_20d","reversal_5d","turnover_20d","volatility_20d","pe","pb","roe","netprofit_yoy"];
  assert.equal(validateResearchConfiguration({...custom,historicalFactors:keys,maxWeight:.125}),null);
  assert.equal(validateResearchConfiguration({...base,mode:"composite",compositeFactors:keys}),null);
  assert.ok(validateResearchConfiguration({...base,mode:"composite",compositeFactors:[...keys,"market_cap"]}));
});

test("screening requires multiple factors, a fixed split and valid thresholds", () => {
  const input = {...base,mode:"historical" as const,historicalFactorSet:"custom",historicalSplitEnabled:true,
    historicalYears:{start:2023,end:2025,validation:2025},historicalFactors:["pe","roe"],
    screening:{min_abs_rank_ic:.01,max_correlation:.8}};
  assert.equal(validateResearchConfiguration(input),null);
  assert.deepEqual(buildResearchConfiguration(input).parameters?.screening,input.screening);
  assert.notEqual(buildResearchConfiguration(input).key,buildResearchConfiguration({...input,screening:undefined}).key);
  for (const change of [{historicalFactors:["roe"]},{historicalSplitEnabled:false},{historicalYears:undefined},
    {screening:{min_abs_rank_ic:NaN,max_correlation:1}},{screening:{min_abs_rank_ic:0,max_correlation:0}}])
    assert.ok(validateResearchConfiguration({...input,...change}));
});

test("rolling screening requires a long enough window and a screening configuration", () => {
  const input = {...base,mode:"historical" as const,historicalFactorSet:"custom",historicalSplitEnabled:true,
    historicalYears:{start:2020,end:2025,validation:2025},historicalFactors:["pe","roe"],
    weighting:"rolling_screen" as const,trainingWindow:120,screening:{min_abs_rank_ic:.01,max_correlation:.8}};
  assert.equal(validateResearchConfiguration(input),null);
  assert.equal(buildResearchConfiguration(input).parameters?.weighting,"rolling_screen");
  for (const change of [{trainingWindow:59},{screening:undefined},{historicalSplitEnabled:false},{mode:"composite" as const}])
    assert.ok(validateResearchConfiguration({...input,...change}));
});
