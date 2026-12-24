import React from "react";
import { csvQualityIssues, prepareAdapterImportBody } from "./adapter-upload";
import { type MarketExposures, adapterCalendarDetails, calendarDatasetAlerts, importedCsvProvenanceNotice, isKnownSyntheticDemo, reportCalendarRiskNotice, reportDatasetByIdentity, selectedWeekendDatasetAlert, weekendDatasetAlerts } from "./dataset-alerts";
import { downloadDisclosedReport } from "./report-download";
import { createRoot } from "react-dom/client";
import { ScreeningPanel, type Screening } from "./ScreeningPanel";
import { mixedNames, mixedKeys, weightingNames, type Weighting, controlNames, type Neutralization, buildResearchConfiguration, longShortGroupLabel, resultForConfiguration, validateResearchConfiguration } from "./research-config";
import { latestResearchTask, pollResearchTask } from "./research-task";
import { resolveCurrentComparison } from "./comparison-request";
import { loadForCurrentSession, loadForLatestRequest } from "./auth-resource";
import { comparisonDatasetLabel, comparisonDelta, comparisonSourceLabel } from "./comparison-format";
import { comparisonDownloadFilename, comparisonJsonContent } from "./comparison-download";
import { comparisonCandidateHint } from "./comparison-candidates";
import { bindReportNavigation, filterReports, reportListHint, selectVisibleReport } from "./report-list";
import { saveBlobAsFile } from "./blob-download";
import { icSeriesCsv, icSeriesFilename } from "./ic-series-export";
import { componentIcCsv, componentIcDailyCsv, componentIcDailyFilename, componentIcFilename } from "./component-ic-export";
import { longShortCsv, longShortFilename } from "./long-short-export";
import { groupNavCsv, groupNavFilename } from "./group-nav-export";
import { alignNavLines, icChartLines, icInspectionRows, interiorAllMissingDates, navInspectionRows, splitDateStage, type ChartInspectionRow, type NavLine } from "./chart-series";
import { DailyCoverageTable } from "./DailyCoverageTable";
import { ComponentIcTable, type ComponentIcRow } from "./ComponentIcTable";
import { filterTasks, type TaskStatusFilter } from "./task-filter";
import { startReportPolling, startTaskPolling } from "./task-refresh";
import { forSelectedId, type SelectedResource } from "./selected-resource";
import { ExecutionPanel, type ExecutionResult } from "./ExecutionPanel";
import { executionDefaults, executionFields } from "./research-config";
import { RiskPanel } from "./RiskPanel";
import type { PortfolioRisk } from "./risk-export";
import { RollingPanel, type RollingPlan } from "./rolling-panel";
import "./styles.css";
import "./layout.css";

type CompositeResult = { screening?: Screening; method: string; weights: Record<string, number>; component_coverage: Record<string, number>; common_coverage: number; component_ic?: ComponentIcRow[]; correlation_matrix: { left: string; right: string; correlation: number | null }[] };
type HistoricalAudit = Record<string, { totals: Record<string, number>; daily: { date: string; [key: string]: string | number }[]; unlabeled_signals: { date: string; symbol: string; factor: number; next_market_date: string | null; reason: string }[] }>;
type ExposureSummary = {
  mode: Neutralization; paired_days: number;
  before: { ic: number | null; rank_ic: number | null };
  after: { ic: number | null; rank_ic: number | null };
  daily: { residual_df: number; zero_residual: boolean; singleton_count: number }[];
};
type HistoricalExposures = { schema?: string; matched_rows: number; member_rows: number; industry_count: number; excluded_by_symbol: Record<string, number>; notice: string };
type AnnualRow = { year: string; days: number; ic: number | null; rank_ic: number | null; account_return?: number; index_return?: number; excess?: number };
type Result = { selection_notice?:string; financial_notice?:string; annual_breakdown?: AnnualRow[]; historical_notice?: string; execution?: ExecutionResult; historical_exposures?: HistoricalExposures; portfolio_risk?: PortfolioRisk; walk_forward?: RollingPlan; neutralization?: ExposureSummary; coverage: number; candidate_coverage?: number; coverage_ratio?: number | null; zero_observation_days?: number; daily_coverage?: { date: string; candidate_symbols?: number; eligible_symbols: number; excluded_symbols?: number; coverage_ratio?: number | null; ic_status: string; group_status: string }[]; time_split?: { validation_start_date: string; embargo_signal_date: string; research: { start_date: string; end_date: string; observation_count: number; signal_date_count: number; valid_ic_dates: number; ic_mean: number | null; rank_ic_mean: number | null; icir: number | null; ic_positive_ratio: number | null }; validation: { start_date: string; end_date: string; observation_count: number; signal_date_count: number; valid_ic_dates: number; ic_mean: number | null; rank_ic_mean: number | null; icir: number | null; ic_positive_ratio: number | null } }; ic_mean: number | null; ic_std: number | null; rank_ic_mean: number | null; icir: number | null; ic_positive_ratio: number | null; long_short_mean: number | null; long_short_total_return: number | null; long_short_net_total_return: number | null; long_short_turnover: number | null; transaction_cost_bps: number; top_group_turnover: number | null; group_skipped_constant_factor_days?: number; group_skipped_insufficient_sample_days?: number; ic_series: { date: string; ic: number | null; rank_ic: number | null }[]; ic_histogram?: { lower: number; upper: number; count: number }[]; group_nav: { group: number; points: { date: string; nav: number }[] }[]; long_short_series: { date: string; return: number; nav: number; turnover: number; cost: number; net_return: number; net_nav: number }[]; group_returns: { group: number; mean_return: number }[]; composite?: CompositeResult; historical_audit?: HistoricalAudit };
type Task = { id: string; has_result?: boolean; observation_parquet?:ColumnarInfo|null; experiment_id?: string; experiment_name?: string; status: string; progress?: number; result?: Result; error_summary?: string; queued_at?: string; started_at?: string | null; finished_at?: string | null; cancellation_requested_at?: string | null; parameters?: Record<string, unknown>; dataset_version_id?: string; dataset_version?: string; factor_version_id?: string; factor_version?: string; code_version?: string };
type RunLog = { id: string; level: string; event: string; message: string; created_at: string };
type ColumnarInfo = {columns?:string[]; rows:number; bytes:number; sha256:string; engine_version:string; source_format?:"csv"|"parquet"};
type QualityReport = { columnar?:ColumnarInfo; financial?: {symbols:number;reports:number;notice:string}; benchmark?: {industry_basis: string}; historical_exposures?: HistoricalExposures; market_exposures?: MarketExposures; valid?: boolean; dataset_kind?: string; bundle_id?: string; verified_files?: number; member_trading_days?: number; columns?: string[]; missing_counts?: Record<string, number>; missing_adj_factor_by_symbol?: Record<string, number>; completeness?: Record<string, number>; numeric_summary?: Record<string, { count: number; min: number; max: number; mean: number }>; inferred_market_date_count?: number; weekend_date_count?: number; weekend_row_count?: number; announced_closure_calendar_version?: string; announced_weekday_closure_date_count?: number; announced_weekday_closure_row_count?: number; announced_weekday_closure_dates?: string[]; calendar_uncovered_years?: number[]; internal_calendar_gap_count?: number; symbols_with_internal_calendar_gaps?: number; adapter_report?: { source_adjustment_flags?: unknown; source_sha256?: string } };
type Dataset = { id: string; dataset_key: string; name: string; version: string; start_date: string | null; end_date: string | null; row_count: number; symbol_count: number; checksum: string; source_filename: string; status: string; created_at: string; published_at: string | null; created_by?: string | null; published_by?: string | null; quality_report: QualityReport };
type DatasetPreview = { dataset_id: string; columns: string[]; rows: Record<string, string>[]; preview_count: number; total_rows: number; truncated: boolean };
type AdapterPreview = { source_sha256: string; report: { source_encoding: string; column_mapping: Record<string, string>; dropped_columns: string[]; converted_rows: number; warnings: string[]; validation: { row_count: number; symbol_count: number; start_date: string; end_date: string; announced_closure_calendar_version?: string; announced_weekday_closure_dates?: string[]; calendar_uncovered_years?: number[] } }; preview: Record<string, string>[] };
type Report = { run_id: string; experiment_name: string; dataset_version: string; dataset_version_id: string; dataset_checksum_sha256: string; factor_version: string; created_at: string; checksum: string };
type User = { id: string; username: string; display_name: string; role: "admin" | "researcher" | "viewer"; is_active: boolean; created_at: string };
type Factor = { id: string; name: string; category: string; version: string; formula: string; description: string; required_columns: string[]; default_lookback: number | null; status: string };
type Dashboard = { scope: "personal" | "global"; datasets: { total: number; published: number; draft: number; latest_name: string | null }; factors: { builtin: number; composite_available: boolean }; tasks: { total: number; by_status: Record<string, number>; success_rate: number | null }; reports: { total: number }; recent_tasks: Task[]; recent_reports: Report[] };
type ComparisonItem = { run_id: string; experiment_name: string; factor: string; dataset_version_id: string; dataset_checksum_sha256: string; dataset_source_kind: "bundled_demo" | "historical_bundle" | "imported_csv"; dataset_version: string; price_basis: "source_close" | "factor_adjusted"; groups: number; metrics: Record<string, number | null>; common_date_ic: { ic_mean: number | null; rank_ic_mean: number | null; icir: number | null; ic_positive_ratio: number | null; rank_ic_valid_dates: number }; validation_start_date: string | null; validation_ic: { valid_ic_dates: number | null; ic_mean: number | null; rank_ic_mean: number | null; icir: number | null; ic_positive_ratio: number | null } | null; observation_artifact_count: number | null; validation_artifact_count: number | null; delta_from_baseline: Record<string, number | null>; ic_date_count: number; group_date_count: number; ic_start_date: string | null; ic_end_date: string | null; sample_symbols: string[]; preprocessing: { neutralization?: Neutralization; winsorize: boolean; standardize: boolean; mad_scale: number | null }; code_version: string };
type MatchedComparison = { available: boolean; reason?: string; validation_start_date?: string; observation_count?: number; date_count?: number; label_mismatch_count?: number; min_valid_ic_dates?: number; min_retention_ratio?: number | null; evidence?: { level: "insufficient" | "limited" | "descriptive"; note: string }; items?: { run_id: string; ic_mean: number | null; rank_ic_mean: number | null; icir: number | null; ic_positive_ratio: number | null; valid_ic_dates: number; source_observation_count: number | null; retention_ratio: number | null }[] };
type Comparison = { baseline_run_id: string; items: ComparisonItem[]; rankings: Record<string, string[]>; common_ic_date_count: number; common_group_date_count: number; common_validation_ic_date_count: number | null; matched_sample: MatchedComparison; matched_validation_sample: MatchedComparison; comparable: boolean; warnings: string[] };
type Conclusion = { run_id: string; grade: string; headline: string; evidence: string[]; limitations: string[]; next_steps: string[]; method: { type: string; version: string }; disclaimer: string };
const apiBase = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";
let currentToken = window.localStorage.getItem("factorlab_token") ?? "";

function apiFetch(path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  if (currentToken) headers.set("Authorization", `Bearer ${currentToken}`);
  return fetch(`${apiBase}${path}`, { ...init, headers });
}

function number(value: number | null | undefined, percent = false) {
  if (value == null) return "—";
  return percent ? `${(value * 100).toFixed(2)}%` : value.toFixed(4);
}

function errorMessage(payload: unknown, fallback: string) {
  if (typeof payload !== "object" || payload === null || !("detail" in payload)) return fallback;
  const detail = (payload as { detail: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (typeof detail === "object" && detail !== null && "message" in detail) return String(detail.message);
  return fallback;
}

function formatTime(value?: string | null) {
  if (!value) return "—";
  const instant = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? value : `${value}Z`;
  return new Intl.DateTimeFormat("zh-CN", { dateStyle: "short", timeStyle: "medium" }).format(new Date(instant));
}

function statusLabel(status: string) {
  return ({ pending: "等待执行", running: "运行中", success: "成功", failed: "失败", cancelled: "已取消" } as Record<string, string>)[status] ?? status;
}

const groupColors = ["#277a5b", "#65a563", "#a5a944", "#d5a04b", "#b86e52", "#6d8bc3", "#805ca8", "#bc73aa", "#4e9ca3", "#707b7b"];

function KnownGapNotice({ dates }: { dates: string[] }) {
  if (dates.length === 0) return null;
  return <details className="chart-gap-notice"><summary>{dates.length} 个已知日期在有效点之间无可绘制值</summary><p>{dates.join("、")}</p><small>仅按本 Run 保存的结果与逐日诊断识别，不推断缺值原因或未记录的市场日期。</small></details>;
}

function ChartDateInspector({ id, name, rows, missingRecordNote, periodNote }: { id: string; name: string; rows: ChartInspectionRow[]; missingRecordNote: string; periodNote?: (date: string) => string }) {
  const [selectedDate, setSelectedDate] = React.useState<string | null>(null);
  const foundIndex = rows.findIndex(item => item.date === selectedDate);
  const selectedIndex = foundIndex >= 0 ? foundIndex : rows.length - 1;
  const inspected = rows[selectedIndex];
  if (!inspected) return null;
  return <div className="chart-date-inspector">
    <div className="chart-date-picker">
      <label htmlFor={id}>核对日期</label>
      <button type="button" disabled={selectedIndex === 0} onClick={() => setSelectedDate(rows[selectedIndex - 1].date)} aria-label={`${name}查看前一个已知日期`}>前一日</button>
      <select id={id} aria-label={`${name}核对日期`} value={inspected.date} onChange={event => setSelectedDate(event.target.value)}>{rows.map(item => <option key={item.date} value={item.date}>{item.date}</option>)}</select>
      <button type="button" disabled={selectedIndex === rows.length - 1} onClick={() => setSelectedDate(rows[selectedIndex + 1].date)} aria-label={`${name}查看后一个已知日期`}>后一日</button>
    </div>
    <div className="chart-date-values">{inspected.values.map(item => <span key={item.label}>{item.label} <strong>{item.value != null && Number.isFinite(item.value) ? String(item.value) : "—"}</strong></span>)}</div>
    {periodNote && <small className="chart-period-note">{periodNote(inspected.date)}</small>}
    {!inspected.hasRecord && <small>{missingRecordNote}</small>}
    {inspected.hasRecord && inspected.values.every(item => item.value === null) && <small>该日期有原记录，但当前图各线均无可绘制值。</small>}
  </div>;
}

function NavChart({ eyebrow, title, lines, knownDates = [], note, action, wide = false, inspectorId, baseline = 1 }: { baseline?: number; eyebrow: string; title: string; lines: NavLine[]; knownDates?: string[]; note: string; action?: React.ReactNode; wide?: boolean; inspectorId: string }) {
  const aligned = alignNavLines(lines, knownDates);
  const gapDates = interiorAllMissingDates(aligned);
  const valid = aligned.lines.flatMap(line => line.segments.flatMap(segment => segment.map(point => point.value)));
  let low = Math.min(baseline, ...valid); let high = Math.max(baseline, ...valid);
  if (low === high) { low -= 0.05; high += 0.05; }
  const padding = (high - low) * 0.08;
  low -= padding; high += padding;
  const y = (value: number) => 180 - (value - low) * 180 / (high - low);
  const x = (index: number) => aligned.dates.length === 1 ? 300 : index * 600 / (aligned.dates.length - 1);
  return <article className={`card line-chart${wide ? " group-nav" : ""}`}><p className="eyebrow">{eyebrow}</p><div className="section-title"><h2>{title}</h2>{action}</div>
    {valid.length ? <svg viewBox="0 0 600 180" preserveAspectRatio="none" role="img" aria-label={`${title}，按结果日期等距排列`}>
      <line x1="0" y1={y(baseline)} x2="600" y2={y(baseline)} />
      {aligned.lines.flatMap(line => line.segments.map((segment, index) => segment.length > 1
        ? <polyline key={`${line.label}-${index}`} style={{ stroke: line.color }} points={segment.map(point => `${x(point.index)},${y(point.value)}`).join(" ")} />
        : <circle key={`${line.label}-${index}`} cx={x(segment[0].index)} cy={y(segment[0].value)} r="3" style={{ fill: line.color }} />))}
    </svg> : <div className="empty">暂无净值序列。</div>}
    {aligned.dates.length > 0 && <div className="chart-date-range"><span>{aligned.dates[0]}</span><span>{aligned.dates.at(-1)}</span></div>}
    <KnownGapNotice dates={gapDates} />
    <div className="chart-legend">{aligned.lines.map(line => <span key={line.label}><i style={{ background: line.color }} />{line.label} · {number(line.lastValue)}</span>)}</div>
    <ChartDateInspector id={inspectorId} name={title} rows={navInspectionRows(lines, knownDates)} missingRecordNote="该日期仅见于逐日诊断，没有保存的净值记录。" />
    <small>{note}；横向按已知结果/诊断日期等距，非自然日间隔；已知缺日断线。图例为末次可绘制值，日期核对区保留保存数值。</small>
  </article>;
}

function icHistogram(values: (number | null)[]) {
  const counts = Array(10).fill(0) as number[];
  values.forEach(value => {
    if (value != null && Number.isFinite(value)) counts[Math.min(9, Math.max(0, Math.floor((value + 1) * 5 + 1e-12)))] += 1;
  });
  return counts.map((count, index) => ({ lower: Number((-1 + index * 0.2).toFixed(1)), upper: Number((-0.8 + index * 0.2).toFixed(1)), count }));
}

function IcSeriesChart({ runId, series, knownDates = [], showDownload = true, timeSplit, title = "每日 IC 与 Rank IC", eyebrow = "IC SERIES" }: { runId: string; series: (Result["ic_series"][number] & { observations?: number })[]; knownDates?: string[]; showDownload?: boolean; timeSplit?: Result["time_split"]; title?: string; eyebrow?: string }) {
  const icCount = series.filter(item => item.ic != null && Number.isFinite(item.ic)).length;
  const rankIcCount = series.filter(item => item.rank_ic != null && Number.isFinite(item.rank_ic)).length;
  const aligned = alignNavLines(icChartLines(series), [...knownDates, ...series.map(item => item.date)]);
  const inspectionRows = icInspectionRows(series, knownDates).map(item => ({
    date: item.date,
    values: [{ label: "IC", value: item.ic }, { label: "Rank IC", value: item.rank_ic }],
    hasRecord: item.hasRecord,
  }));
  const valid = aligned.lines.flatMap(line => line.segments.flatMap(segment => segment.map(point => point.value)));
  const low = Math.min(0, ...valid); const high = Math.max(0, ...valid);
  const span = high - low || 1; const padding = span * 0.08;
  const y = (value: number) => 180 - (value - (low - padding)) * 180 / (span + padding * 2);
  const gapDates = interiorAllMissingDates(aligned);
  const x = (index: number) => aligned.dates.length === 1 ? 300 : index * 600 / (aligned.dates.length - 1);
  const periodNote = timeSplit ? (date: string) => ({
    research: "研究期日期范围：是否有有效 IC 仍以读数与分段摘要为准。",
    embargo: "边界隔离信号日：可出现在全区间曲线，但不参与研究期或验证期摘要。",
    validation: "验证期日期范围：这仍是回溯分段，不是前瞻证明。",
    outside: "不在两段已保存观测范围内；不能据此推断缺值原因。",
  })[splitDateStage(date, timeSplit)] : undefined;
  const observationsByDate = new Map(series.filter(item => item.observations !== undefined).map(item => [item.date, item.observations!]));
  const dateNote = timeSplit || observationsByDate.size ? (date: string) => [periodNote?.(date), observationsByDate.has(date) ? `当日共同样本 ${observationsByDate.get(date)} 条证券×日期观测。` : null].filter(Boolean).join(" ") : undefined;
  return <article className="card line-chart">
    <p className="eyebrow">{eyebrow}</p>
    <div className="section-title"><h2>{title}</h2>{showDownload && <button className="secondary" onClick={() => saveBlobAsFile(new Blob([icSeriesCsv(runId, series)], { type: "text/csv;charset=utf-8" }), icSeriesFilename(runId))}>下载每日 IC CSV</button>}</div>
    {valid.length ? <svg viewBox="0 0 600 180" preserveAspectRatio="none" role="img" aria-label={`${title}，已知缺日处断开`}>
      <line x1="0" y1={y(0)} x2="600" y2={y(0)} />
      {aligned.lines.flatMap(line => line.segments.map((segment, index) => segment.length > 1
        ? <polyline key={`${line.label}-${index}`} style={{ stroke: line.color }} points={segment.map(point => `${x(point.index)},${y(point.value)}`).join(" ")} />
        : <circle key={`${line.label}-${index}`} cx={x(segment[0].index)} cy={y(segment[0].value)} r="3" style={{ fill: line.color }} />))}
    </svg> : <div className="empty">没有可计算的 IC 或 Rank IC。</div>}
    {aligned.dates.length > 0 && <div className="chart-date-range"><span>{aligned.dates[0]}</span><span>{aligned.dates.at(-1)}</span></div>}
    <KnownGapNotice dates={gapDates} />
    <div className="chart-legend">{aligned.lines.map(line => <span key={line.label}><i style={{ background: line.color }} />{line.label} · {number(line.lastValue)}</span>)}</div>
    {timeSplit && <p className="chart-split-note">时间切分：研究期 {timeSplit.research.start_date} 至 {timeSplit.research.end_date}；隔离信号日 {timeSplit.embargo_signal_date}；验证期 {timeSplit.validation.start_date} 至 {timeSplit.validation.end_date}（预设切分日 {timeSplit.validation_start_date}）。本图仍为全区间原序列，隔离日点不进入任一分段摘要。</p>}
    <ChartDateInspector id={`ic-date-${runId}`} name={title} rows={inspectionRows} missingRecordNote="该日期仅见于逐日诊断，没有保存的相关性记录。" periodNote={dateNote} />
    <small>{icCount} 个有效 IC 截面、{rankIcCount} 个有效 Rank IC 截面；{aligned.dates.length - new Set(series.map(item => item.date)).size} 个已知日期无原记录，原记录中 IC 有 {series.length - icCount} 个、Rank IC 有 {series.length - rankIcCount} 个不可绘制值，均不填零。横向按已知结果/诊断日期等距，非自然日间隔；图例为末次可绘制值，日期核对区和 CSV 保留原数值。</small>
  </article>;
}

function ComponentDailyIcPanel({ runId, rows, factorName }: { runId: string; rows: ComponentIcRow[]; factorName: (factor: string) => string }) {
  const available = rows.filter(row => row.daily?.length);
  const [factor, setFactor] = React.useState(available[0]?.factor ?? "");
  const selected = available.find(row => row.factor === factor) ?? available[0];
  if (!selected?.daily) return null;
  return <details className="component-daily-panel">
    <summary>查看成分逐日 IC 曲线</summary>
    <p>按本 Run 已保存的共同证券×日期样本绘制；空值处断线，曲线为全区间回溯诊断，不代表独立贡献或未来收益。</p>
    <label htmlFor={`component-ic-factor-${runId}`}>选择成分因子</label>
    <select id={`component-ic-factor-${runId}`} value={selected.factor} onChange={event => setFactor(event.target.value)}>{available.map(row => <option key={row.factor} value={row.factor}>{factorName(row.factor)}</option>)}</select>
    <IcSeriesChart key={`${runId}-${selected.factor}`} runId={`${runId}-${selected.factor}`} series={selected.daily} showDownload={false} title={`${factorName(selected.factor)} · 每日 IC 与 Rank IC`} eyebrow="COMPONENT IC SERIES" />
  </details>;
}

function IcDistribution({ result }: { result: Result }) {
  const histogram = result.ic_histogram ?? icHistogram(result.ic_series.map(item => item.ic));
  const maximum = Math.max(1, ...histogram.map(item => item.count));
  const total = histogram.reduce((sum, item) => sum + item.count, 0);
  return <article className="card ic-distribution"><p className="eyebrow">IC DISTRIBUTION</p><h2>IC 分布</h2><div className="bars">{histogram.map(item => <div className="bar-row" key={item.lower}><span>{item.lower.toFixed(1)}～{item.upper.toFixed(1)}</span><div><i style={{ width: `${item.count / maximum * 100}%` }} /></div><strong>{item.count}</strong></div>)}</div><small>固定 0.2 宽度分箱 · {total} 个有效交易日，空值不计入</small></article>;
}

function SavedSeriesCharts({ runId, result, onDownloadLongShort, onDownloadGroupNav, showActions = true, includeDistribution = true }: {
  runId: string;
  result: Result;
  onDownloadLongShort: (runId: string, result: Result) => void;
  onDownloadGroupNav: (runId: string, result: Result) => void;
  showActions?: boolean;
  includeDistribution?: boolean;
}) {
  const knownDates = result.daily_coverage?.map(item => item.date) ?? [];
  return <section className="chart-grid" aria-label={`Run ${runId} 的逐日曲线`}>
    <IcSeriesChart key={runId} runId={runId} series={result.ic_series} knownDates={knownDates} showDownload={showActions} timeSplit={result.time_split} />
    <NavChart key={`${runId}-long-short`} inspectorId={`long-short-date-${runId}`} eyebrow="LONG SHORT NAV" title="多空组合净值" lines={[
      { label: "毛净值", color: "#277a5b", points: result.long_short_series.map(item => ({ date: item.date, value: item.nav })) },
      { label: "成本后净值", color: "#d69043", points: result.long_short_series.map(item => ({ date: item.date, value: item.net_nav })) },
    ]} knownDates={knownDates} note={`初值 1；成本后净值扣除 ${result.transaction_cost_bps} bps 单边成本`}
      action={showActions && <button className="secondary" onClick={() => onDownloadLongShort(runId, result)}>下载多空逐日 CSV</button>} />
    {includeDistribution && <IcDistribution result={result} />}
    {result.portfolio_risk?.status === "ok" && <>
      <NavChart key={runId + "-risk"} inspectorId={"risk-date-" + runId} eyebrow="DRAWDOWN" title="组合回撤（%）" baseline={0}
        lines={[
          {label:"多空扣费后",color:"#b35436",points:result.portfolio_risk.daily.flatMap(p => p.net_drawdown == null ? [] : [{date:p.date,value:100*p.net_drawdown}])},
          {label:"最高组",color:"#277a5b",points:result.portfolio_risk.daily.flatMap(p => p.top_drawdown == null ? [] : [{date:p.date,value:100*p.top_drawdown}])},
        ]} knownDates={knownDates} note="回撤以百分数显示，零表示达到前高，期初净值为 1" />
      <NavChart key={runId + "-benchmark"} inspectorId={"benchmark-date-" + runId} eyebrow="BENCHMARK" title="最高组与样本等权净值"
        lines={[
          {label:"最高组",color:"#277a5b",points:result.portfolio_risk.daily.map(p => ({date:p.date,value:p.top_nav}))},
          {label:"样本等权",color:"#62789c",points:result.portfolio_risk.daily.map(p => ({date:p.date,value:p.benchmark_nav}))},
        ]} knownDates={knownDates} note="均为扣费前净值，基准按当日有效股票等权计算" />
    </>}
    <NavChart key={`${runId}-groups`} inspectorId={`group-date-${runId}`} eyebrow="QUANTILE NAV" title="各组净值" lines={(result.group_nav ?? []).map(item => ({
      label: `Q${item.group}`, color: groupColors[(item.group - 1) % groupColors.length],
      points: item.points.map(point => ({ date: point.date, value: point.nav })),
    }))} knownDates={knownDates} note="各组等权日收益连乘，初值 1；与分组平均收益使用同一结果数据"
      action={showActions && <button className="secondary" onClick={() => onDownloadGroupNav(runId, result)}>下载各组逐日净值 CSV</button>} wide />
  </section>;
}

function ExposureAudit({ audit }: { audit: MarketExposures }) {
  return <div className="market-audit">
    <strong>行业与历史总市值核对</strong>
    {audit.selected_count && <p>年初固定抽样 {audit.selected_count} 只，可用 {audit.available_count} 只。估值源无记录的证券为 {audit.unavailable_symbols?.join("、") || "无"}。已排除停牌及 ST 行。</p>}
    <p>按证券与交易日匹配 {audit.matched_rows.toLocaleString("zh-CN")} 行，覆盖 {audit.trading_days} 日、{audit.industry_count} 个行业。期内分类变动 {audit.changed_symbols} 只。</p>
    <p>总市值与未复权收盘价乘总股本的最大差额为 {audit.max_cap_difference_cny.toFixed(2)} 元。联合中性化最小自由度为 {audit.min_joint_residual_df}。</p>
    <small>文件声明为 BaoStock 后复权行情与东方财富历史估值。行业时点未经独立认证。</small>
    <details><summary>查看原始输入摘要</summary><code>{audit.source_sha256}</code></details>
  </div>;
}

const years = [2020, 2021, 2022, 2023, 2024, 2025];
function AnnualPanel({result}: {result: Result}) {
  const rows = result.annual_breakdown;
  if (!rows?.length) return null;
  const rate = (v?: number) => v == null ? "—" : (v * 100).toFixed(2) + "%";
  const index = rows.some(r => r.index_return != null);
  return <section className="card"><h2>年度研究表现</h2>
    <p>按实际评估期汇总，滚动策略仅含样本外日期。跨年账户承接上一年末净值，首尾年份可能不足全年。</p>
    <div style={{overflowX:"auto"}}><table><thead><tr><th>年份</th><th>评估日</th><th>平均 IC</th><th>平均 Rank IC</th>
      {result.execution && <th>账户收益</th>}{index && <><th>沪深300</th><th>超额</th></>}</tr></thead>
      <tbody>{rows.map(r => <tr key={r.year}><td>{r.year}</td><td>{r.days}</td><td>{r.ic?.toFixed(4) ?? "—"}</td>
        <td>{r.rank_ic?.toFixed(4) ?? "—"}</td>{result.execution && <td>{rate(r.account_return)}</td>}
        {index && <><td>{rate(r.index_return)}</td><td>{rate(r.excess)}</td></>}</tr>)}</tbody></table></div>
    {result.selection_notice && <p>{result.selection_notice}</p>}
    {result.financial_notice && <p>{result.financial_notice}</p>}
    <small>{result.historical_notice}</small></section>;
}

function HistoricalCoverage({ data }: { data: HistoricalExposures }) {
  if (data.schema === "qlib_baostock_v2") return <div className="notice">六年全包估值匹配 {data.matched_rows.toLocaleString()} / {data.member_rows.toLocaleString()}，涉及 {data.industry_count} 个行业，缺失 {data.member_rows - data.matched_rows} 条。{data.notice}</div>;
  const missing = Object.entries(data.excluded_by_symbol);
  return <div className="notice">全年成分日估值匹配 {data.matched_rows.toLocaleString()} / {data.member_rows.toLocaleString()}，涉及 {data.industry_count} 个行业。
    {missing.length > 0 && <>中性化或交易模拟排除 {missing.map(([code, days]) => code + "（" + days + " 日）").join("、")}。</>}
    {data.notice}</div>;
}

function ExposurePanel({ data }: { data: ExposureSummary }) {
  return <section className="card exposure-review">
    <div className="section-title"><h2>{controlNames[data.mode]} · 调整前后</h2><span>共同有效 {data.paired_days} 日</span></div>
    <div className="exposure-values">
      <div>IC 均值 <b>{number(data.before.ic)} → {number(data.after.ic)}</b></div>
      <div>Rank IC 均值 <b>{number(data.before.rank_ic)} → {number(data.after.rank_ic)}</b></div>
      <div>最小残差自由度 <b>{data.daily.reduce((min, row) => Math.min(min, row.residual_df), Infinity)}</b></div>
      <div>单股行业日 <b>{data.daily.reduce((total, row) => total + row.singleton_count, 0)}</b></div>
      <div>零残差天数 <b>{data.daily.filter(row => row.zero_residual).length} / {data.daily.length}</b></div>
    </div>
    {data.daily.some(row => row.residual_df < 5) && <p role="note">部分截面残差自由度不足 5。单股行业得分归零，少量剩余观测可能显著影响相关系数，建议扩大同行业样本。</p>}
    <small>仅对照调整前后两个指标均可计算的日期。详细暴露检查与月度表现见本次报告。</small>
  </section>;
}

const pages = [
  ["dashboard", "项目总览", "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z"],
  ["research", "研究工作台", "M3 3v18h18 M6 15l5-6 4 3 6-8"],
  ["datasets", "数据集", "M4 6a8 3 0 1 0 16 0a8 3 0 1 0-16 0v12a8 3 0 0 0 16 0V6 M4 12a8 3 0 0 0 16 0"],
  ["factors", "因子库", "M12 3l10 5-10 5L2 8z M2 12l10 5 10-5 M2 16l10 5 10-5"],
  ["tasks", "任务中心", "M3 6l2 2 3-4 M11 6h10 M3 13l2 2 3-4 M11 13h10 M3 20h5 M11 20h10"],
  ["comparisons", "实验对比", "M4 20V9h6v11z M14 20V4h6v16z"],
  ["reports", "报告中心", "M5 3h10l4 4v14H5z M14 3v5h5 M9 12h6 M9 16h6"],
  ["users", "用户管理", "M8 12a4 4 0 1 0 0-8a4 4 0 1 0 0 8 M2 21v-2a6 4 0 0 1 12 0v2 M16 5a4 4 0 0 1 0 7 M17 15q5 0 5 6"],
] as const;

function Fold({title, children}: React.PropsWithChildren<{title: string}>) {
  const [open, setOpen] = React.useState(false);
  return <details className="fold" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>{title}</summary>{open && children}
  </details>;
}

// A list may stay pinned while the user reads the bottom of another result.
function revealDetail(selector: string) {
  requestAnimationFrame(() => {
    const section = document.querySelector(selector);
    if (!section) return;
    const top = section.getBoundingClientRect().top;
    if (top < 0 || top > window.innerHeight * 0.55) section.scrollIntoView({block:"start"});
  });
}

function App() {
  const [user, setUser] = React.useState<User | null>(null);
  const [authChecked, setAuthChecked] = React.useState(false);
  const [view, setView] = React.useState<"dashboard" | "research" | "factors" | "datasets" | "tasks" | "comparisons" | "reports" | "users">("dashboard");
  const [dashboard, setDashboard] = React.useState<Dashboard | null>(null);
  const [users, setUsers] = React.useState<User[]>([]);
  const [rawTask, setTask] = React.useState<Task | null>(null);
  const [taskConfigKey, setTaskConfigKey] = React.useState("");
  const [tasks, setTasks] = React.useState<Task[]>([]);
  const [selectedTaskId, setSelectedTaskId] = React.useState("");
  const [taskQuery, setTaskQuery] = React.useState("");
  const [taskStatusFilter, setTaskStatusFilter] = React.useState<TaskStatusFilter>("all");
  const [taskLogs, setTaskLogs] = React.useState<SelectedResource<RunLog[]> | null>(null);
  const [taskConclusion, setTaskConclusion] = React.useState<Conclusion | null>(null);
  const [comparisonRunIds, setComparisonRunIds] = React.useState<string[]>([]);
  const [comparison, setComparison] = React.useState<Comparison | null>(null);
  const [comparisonCandidatesLoading, setComparisonCandidatesLoading] = React.useState(false);
  const [reports, setReports] = React.useState<Report[]>([]);
  const [reportListLoading, setReportListLoading] = React.useState(false);
  const [reportQuery, setReportQuery] = React.useState("");
  const [selectedReportId, setSelectedReportId] = React.useState("");
  const [previewError, setPreviewError] = React.useState("");
  const [previewRetry, setPreviewRetry] = React.useState(0);
  const [reportHtml, setReportHtml] = React.useState<SelectedResource<string> | null>(null);
  const [datasets, setDatasets] = React.useState<Dataset[]>([]);
  const [factors, setFactors] = React.useState<Factor[]>([]);
  const [selectedFactorKey, setSelectedFactorKey] = React.useState("momentum_20d");
  const [researchMode, setResearchMode] = React.useState<"single" | "composite" | "historical">("single");
  const [priceBasis, setPriceBasis] = React.useState<"source_close" | "factor_adjusted">("source_close");
  const [compositeMethod, setCompositeMethod] = React.useState<Weighting>("equal");
  const [historicalMethod, setHistoricalMethod] = React.useState<Weighting>("equal");
  const [capPercent, setCapPercent] = React.useState(50);
  const [correlationPenalty, setCorrelationPenalty] = React.useState(1);
  const [holdingPenalty, setHoldingPenalty] = React.useState(0);
  const [turnoverPenalty, setTurnoverPenalty] = React.useState(.5);
  const [trainingWindow, setTrainingWindow] = React.useState(60);
  const [rebalanceInterval, setRebalanceInterval] = React.useState(20);
  const [screening, setScreening] = React.useState(false);
  const [minIC, setMinIC] = React.useState("0.01");
  const [maxCorr, setMaxCorr] = React.useState("0.8");
  const [chosen, setChosen] = React.useState<string[]>(mixedKeys);
  const [reversed, setReversed] = React.useState<string[]>(["pe","pb"]);
  const [financialChoice, setFinancialChoice] = React.useState("price");
  const [compositeFactors, setCompositeFactors] = React.useState(["momentum_20d", "reversal_5d"]);
  const [lookback, setLookback] = React.useState(20);
  const [neutralization, setNeutralization] = React.useState<Neutralization>("none");
  const [winsorize, setWinsorize] = React.useState(true);
  const [standardize, setStandardize] = React.useState(true);
  const [groups, setGroups] = React.useState(5);
  const [transactionCostBps, setTransactionCostBps] = React.useState(10);
  const [selectedDataset, setSelectedDataset] = React.useState("");
  const [bundleId, setBundleId] = React.useState("");
  const [sampleStart, setSampleStart] = React.useState("");
  const [sampleEnd, setSampleEnd] = React.useState("");
  const [validationStart, setValidationStart] = React.useState("");
  const [enhance, setEnhance] = React.useState(false);
  const [stockCap, setStockCap] = React.useState(8);
  const [industryBand, setIndustryBand] = React.useState(5);
  const [simulateTrades, setSimulateTrades] = React.useState(false);
  const [execution, setExecution] = React.useState(executionDefaults);
  const [historicalNeutralization, setHistoricalNeutralization] = React.useState<Neutralization>("none");
  const [historicalSplitEnabled, setHistoricalSplitEnabled] = React.useState(false);
  const [sampleSymbols, setSampleSymbols] = React.useState("");
  const [datasetPreview, setDatasetPreview] = React.useState<DatasetPreview | null>(null);
  const [adapterPreview, setAdapterPreview] = React.useState<AdapterPreview | null>(null);
  const [isParquet, setIsParquet] = React.useState(false);
  React.useEffect(() => { if (view !== "datasets") setIsParquet(false); }, [view]);
  const [adapterPreviewAttempted, setAdapterPreviewAttempted] = React.useState(false);
  const [uploadIssues, setUploadIssues] = React.useState<string[]>([]);
  const [adapterPreviewInvalidated, setAdapterPreviewInvalidated] = React.useState(false);
  const [loading, setLoading] = React.useState(false);
  const [researchRunning, setResearchRunning] = React.useState(false);
  const [comparisonLoading, setComparisonLoading] = React.useState(false);
  const researchSession = React.useRef(0);
  const comparisonSession = React.useRef(0);
  const authSession = React.useRef(0);
  const taskLoadSerial = React.useRef(0);
  const reportLoadSerial = React.useRef(0);
  const latestTaskSnapshot = React.useRef<Task[]>([]);
  const [notice, setNotice] = React.useState("");
  const published = datasets.filter(item => item.status === "published");
  const isHistoricalDataset = (item: Dataset) => item.quality_report.dataset_kind === "hs300_bundle_v1";
  const eligibleDatasets = published.filter(item => researchMode === "historical" ? isHistoricalDataset(item) : !isHistoricalDataset(item));
  const selected = eligibleDatasets.find(item => item.id === selectedDataset) ?? eligibleDatasets[0];
  const multiYear = selected?.dataset_key === "hs300_2020_2025" && researchMode === "historical";
  const financial = multiYear ? selected?.quality_report.financial : undefined;
  const historicalFactorSet = financial ? financialChoice : "price";
  const custom = historicalFactorSet === "custom";
  const financialSingle = custom ? chosen.length === 1 : !["price", "fundamental"].includes(historicalFactorSet);
  const weighting = financialSingle || (historicalMethod === "rolling_screen" && researchMode === "historical" && !custom) ? "equal" : researchMode === "historical" ? historicalMethod : researchMode === "composite" ? compositeMethod : "equal";
  const dynamicScreen = weighting === "rolling_screen";
  const rolling = weighting !== "equal";
  const [firstYear, setFirstYear] = React.useState(2020);
  const [lastYear, setLastYear] = React.useState(2025);
  const [validationYear, setValidationYear] = React.useState(2025);
  const splitYear = Math.min(lastYear, Math.max(firstYear + 1, validationYear));
  const canSplit = !multiYear || firstYear < lastYear;
  const financialDataset = published.find(item => item.quality_report.financial);
  const selectedFactor = factors.find(item => item.id === selectedFactorKey) ?? factors[0];
  const [datasetQuery, setDatasetQuery] = React.useState("");
  const [datasetStatus, setDatasetStatus] = React.useState("all");
  const [candidateQuery, setCandidateQuery] = React.useState("");
  const [detail, setDetail] = React.useState<Task | null>(null);
  const [detailError, setDetailError] = React.useState("");
  const [retryDetail, setRetryDetail] = React.useState(0);
  const [listLoading, setListLoading] = React.useState(false);
  const filteredDatasets = datasets.filter(d => (datasetStatus === "all" || datasetStatus === d.status)
    && [d.name, d.dataset_key, d.version, d.id].some(v => v.toLowerCase().includes(datasetQuery.trim().toLowerCase())));
  const candidates = filterTasks(tasks, candidateQuery, "success").filter(t => t.has_result);
  const visibleTasks = filterTasks(tasks, taskQuery, taskStatusFilter);
  const summary = visibleTasks.find(item => item.id === selectedTaskId) ?? visibleTasks[0];
  const selectedTask = detail && detail.id === summary?.id && detail.status === summary.status ? detail : summary;
  const detailId = view === "tasks" && summary?.status === "success" && summary.has_result ? summary.id : undefined;
  React.useEffect(() => {
    if (!detailId || !user || detail?.id === detailId) return;
    const controller = new AbortController();
    setDetailError("");
    apiFetch("/research/tasks/" + detailId, {signal: controller.signal}).then(async response => {
      if (!response.ok) throw new Error();
      const full: Task = await response.json();
      if (!controller.signal.aborted) setDetail(full);
    }).catch(() => { if (!controller.signal.aborted) setDetailError(detailId); });
    return () => controller.abort();
  }, [detailId, detail?.id, user, retryDetail]);
  const visibleReports = filterReports(reports, reportQuery);
  const selectedReport = selectVisibleReport(visibleReports, selectedReportId);
  const selectedReportDataset = reportDatasetByIdentity(datasets, selectedReport);
  const reportCalendarNotice = reportCalendarRiskNotice(selectedReportDataset);
  const calendarPreviewDetails = adapterPreview ? adapterCalendarDetails(adapterPreview.report.validation) : null;
  const visibleTaskLogs = forSelectedId(taskLogs, selectedTask?.id);
  const visibleTaskConclusion = taskConclusion?.run_id === selectedTask?.id ? taskConclusion : null;
  const visibleReportHtml = forSelectedId(reportHtml, selectedReport?.run_id);

  const focusTask = (runId: string) => {
    setSelectedTaskId(runId);
    setTaskQuery(runId);
    setTaskStatusFilter("all");
  };
  const openTask = (runId: string) => {
    focusTask(runId);
    setView("tasks");
  };
  const openSelectedReportTask = () => {
    if (selectedReport) openTask(selectedReport.run_id);
  };
  const openSelectedTaskReport = () => {
    if (!selectedTask || selectedTask.status !== "success") return;
    setSelectedReportId(selectedTask.id);
    setReportQuery(selectedTask.id);
    setReportListLoading(true);
    setView("reports");
  };
  const downloadLongShort = (runId: string, result: Result) => {
    saveBlobAsFile(
      new Blob([longShortCsv(runId, result.transaction_cost_bps, result.long_short_series)], { type: "text/csv;charset=utf-8" }),
      longShortFilename(runId),
    );
  };
  const downloadGroupNav = (runId: string, result: Result) => {
    saveBlobAsFile(
      new Blob([groupNavCsv(runId, result.group_nav ?? [])], { type: "text/csv;charset=utf-8" }),
      groupNavFilename(runId),
    );
  };
  const researchInput = {
    mode: researchMode,
    datasetId: selected?.id ?? null,
    factorId: selectedFactor?.id ?? null,
    factorDefaultLookback: selectedFactor?.default_lookback ?? null,
    compositeFactors, weighting, trainingWindow, rebalanceInterval,
    maxWeight: capPercent / 100, correlationPenalty, turnoverPenalty, holdingPenalty,
    lookback,
    groups,
    winsorize,
    standardize,
    transactionCostBps,
    priceBasis,
    neutralization,
    sourceAdjustmentFlags: selected?.quality_report.adapter_report?.source_adjustment_flags,
    datasetColumns: selected?.quality_report.columns,
    missingAdjustmentCount: selected?.quality_report.missing_counts?.adj_factor,
    missingAdjustmentBySymbol: selected?.quality_report.missing_adj_factor_by_symbol,
    sampleStart,
    sampleEnd,
    validationStart,
    historicalSplitEnabled: canSplit && (dynamicScreen || historicalSplitEnabled),
    historicalFactorSet,
    screening: researchMode === "historical" && custom && (dynamicScreen || screening) && canSplit && chosen.length >= 2
      ? {min_abs_rank_ic: minIC.trim() ? Number(minIC) : NaN, max_correlation:Number(maxCorr)} : undefined,
    historicalFactors: custom ? chosen : undefined,
    historicalInverted: custom ? reversed.filter(k => chosen.includes(k)) : undefined,
    historicalYears: multiYear ? {start:firstYear, end:lastYear, validation:splitYear} : undefined,
    hasBenchmark: Boolean(selected?.quality_report.benchmark),
    execution: simulateTrades && selected?.quality_report.historical_exposures ? {
      ...execution, ...(enhance && selected.quality_report.benchmark
        ? {enhancement: {stock_cap_pct: stockCap, industry_band_pct: industryBand}} : {})
    } : undefined,
    historicalNeutralization: selected?.quality_report.historical_exposures ? historicalNeutralization : "none",
    hasHistoricalExposures: Boolean(selected?.quality_report.historical_exposures),
    sampleSymbols,
  };
  const { parameters: researchParameters, key: researchConfigKey } = buildResearchConfiguration(researchInput);
  const researchValidationError = validateResearchConfiguration(researchInput, selected?.start_date, selected?.end_date);
  const recovered = latestResearchTask(rawTask, tasks, researchRunning);
  const recoverId = recovered !== rawTask && recovered?.has_result ? recovered.id : undefined;
  React.useEffect(() => {
    if (!recoverId || researchRunning) return;
    const controller = new AbortController();
    apiFetch("/research/tasks/" + recoverId, {signal: controller.signal}).then(async response => {
      if (!response.ok) throw new Error();
      const full: Task = await response.json();
      if (!controller.signal.aborted) setTask(current => current?.id === recoverId ? full : current);
    }).catch(() => { if (!controller.signal.aborted) setNotice("恢复研究结果失败，请到任务中心重试。"); });
    return () => controller.abort();
  }, [recoverId, researchRunning]);
  const task = resultForConfiguration(recoverId ? rawTask : recovered, taskConfigKey, researchConfigKey);

  const loadDatasets = React.useCallback(async () => {
    const session = authSession.current;
    const value = await loadForCurrentSession(async () => {
      const response = await apiFetch("/datasets");
      if (!response.ok) throw new Error("数据版本加载失败");
      return response.json() as Promise<Dataset[]>;
    }, session, () => authSession.current);
    if (!value) return;
    setDatasets(value);
    setSelectedDataset(current => current || value.find(item => item.status === "published")?.id || "");
  }, []);

  const loadFactors = React.useCallback(async () => {
    const session = authSession.current;
    const value = await loadForCurrentSession(async () => {
      const response = await apiFetch("/factors");
      if (!response.ok) throw new Error("因子库加载失败");
      return response.json() as Promise<Factor[]>;
    }, session, () => authSession.current);
    if (value) setFactors(value);
  }, []);

  const loadDashboard = React.useCallback(async () => {
    const session = authSession.current;
    const value = await loadForCurrentSession(async () => {
      const response = await apiFetch("/dashboard");
      if (!response.ok) throw new Error("项目总览加载失败");
      return response.json() as Promise<Dashboard>;
    }, session, () => authSession.current);
    if (value) setDashboard(value);
  }, []);

  const loadUsers = React.useCallback(async () => {
    const session = authSession.current;
    const value = await loadForCurrentSession(async () => {
      const response = await apiFetch("/users");
      if (!response.ok) throw new Error("用户列表加载失败");
      return response.json() as Promise<User[]>;
    }, session, () => authSession.current);
    if (value) setUsers(value);
  }, []);

  const loadTasks = React.useCallback(async () => {
    const session = authSession.current;
    const request = ++taskLoadSerial.current;
    const value = await loadForLatestRequest(async () => {
      const response = await apiFetch("/research/task-summaries");
      if (!response.ok) throw new Error("任务列表加载失败");
      return response.json() as Promise<Task[]>;
    }, session, () => authSession.current, request, () => taskLoadSerial.current);
    if (!value) return null;
    latestTaskSnapshot.current = value;
    setTasks(value);
    setSelectedTaskId(current => value.some(item => item.id === current) ? current : value[0]?.id || "");
    return value;
  }, []);

  const loadReports = React.useCallback(async () => {
    const session = authSession.current;
    const request = ++reportLoadSerial.current;
    const value = await loadForLatestRequest(async () => {
      const response = await apiFetch("/reports");
      if (!response.ok) throw new Error("报告列表加载失败");
      return response.json() as Promise<Report[]>;
    }, session, () => authSession.current, request, () => reportLoadSerial.current);
    if (!value) return null;
    setReports(value);
    setSelectedReportId(current => value.some(item => item.run_id === current) ? current : value[0]?.run_id || "");
    return value;
  }, []);

  React.useEffect(() => {
    if (!currentToken) { setAuthChecked(true); return; }
    apiFetch("/auth/me").then(async response => {
      if (!response.ok) throw new Error("登录已过期");
      setUser(await response.json() as User);
    }).catch(() => { currentToken = ""; window.localStorage.removeItem("factorlab_token"); }).finally(() => setAuthChecked(true));
  }, []);
  React.useEffect(() => {
    if (!user) return;
    Promise.all([loadDatasets(), loadFactors(), loadDashboard()]).catch(error => setNotice(String(error)));
  }, [user, loadDatasets, loadFactors, loadDashboard]);
  React.useEffect(() => {
    if (!selected) return;
    setSampleStart(selected.start_date ?? "");
    setSampleEnd(selected.end_date ?? "");
  }, [selected?.id]);
  React.useEffect(() => {
    if (!user || view !== "tasks") return;
    setListLoading(true);
    return startTaskPolling(
      async () => (await loadTasks()) ?? latestTaskSnapshot.current,
      error => setNotice(String(error)),
      () => setListLoading(false),
    );
  }, [user, view, loadTasks]);
  React.useEffect(() => {
    if (!user || view !== "comparisons") return;
    setComparisonCandidatesLoading(true);
    return startTaskPolling(
      async () => (await loadTasks()) ?? latestTaskSnapshot.current,
      error => setNotice(String(error)),
      () => setComparisonCandidatesLoading(false),
    );
  }, [user, view, loadTasks]);
  React.useEffect(() => {
    if (!user || view !== "reports") return;
    setReportListLoading(true);
    return startReportPolling(
      loadReports,
      error => setNotice(String(error)),
      () => setReportListLoading(false),
    );
  }, [user, view, loadReports]);
  React.useEffect(() => { if (user?.role === "admin" && view === "users") loadUsers().catch(error => setNotice(String(error))); }, [user, view, loadUsers]);
  React.useEffect(() => {
    if (!user || view !== "reports" || !selectedReport) { setReportHtml(null); return; }
    const controller = new AbortController();
    setPreviewError("");
    apiFetch(`/reports/${selectedReport.run_id}/html`, {signal:controller.signal}).then(async response => {
      if (!response.ok) throw new Error();
      const html = await response.text();
      if (!controller.signal.aborted) setReportHtml({ id: selectedReport.run_id, value: html });
    }).catch(() => { if (!controller.signal.aborted) setPreviewError(selectedReport.run_id); });
    return () => controller.abort();
  }, [user, view, selectedReport?.run_id, previewRetry]);
  React.useEffect(() => {
    if (!user || view !== "tasks" || !selectedTask) { setTaskLogs(null); return; }
    let active = true;
    apiFetch(`/research/tasks/${selectedTask.id}/logs`).then(async response => {
      if (!response.ok) throw new Error("任务日志加载失败");
      const logs = await response.json() as RunLog[];
      if (active) setTaskLogs({ id: selectedTask.id, value: logs });
    }).catch(error => { if (active) setNotice(String(error)); });
    return () => { active = false; };
  }, [user, view, selectedTask?.id, selectedTask?.status]);
  React.useEffect(() => {
    if (!user || view !== "tasks" || selectedTask?.status !== "success") { setTaskConclusion(null); return; }
    let active = true;
    apiFetch(`/research/tasks/${selectedTask.id}/conclusion`).then(async response => {
      if (!response.ok) throw new Error("研究结论加载失败");
      const conclusion = await response.json() as Conclusion;
      if (active) setTaskConclusion(conclusion);
    }).catch(error => { if (active) setNotice(String(error)); });
    return () => { active = false; };
  }, [user, view, selectedTask?.id, selectedTask?.status]);

  async function runResearch() {
    if (!researchParameters) { setNotice(researchMode === "historical" ? "请先注册并发布历史沪深300数据包" : "请先选择可用的数据版本与研究因子"); setView("datasets"); return; }
    if (researchValidationError) { setNotice(researchValidationError); return; }
    const session = ++researchSession.current;
    const isCurrent = () => researchSession.current === session;
    // A long-running study must not lock the task center's cancel and refresh actions.
    setResearchRunning(true); setNotice(""); setTask(null); setTaskConfigKey(researchConfigKey);
    let submittedId = "";
    try {
      const endpoint = researchMode === "historical" ? "/research/historical-tasks" : researchMode === "composite" ? "/research/composite-tasks" : "/research/tasks";
      const response = await apiFetch(endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(researchParameters) });
      const payload = await response.json();
      if (!isCurrent()) return;
      const value = payload as Task;
      if (!response.ok) throw new Error(errorMessage(payload, "任务提交失败"));
      submittedId = value.id;
      setTask(value);
      await pollResearchTask(value, async () => {
        const poll = await apiFetch(`/research/tasks/${value.id}`);
        const pollPayload = await poll.json();
        if (!poll.ok) throw new Error(errorMessage(pollPayload, "任务状态查询失败"));
        return pollPayload as Task;
      }, setTask, isCurrent, () => new Promise(resolve => window.setTimeout(resolve, 500)));
    } catch (error) {
      if (!isCurrent()) return;
      if (submittedId) {
        setNotice(`任务 ${submittedId.slice(0, 8)} 已提交，状态刷新中断。请到任务中心核对进度后再决定是否重新运行。`);
      } else {
        setTask({ id: "local-error", status: "failed", error_summary: String(error) });
      }
    } finally {
      if (isCurrent()) {
        setResearchRunning(false);
        loadTasks().catch(() => undefined);
        loadReports().catch(() => undefined);
        loadDashboard().catch(() => undefined);
      }
    }
  }

  async function uploadDataset(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setLoading(true); setNotice("");
    setUploadIssues([]);
    const form = event.currentTarget;
    const session = authSession.current;
    try {
      const body = prepareAdapterImportBody(new FormData(form), adapterPreview, adapterPreviewInvalidated);
      const response = await apiFetch("/datasets/import", { method: "POST", body });
      const payload = await response.json();
      if (session !== authSession.current) return;
      if (!response.ok) {
        const issues = csvQualityIssues(payload);
        if (issues.length) { setUploadIssues(issues); return; }
        throw new Error(errorMessage(payload, "数据导入失败"));
      }
      setDatasetQuery(""); setDatasetStatus("all");
      setIsParquet(false); setNotice(`已导入 ${payload.name}，请检查后发布`); form.reset(); setAdapterPreview(null);
      setAdapterPreviewAttempted(false); setAdapterPreviewInvalidated(false); await loadDatasets();
    } catch (error) { if (session === authSession.current) setNotice(String(error)); }
    finally { if (session === authSession.current) setLoading(false); }
  }

  async function registerHistoricalBundle(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setLoading(true); setNotice("");
    try {
      const response = await apiFetch("/datasets/register-hs300-bundle", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bundle_id: bundleId.trim() }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(errorMessage(payload, "历史包注册失败"));
      setBundleId(""); setNotice(`历史数据包 ${payload.version} 已注册为草稿，请核对后发布`);
      setDatasetQuery(""); setDatasetStatus("all");
      await loadDatasets();
    } catch (error) { setNotice(String(error)); }
    finally { setLoading(false); }
  }

  async function previewAdapter(event: React.MouseEvent<HTMLButtonElement>) {
    const form = event.currentTarget.form;
    const file = form?.elements.namedItem("file") as HTMLInputElement | null;
    if (!file?.files?.[0]) { setNotice("请先选择需要适配的 CSV 文件"); return; }
    const selectedFile = file.files[0];
    const session = authSession.current;
    const body = new FormData(); body.append("file", selectedFile);
    setAdapterPreviewAttempted(true); setLoading(true); setNotice(""); setUploadIssues([]);
    setAdapterPreview(null);
    setAdapterPreviewInvalidated(true);
    try {
      const response = await apiFetch("/datasets/adapt/preview", { method: "POST", body });
      const payload = await response.json();
      if (session !== authSession.current || file.files?.[0] !== selectedFile) return;
      if (!response.ok) {
        const issues = csvQualityIssues(payload);
        if (issues.length) { setUploadIssues(issues); return; }
        throw new Error(errorMessage(payload, "字段适配预览失败"));
      }
      setAdapterPreview(payload as AdapterPreview);
      setAdapterPreviewInvalidated(false);
      const normalize = form?.elements.namedItem("normalize_cn_csv") as HTMLInputElement | null;
      if (normalize) normalize.checked = true;
    } catch (error) { if (session === authSession.current) setNotice(String(error)); }
    finally { if (session === authSession.current) setLoading(false); }
  }

  async function publishDataset(id: string) {
    setLoading(true); setNotice("");
    try {
      const response = await apiFetch(`/datasets/${id}/publish`, { method: "POST" });
      const payload = await response.json();
      if (!response.ok) throw new Error(errorMessage(payload, "发布失败"));
      setDatasetStatus("all"); setNotice(`数据版本 ${payload.version} 已发布`); await loadDatasets(); setSelectedDataset(id);
    } catch (error) { setNotice(String(error)); }
    finally { setLoading(false); }
  }

  async function toggleDatasetPreview(id: string, filters?: URLSearchParams) {
    if (!filters && datasetPreview?.dataset_id === id) { setDatasetPreview(null); return; }
    setLoading(true); setNotice("");
    try {
      const query = filters ? "prices?" + filters.toString() : "preview?limit=20";
      const response = await apiFetch(`/datasets/${id}/${query}`);
      const payload = await response.json();
      if (!response.ok) throw new Error(errorMessage(payload, "数据预览加载失败"));
      setDatasetPreview(payload as DatasetPreview);
    } catch (error) { setNotice(String(error)); }
    finally { setLoading(false); }
  }

  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setLoading(true); setNotice("");
    const data = new FormData(event.currentTarget);
    try {
      const response = await fetch(`${apiBase}/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: data.get("username"), password: data.get("password") }) });
      const payload = await response.json();
      if (!response.ok) throw new Error(errorMessage(payload, "登录失败"));
      currentToken = payload.access_token; window.localStorage.setItem("factorlab_token", currentToken);
      const me = await apiFetch("/auth/me");
      setUser(await me.json() as User);
    } catch (error) { setNotice(String(error)); }
    finally { setLoading(false); }
  }

  function logout() {
    researchSession.current += 1;
    comparisonSession.current += 1;
    authSession.current += 1;
    currentToken = "";
    window.localStorage.removeItem("factorlab_token");
    setUser(null);
    setView("dashboard");
    setDashboard(null);
    setUsers([]);
    setDatasets([]);
    setFactors([]);
    setTask(null);
    setTaskConfigKey("");
    setTasks([]);
    setDetail(null);
    setDetailError("");
    setCandidateQuery("");
    setDatasetQuery("");
    setDatasetStatus("all");
    latestTaskSnapshot.current = [];
    setSelectedTaskId("");
    setTaskQuery("");
    setTaskStatusFilter("all");
    setTaskLogs(null);
    setTaskConclusion(null);
    setComparisonRunIds([]);
    setComparison(null);
    setComparisonLoading(false);
    setReports([]);
    setSelectedReportId("");
    setReportQuery("");
    setReportHtml(null);
    setDatasetPreview(null);
    setUploadIssues([]);
    setAdapterPreview(null);
    setAdapterPreviewAttempted(false);
    setAdapterPreviewInvalidated(false);
    setNotice("");
    setLoading(false);
    setResearchRunning(false);
  }

  async function downloadReport() {
    if (!selectedReport) return;
    setNotice("");
    try {
      const filename = await downloadDisclosedReport(selectedReport.run_id, apiFetch, saveBlobAsFile);
      setNotice(`已发起 ${filename} 下载；请在浏览器下载列表确认文件。原始归档未改写。`);
    } catch (error) {
      setNotice(`披露版报告下载失败：${String(error)}`);
    }
  }

  async function downloadMatrix(task: Task) {
    try {
      const response = await apiFetch(`/research/tasks/${task.id}/observations.parquet`);
      if (!response.ok) throw new Error(errorMessage(await response.json(), "因子观测表下载失败"));
      saveBlobAsFile(await response.blob(), `observations-${task.id.slice(0,8)}.parquet`);
    } catch (error) { setNotice(String(error)); }
  }

  async function downloadReproducibilityBundle() {
    if (!selectedTask) return;
    setNotice("");
    try {
      const response = await apiFetch(`/research/tasks/${selectedTask.id}/reproducibility.json`);
      if (!response.ok) { const payload = await response.json(); throw new Error(errorMessage(payload, "复现包下载失败")); }
      saveBlobAsFile(await response.blob(), `factor-run-${selectedTask.id.slice(0, 8)}.json`);
    } catch (error) { setNotice(String(error)); }
  }

  async function downloadHistoricalAudit(table: "daily" | "unlabeled", runId = task?.id) {
    if (!runId) return;
    setNotice("");
    try {
      const response = await apiFetch(`/research/tasks/${runId}/historical-audit/${table}.csv`);
      if (!response.ok) { const payload = await response.json(); throw new Error(errorMessage(payload, "审计 CSV 下载失败")); }
      saveBlobAsFile(await response.blob(), `historical-audit-${table}-${runId.slice(0, 8)}.csv`);
    } catch (error) { setNotice(String(error)); }
  }

  async function taskAction(action: "cancel" | "retry") {
    if (!selectedTask) return;
    const session = authSession.current;
    setLoading(true); setNotice("");
    try {
      const response = await apiFetch(`/research/tasks/${selectedTask.id}/${action}`, { method: "POST" });
      const payload = await response.json();
      if (session !== authSession.current) return;
      if (!response.ok) throw new Error(errorMessage(payload, action === "cancel" ? "取消失败" : "重试失败"));
      if (action === "retry") focusTask(payload.id);
      setNotice(action === "cancel" ? "取消请求已提交" : "已创建新的重试任务");
      await loadTasks();
    } catch (error) { if (session === authSession.current) setNotice(String(error)); }
    finally { if (session === authSession.current) setLoading(false); }
  }

  function toggleComparisonRun(id: string) {
    comparisonSession.current += 1;
    setComparisonLoading(false);
    setComparison(null);
    setNotice("");
    setComparisonRunIds(current => current.includes(id) ? current.filter(item => item !== id) : current.length < 6 ? [...current, id] : current);
  }

  async function runComparison() {
    if (comparisonRunIds.length < 2) return;
    const session = ++comparisonSession.current;
    const isCurrent = () => comparisonSession.current === session;
    const runIds = [...comparisonRunIds];
    setComparisonLoading(true); setNotice("");
    try {
      const payload = await resolveCurrentComparison(async () => {
        const response = await apiFetch("/research/comparisons", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ run_ids: runIds }) });
        const value = await response.json();
        if (!response.ok) throw new Error(errorMessage(value, "实验对比失败"));
        return value as Comparison;
      }, isCurrent);
      if (payload) setComparison(payload);
    } catch (error) { if (isCurrent()) setNotice(String(error)); }
    finally { if (isCurrent()) setComparisonLoading(false); }
  }

  async function downloadComparison(format: "csv" | "html") {
    if (!comparison || comparisonRunIds.length < 2) return;
    const session = ++comparisonSession.current;
    const isCurrent = () => comparisonSession.current === session;
    const runIds = [...comparisonRunIds];
    setComparisonLoading(true); setNotice("");
    try {
      const blob = await resolveCurrentComparison(async () => {
        const response = await apiFetch(`/research/comparisons/export.${format}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ run_ids: runIds }) });
        if (!response.ok) { const payload = await response.json(); throw new Error(errorMessage(payload, "对比文件导出失败")); }
        return response.blob();
      }, isCurrent);
      if (!blob) return;
      saveBlobAsFile(blob, comparisonDownloadFilename(format, runIds));
    } catch (error) { if (isCurrent()) setNotice(String(error)); }
    finally { if (isCurrent()) setComparisonLoading(false); }
  }

  function downloadComparisonJson() {
    if (!comparison || comparisonLoading) return;
    const runIds = comparison.items.map(item => item.run_id);
    const blob = new Blob([comparisonJsonContent(comparison)], { type: "application/json;charset=utf-8" });
    saveBlobAsFile(blob, comparisonDownloadFilename("json", runIds));
  }

  async function createPlatformUser(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setLoading(true); setNotice("");
    const form = event.currentTarget; const data = new FormData(form);
    try {
      const response = await apiFetch("/users", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: data.get("username"), display_name: data.get("display_name"), password: data.get("password"), role: data.get("role") }) });
      const payload = await response.json();
      if (!response.ok) throw new Error(errorMessage(payload, "创建用户失败"));
      form.reset(); setNotice(`账号 ${payload.username} 已创建`); await loadUsers();
    } catch (error) { setNotice(String(error)); }
    finally { setLoading(false); }
  }

  async function updatePlatformUser(id: string, changes: Record<string, unknown>) {
    setLoading(true); setNotice("");
    try {
      const response = await apiFetch(`/users/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(changes) });
      const payload = await response.json();
      if (!response.ok) throw new Error(errorMessage(payload, "更新用户失败"));
      setNotice(`账号 ${payload.username} 已更新`); await loadUsers();
    } catch (error) { setNotice(String(error)); }
    finally { setLoading(false); }
  }

  React.useLayoutEffect(() => {
    const label = pages.find(([key]) => key === view)?.[1];
    document.title = user ? label + " · FactorLab" : "FactorLab 多因子研发平台";
    window.scrollTo(0, 0);
    document.querySelector<HTMLElement>("main")?.focus({preventScroll:true});
    document.querySelector("nav .active")?.scrollIntoView({block:"nearest", inline:"nearest"});
  }, [view, user]);

  if (!authChecked) return <div className="login-page"><div className="login-card"><div className="brand dark"><span>FL</span><strong>FactorLab</strong></div><p>正在验证会话…</p></div></div>;
  if (!user) return <div className="login-page"><form className="login-card" onSubmit={login}><div className="brand dark"><span>FL</span><strong>FactorLab</strong></div><p className="eyebrow">PRIVATE RESEARCH PLATFORM</p><h1>登录研究平台</h1>{notice && <div className="error">{notice}</div>}<label>用户名<input name="username" autoComplete="username" required defaultValue="admin" /></label><label>密码<input name="password" type="password" autoComplete="current-password" required /></label><button disabled={loading}>{loading ? "登录中…" : "登录"}</button><small>演示账号由部署环境初始化，请勿在生产环境使用默认密码。</small></form></div>;

  const canResearch = user.role !== "viewer";
  const isAdmin = user.role === "admin";
  const factorName = (key: string) => factors.find(item => item.id === key)?.name ?? key;
  const comparisonMetrics = [["coverage", "有效观测", false], ["ic_mean", "IC均值", false], ["rank_ic_mean", "Rank IC", false], ["icir", "ICIR", false], ["ic_positive_ratio", "IC为正", true], ["long_short_total_return", "毛多空累计收益", true], ["long_short_net_total_return", "成本后多空累计收益", true], ["top_group_turnover", "头部组换手", true],
    ["net_max_drawdown", "多空最大回撤（扣费后）", true], ["net_annual_volatility", "多空年化波动率", true],
    ["net_sharpe", "多空夏普比率", false], ["top_excess_return", "最高组超额（样本等权）", true],
    ["top_tracking_error", "最高组跟踪误差", true], ["top_information_ratio", "最高组信息比率", false]] as const;
  function toggleCompositeFactor(key: string) {
    setCompositeFactors(current => current.includes(key) ? current.filter(item => item !== key) : current.length < 8 ? [...current, key] : current);
  }
  return <div className="shell"><aside><div className="brand"><span>FL</span><strong>FactorLab</strong></div><nav aria-label="主导航">{pages.map(([key, label, icon]) => key === "users" && !isAdmin ? null :
      <button key={key} aria-current={view === key ? "page" : undefined} className={view === key ? "active" : ""}
        onClick={() => {
          if (key === "dashboard") loadDashboard().catch(error => setNotice(String(error)));
          if (key === view) { window.scrollTo(0, 0); return; }
          setView(key);
        }}><svg aria-hidden="true" viewBox="0 0 24 24"><path d={icon}/></svg>{label}</button>)}</nav><div className="account"><strong>{user.display_name}</strong><span>{user.role}</span><button onClick={logout}>退出登录</button></div><p className="scope">课程验收版 · 沪深 A 股日频</p></aside>
    <main tabIndex={-1}>{notice && <div className="notice feedback" role="status"><span>{notice}</span><button aria-label="关闭通知" onClick={() => setNotice("")}>×</button></div>}{view === "dashboard" ? <>
      <header><div><p className="eyebrow">PROJECT OVERVIEW · {dashboard?.scope === "personal" ? "PERSONAL" : "GLOBAL"}</p><h1>项目总览</h1><p>{dashboard?.scope === "personal" ? "展示共享研究资源和你创建的任务与报告。" : "展示平台共享资源及全部研究活动。"}</p></div><button onClick={() => setView("research")} disabled={!canResearch}>{canResearch ? "新建研究" : "只读访问"}</button></header>
      <section className="overview-metrics"><article className="card"><label>已发布数据</label><b>{dashboard?.datasets.published ?? "—"}</b><small>草稿 {dashboard?.datasets.draft ?? 0} · 共 {dashboard?.datasets.total ?? 0} 个版本</small></article><article className="card"><label>内置因子</label><b>{dashboard?.factors.builtin ?? "—"}</b><small>等权、IC 与 ICIR 优化</small></article><article className="card"><label>研究任务</label><b>{dashboard?.tasks.total ?? "—"}</b><small>成功率 {number(dashboard?.tasks.success_rate, true)}</small></article><article className="card"><label>研究报告</label><b>{dashboard?.reports.total ?? "—"}</b><small>成功任务自动归档</small></article></section>
      <section className="overview-grid"><article className="card status-overview"><div className="section-title"><div><p className="eyebrow">TASK HEALTH</p><h2>任务状态分布</h2></div><button onClick={() => openTask("")}>查看全部</button></div>{["success","running","pending","failed","cancelled"].map(status => { const count = dashboard?.tasks.by_status[status] ?? 0; const total = dashboard?.tasks.total || 1; return <div className="status-row" key={status}><span>{statusLabel(status)}</span><div><i className={status} style={{width: `${count / total * 100}%`}} /></div><b>{count}</b></div>; })}</article><article className="card recent-activity"><div className="section-title"><div><p className="eyebrow">RECENT RUNS</p><h2>近期研究活动</h2></div></div>{dashboard?.recent_tasks.map(item => <button key={item.id} onClick={() => openTask(item.id)}><span className={`status ${item.status}`}>{statusLabel(item.status)}</span><b>{item.experiment_name}</b><small>{formatTime(item.queued_at)}</small></button>)}{!dashboard?.recent_tasks.length && <div className="empty">尚无研究任务，从研究工作台开始第一次运行。</div>}</article></section>
      <section className="card platform-scope"><div><p className="eyebrow">CURRENT SCOPE</p><h2>沪深 A 股 · 日频 · 私有部署</h2></div><span>最新数据：{dashboard?.datasets.latest_name ?? "暂无"}</span><span>研究结果仅用于课程研究，不构成投资建议</span></section>
    </> : view === "research" ? <>
      <header><div><p className="eyebrow">RESEARCH WORKSPACE</p><h1>研究工作台</h1><p>固定数据版本、因子口径与检验参数，一次运行保留完整研究轨迹。</p></div><button onClick={runResearch} disabled={researchRunning || !canResearch || !selected || !!researchValidationError || (researchMode === "single" ? !selectedFactor : researchMode === "composite" ? compositeFactors.length < 2 : false)}>{!canResearch ? "只读模式" : researchRunning ? "正在运行…" : "运行研究"}</button></header>
      {researchValidationError && <div className="notice" role="alert">当前配置不能提交：{researchValidationError}</div>}
      <div className="workspace-step"><span>01</span><div><h2>配置研究</h2><p>先选研究模式与数据版本，再确认样本、分组和成本。</p></div></div>
      <div className="mode-switch" role="group" aria-label="研究模式"><button type="button" aria-pressed={researchMode === "single"} className={researchMode === "single" ? "active" : ""} onClick={() => setResearchMode("single")}>单因子检验</button><button type="button" aria-pressed={researchMode === "composite"} className={researchMode === "composite" ? "active" : ""} onClick={() => setResearchMode("composite")}>多因子组合</button><button type="button" aria-pressed={researchMode === "historical"} className={researchMode === "historical" ? "active" : ""} onClick={() => setResearchMode("historical")}>沪深300历史研究</button></div>
      {researchMode !== "single" && !financialSingle && <section className="sample-config card rolling-config">
        <div><label htmlFor="weighting">组合权重</label><select id="weighting" value={weighting} onChange={e => {
            const method = e.target.value as Weighting;
            if (method === "rolling_screen") {
              setScreening(true); setHistoricalSplitEnabled(true); setTrainingWindow(v=>Math.max(60,v || 60));
            }
            (researchMode === "historical" ? setHistoricalMethod : setCompositeMethod)(method);
          }}>
          {Object.entries(weightingNames).filter(([id])=>id !== "rolling_screen" || custom).map(([id,label]) => <option key={id} value={id}>{label}</option>)}</select></div>
        {rolling && <><div><label htmlFor="train-window">训练窗口（市场日）</label><input id="train-window" type="number" min={dynamicScreen ? 60 : 20} max={researchMode === "historical" ? (historicalSplitEnabled && !multiYear ? 116 : 240) : 252} value={trainingWindow || ""} onChange={e => setTrainingWindow(Number(e.target.value))} /></div>
          <div><label htmlFor="refit-step">权重更新间隔（市场日）</label><input id="refit-step" type="number" min={1} max={60} value={rebalanceInterval || ""} onChange={e => setRebalanceInterval(Number(e.target.value))} /></div>
          <small>{dynamicScreen ? "每段用训练期 Rank IC 重新筛选，按符号定向等权。无入选项时采用原方向全量等权。" : weighting === "rolling_ic" ? "按日均 IC 加权。" : "ICIR 为训练期日均 IC 除以日 IC 总体标准差，零波动因子不参与。"}绝对权重之和为 1。{dynamicScreen ? "单项至少有效 60 日且覆盖 80%。" : "共同有效日期至少占 80%。"}</small></>}
        {weighting === "optimized" && <div className="optimization-fields">
          <div><label htmlFor="max-weight">单因子绝对上限（%）</label><input id="max-weight" type="number" min={1} max={100} step="any" value={capPercent || ""} onChange={e => setCapPercent(Number(e.target.value))}/></div>
          <div><label htmlFor="correlation-penalty">相关性惩罚（0～10）</label><input id="correlation-penalty" type="number" min={0} max={10} step="0.1" value={Number.isNaN(correlationPenalty) ? "" : correlationPenalty} onChange={e => setCorrelationPenalty(e.target.valueAsNumber)}/></div>
          <div><label htmlFor="turnover-penalty">权重调整惩罚（0～10）</label><input id="turnover-penalty" type="number" min={0} max={10} step="0.1" value={Number.isNaN(turnoverPenalty) ? "" : turnoverPenalty} onChange={e => setTurnoverPenalty(e.target.valueAsNumber)}/></div>
          <div><label htmlFor="holding-penalty">持仓换手惩罚（0～10）</label><input id="holding-penalty" type="number" min={0} max={10} step="0.1" value={Number.isNaN(holdingPenalty) ? "" : holdingPenalty} onChange={e => setHoldingPenalty(e.target.valueAsNumber)}/></div>
          <small>设为 0 关闭对应惩罚。持仓惩罚依据训练期单因子双边换手估计，不能保证样本外换手下降。</small>
        </div>}
      </section>}
      {researchMode === "historical" ? <><section className="config card"><div><label htmlFor="historical-dataset">历史数据包</label><select id="historical-dataset" value={selected?.id ?? ""} onChange={event => { setSelectedDataset(event.target.value); setHistoricalNeutralization("none"); setSimulateTrades(false); setEnhance(false); }}>{eligibleDatasets.map(item => <option key={item.id} value={item.id}>{item.name} · {item.version}</option>)}</select></div>
        <div><label htmlFor="historical-neutralization">{financialSingle ? "单因子中性化" : "组合得分中性化"}</label>
          <select id="historical-neutralization" disabled={!selected?.quality_report.historical_exposures}
            value={selected?.quality_report.historical_exposures ? historicalNeutralization : "none"}
            onChange={event => setHistoricalNeutralization(event.target.value as Neutralization)}>
            {Object.entries(controlNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          {!selected?.quality_report.historical_exposures && <small>请选择含行业市值的历史包。</small>}
        </div>{financial ? <div><label htmlFor="historical-factors">历史因子方案</label>
          <select id="historical-factors" value={historicalFactorSet} onChange={e=>setFinancialChoice(e.target.value)}>
            <option value="custom">八因子自由组合</option>
            <option value="price">量价四因子</option><option value="fundamental">基本面四因子</option>
            <option value="pe">静态市盈率 PE</option><option value="pb">市净率 PB</option>
            <option value="roe">净资产收益率 ROE</option><option value="netprofit_yoy">归母净利润同比增长率</option>
          </select></div> : <div><label>因子组合</label><strong>动量20日 · 反转5日 · 波动率20日 · 换手率20日</strong></div>}{multiYear ? <>
          <div><label htmlFor="first-year">起始年</label><select id="first-year" value={firstYear} onChange={e => setFirstYear(Number(e.target.value))}>{years.map(y => <option disabled={y > lastYear} key={y}>{y}</option>)}</select></div>
          <div><label htmlFor="last-year">结束年</label><select id="last-year" value={lastYear} onChange={e => setLastYear(Number(e.target.value))}>{years.map(y => <option disabled={y < firstYear} key={y}>{y}</option>)}</select></div>
          {canSplit && (dynamicScreen || historicalSplitEnabled) && <div><label htmlFor="split-year">验证起始年</label><select id="split-year" value={splitYear} onChange={e => setValidationYear(Number(e.target.value))}>{years.filter(y => y > firstYear && y <= lastYear).map(y => <option key={y}>{y}</option>)}</select></div>}
        </> : <div><label>研究期间</label><strong>2024 年按日历史成分</strong></div>}<div><label htmlFor="groups">分组数量</label><input id="groups" type="number" min="2" max="10" value={groups} onChange={event => setGroups(Number(event.target.value))} /></div><div><label htmlFor="historical-split">{rolling ? "固定样本外起点" : "研究期／验证期 IC"}</label><input id="historical-split" type="checkbox" disabled={dynamicScreen || !canSplit} checked={canSplit && (dynamicScreen || historicalSplitEnabled)} onChange={event => {setHistoricalSplitEnabled(event.target.checked); if (!event.target.checked) setScreening(false);}} /><small>{multiYear ? (!canSplit ? "跨年研究可设置验证起点。" : rolling ? "勾选后从验证年首个交易日开始样本外评估，否则训练并隔离 1 日后开始。" : "按验证年切分 IC，隔离前一信号日，账户仍覆盖整个研究期。") : rolling ? "勾选后从 2024-07-01 开始，否则满训练窗并隔离 1 日后开始。仅汇总样本外表现。" : "可选：固定从 2024-07-01 开始验证，隔离此前最近一个信号日；不改变全年分组和多空结果。"}</small></div></section>
      {custom && <section className="card mix-panel">
        <div className="section-title"><div><p className="eyebrow">FACTOR SELECTION</p>
          <h2>自选因子 · {chosen.length} / 8</h2></div>
          <div className="mix-actions">{Object.entries({"全选":mixedKeys,"仅量价":mixedKeys.slice(0,4),"仅基本面":mixedKeys.slice(4),"清空":[]}).map(([label, keys]) =>
            <button key={label} type="button" className="secondary" onClick={()=>setChosen(keys)}>{label}</button>)}</div>
        </div>
        <div className="mix-grid">{["量价","基本面"].map((name, i)=><fieldset key={name}><legend>{name}</legend>
          {mixedKeys.slice(i*4,i*4+4).map(k=>{
            const active=chosen.includes(k), inverse=reversed.includes(k);
            return <div className={active ? "mix-item selected" : "mix-item"} key={k}>
              <label><input type="checkbox" checked={active} onChange={()=>setChosen(active ? chosen.filter(id=>id!==k) : [...chosen,k])}/>{mixedNames[k]}</label>
              <button type="button" aria-label={mixedNames[k]+"反向"} aria-pressed={inverse} disabled={!active}
                onClick={()=>setReversed(inverse ? reversed.filter(id=>id!==k) : [...reversed,k])}>{inverse ? "− 反向" : "+ 正向"}</button>
            </div>;
          })}</fieldset>)}</div>
        <p>{!chosen.length ? "请至少选择一个因子。" : financialSingle ? "单项检验，保留上方选定的方向。" :
          dynamicScreen ? "每段独立筛选，权重相对当前输入方向。" : rolling ? "滚动权重基于选定方向训练，负权重会再次反转信号。" : "等权组合，每项权重 " + (100/chosen.length).toFixed(2) + "%。"}
          正向沿用因子定义，反向取相反数。仅使用所选因子均有效的样本。</p>
      </section>}
      {custom && researchMode === "historical" && <section className="mix-panel filter-settings">
        <label><input id="screening" type="checkbox" disabled={dynamicScreen || !canSplit || chosen.length < 2}
          checked={(dynamicScreen || screening) && canSplit && chosen.length >= 2} onChange={e=>{
            setScreening(e.target.checked);
            if (e.target.checked) setHistoricalSplitEnabled(true);
          }}/> 智能因子筛选与边际贡献</label>
        <p>{dynamicScreen ? "请选择至少两个年份。每个窗口的入选项直接参与回测，固定候选仅作对照。切换组合权重可退出动态筛选。" :
          "选择至少两个因子和两个年份。启用后按上方验证起始年切分，训练期确定候选，验证期逐项剔除。原回测保持不变。"}</p>
        {(dynamicScreen || screening) && canSplit && chosen.length >= 2 && <div className="filter-limits">
          <label>训练期 |平均 Rank IC| 下限<input type="number" min="0" max="1" step="0.001" value={minIC} onChange={e=>setMinIC(e.target.value)}/></label>
          <label>日均绝对秩相关上限<input type="number" min="0.001" max="1" step="0.001" value={maxCorr} onChange={e=>setMaxCorr(e.target.value)}/></label>
        </div>}
      </section>}
      {financial && historicalFactorSet !== "price" && (!custom || mixedKeys.slice(4).some(k=>chosen.includes(k))) && <div className="notice">
        <strong>{financial.symbols} 只股票 · {financial.reports.toLocaleString()} 条公告记录</strong>
        <p>{financial.notice}</p>{custom ? null : financialSingle ? "单因子保留原方向，做多高分组时 PE、PB 选取高估值。"
          : "组合采用低 PE、低 PB、高 ROE、高盈利增长四个方向，滚动训练可改变权重符号。"}</div>}
      <section className="card portfolio-risk">
        <div className="section-title"><h2>次日开盘交易回测</h2>
          <label><input type="checkbox" id="simulate-trades" disabled={!selected?.quality_report.historical_exposures}
            checked={simulateTrades && !!selected?.quality_report.historical_exposures} onChange={e => setSimulateTrades(e.target.checked)} /> 启用交易模拟</label>
        </div>
        <p>{selected?.quality_report.historical_exposures
          ? "独立做多账户，收盘选股，次日开盘先卖后买。滚动策略仅模拟样本外，非滚动策略模拟所选期间。"
          : "请选择含行业市值的增强包，以还原未复权价格。"}</p>
        {simulateTrades && selected?.quality_report.historical_exposures && <>
          <div className="config">{executionFields.map(([key, label, min, max]) => <div key={key}>
            <label htmlFor={"trade-" + key}>{label}</label>
            <input id={"trade-" + key} type="number" min={min} max={max} value={Number.isNaN(execution[key]) ? "" : execution[key]}
              onChange={e => setExecution({...execution, [key]: e.target.valueAsNumber})} />
          </div>)}</div>
          <p><label><input type="checkbox" id="index-enhance" disabled={!selected.quality_report.benchmark}
            checked={enhance && !!selected.quality_report.benchmark} onChange={e => setEnhance(e.target.checked)} /> 沪深300指数增强与持仓约束</label>
            {!selected.quality_report.benchmark && <small> 请先选择含指数点位的指数增强包。</small>}</p>
          {enhance && selected.quality_report.benchmark && <>
            <div className="config">
              <div><label htmlFor="stock-cap">个股上限（%）</label><input id="stock-cap" type="number" min="0.01" max="100" step="any"
                value={Number.isNaN(stockCap) ? "" : stockCap} onChange={e => setStockCap(e.target.valueAsNumber)} /></div>
              <div><label htmlFor="industry-band">行业偏离（±百分点）</label><input id="industry-band" type="number" min="0" max="100" step="any"
                value={Number.isNaN(industryBand) ? "" : industryBand} onChange={e => setIndustryBand(e.target.valueAsNumber)} /></div>
            </div>
            <p>收益基准为沪深300价格指数。行业参照为{selected.quality_report.benchmark.industry_basis}。无法分配的余额留在现金，收盘实际权重可能越界。</p>
            {execution.top_n * stockCap < 100 && <small>受持股数与个股上限约束，最多可配置 {(execution.top_n * stockCap).toFixed(2)}% 的资金。</small>}
          </>}
          <small>1 bps = 0.01%。非零佣金每笔最低 5 元，费率为模拟假设。缺少未复权价格的股票不进入交易账户。</small>
        </>}
      </section>
      {selected?.quality_report.historical_exposures && <HistoricalCoverage data={selected.quality_report.historical_exposures} />}
      <div className="notice">{rolling ? "按信号日成分滚动训练，次日调出仍核算有效收益" : financialSingle ? "单因子检验" : "固定等权"}、原始数据包价格、MAD 去极值、Z-score 与单边 10 bps 成本假设。结果只是条件研究检验，不代表实际可成交回测。{!selected && " 尚无已发布历史包，请先到数据集页面注册并发布。"}</div></> : <>
      <section className="price-basis card"><label htmlFor="price-basis">价格口径</label><select id="price-basis" value={priceBasis} onChange={event => setPriceBasis(event.target.value as "source_close" | "factor_adjusted")}><option value="source_close">使用导入的 close</option><option value="factor_adjusted">close × adj_factor</option></select><small>若导入价格已经复权，请使用原始导入价格；选择因子调整时，每行必须有正数 adj_factor。</small></section>
      <section className="config card"><div><label htmlFor="dataset">数据版本</label><select id="dataset" value={selected?.id ?? ""} onChange={event => setSelectedDataset(event.target.value)}>{eligibleDatasets.map(item => <option key={item.id} value={item.id}>{item.name} · {item.version}</option>)}</select></div><div><label htmlFor="factor">研究因子</label>{researchMode === "single" ? <select id="factor" value={selectedFactor?.id ?? ""} onChange={event => { const next = factors.find(item => item.id === event.target.value); setSelectedFactorKey(event.target.value); if (next?.default_lookback) setLookback(next.default_lookback); }}>{factors.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select> : <strong>{compositeFactors.length} 个因子 · {weightingNames[weighting]}</strong>}</div><div><label htmlFor="lookback">回看窗口</label>{researchMode === "single" ? selectedFactor?.default_lookback !== null ? <input id="lookback" type="number" min="2" max="120" value={lookback} onChange={event => setLookback(Number(event.target.value))} /> : <strong>当日截面</strong> : <strong>使用各因子默认窗口</strong>}</div><div><label htmlFor="groups">分组数量</label><input id="groups" type="number" min="2" max="10" value={groups} onChange={event => setGroups(Number(event.target.value))} /><small>t 日因子 → t+1 收益</small></div></section>
      {selectedWeekendDatasetAlert(selected) && <div className="notice" role="alert">当前选择的数据版本 {selected.name}（{selected.dataset_key} · {selected.version}）含 {selected.quality_report.weekend_date_count} 个周末日期、{selected.quality_report.weekend_row_count} 行行情。请先核对源文件；这不是完整交易所日历校验，系统不会自动删行或禁止运行。</div>}
      {researchMode === "single" && selectedFactor && ["pe","pb","roe","netprofit_yoy"].includes(selectedFactor.id) &&
        <div className="notice">CSV 按交易日读取数值，请确保财报在当时已经披露，ROE 与增速按百分数填写。
          {financialDataset && <button type="button" className="secondary" onClick={() => {
            setSelectedDataset(financialDataset.id); setResearchMode("historical"); setFinancialChoice(selectedFactor.id);
            setSimulateTrades(false); setHistoricalNeutralization("none"); setEnhance(false);
          }}>使用沪深300公告日财报</button>}</div>}
      {importedCsvProvenanceNotice(selected) && <div className="notice" role="note">{importedCsvProvenanceNotice(selected)}</div>}
      {isKnownSyntheticDemo(selected) && <div className="notice" role="note">当前内置演示版本按工作日生成，并非真实沪深交易日历；只读复核发现其含公告休市日行情。此数据与研究收益仅用于软件功能验收，不可作为真实市场证据。</div>}
      {selected && calendarDatasetAlerts([selected]).length > 0 && <div className="notice" role="alert">当前数据版本的公告休市核对：{(selected.quality_report.announced_weekday_closure_row_count ?? 0) > 0 ? `${selected.quality_report.announced_weekday_closure_date_count} 个公告休市工作日、${selected.quality_report.announced_weekday_closure_row_count} 行行情（${selected.quality_report.announced_weekday_closure_dates?.join("、") || "日期见质量报告"}）` : "未发现已覆盖年份内的公告休市工作日行情"}。{(selected.quality_report.calendar_uncovered_years?.length ?? 0) > 0 && `${selected.quality_report.calendar_uncovered_years?.join("、")} 年未覆盖。`}仅作人工复核，不自动删行或证明其他日期均为交易日。</div>}
      <section className="sample-config card"><div><label htmlFor="sample-start">因子起始日</label><input id="sample-start" type="date" min={selected?.start_date ?? undefined} max={sampleEnd || selected?.end_date || undefined} value={sampleStart} onChange={event => setSampleStart(event.target.value)} /></div><div><label htmlFor="sample-end">因子结束日</label><input id="sample-end" type="date" min={sampleStart || selected?.start_date || undefined} max={selected?.end_date ?? undefined} value={sampleEnd} onChange={event => setSampleEnd(event.target.value)} /></div><div><label htmlFor="sample-symbols">证券样本（可选）</label><input id="sample-symbols" value={sampleSymbols} onChange={event => setSampleSymbols(event.target.value)} placeholder="留空表示全部；多个代码用逗号分隔" /></div><small>因子计算会读取起始日前所需历史，但结果只保留所选日期。</small></section>
      <section className="sample-config card rolling-date"><div><label htmlFor="validation-start">{rolling ? "首个样本外信号日（可选）" : "验证期起始日（可选）"}</label><input id="validation-start" type="date" min={sampleStart || selected?.start_date || undefined} max={sampleEnd || selected?.end_date || undefined} value={validationStart} onChange={event => setValidationStart(event.target.value)} /></div><small>{rolling ? "留空时，首个共同信号起满训练窗口并隔离 1 日后开始。填写后从指定日期或下一市场日开始，历史不足时停止。仅汇总样本外结果。" : "填写后按信号日期切分研究期与验证期，并隔离边界前最后一个信号日，防止其下一日收益跨入验证期。请在运行前确定日期；事后调整不构成真正的前瞻样本外验证。"}</small></section>
      {researchMode === "composite" && <section className="factor-picker card"><div><strong>选择成分因子</strong><small>选择 2～8 个，分别进行截面预处理后取共同样本。</small></div>{factors.map(item => <label key={item.id}><input type="checkbox" checked={compositeFactors.includes(item.id)} onChange={() => toggleCompositeFactor(item.id)} /><span>{item.name}</span><small>{item.default_lookback ? `${item.default_lookback}日` : "当日"}</small></label>)}</section>}
      <section className="price-basis card">
        <label htmlFor="neutralization">风险暴露控制</label>
        <select id="neutralization" value={neutralization} onChange={event => setNeutralization(event.target.value as Neutralization)}>
          {Object.entries(controlNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <small>{neutralization === "none" ? "可按信号日控制行业与总市值的影响。" :
          (researchMode === "composite" ? "对组合得分" : "对单因子得分") + "逐日回归，使用残差检验。行业取当日分类，市值取正数的自然对数，缺失时停止运行。"}
          {" "}<a href="/neutralization-demo.csv" download>下载合成样本 CSV</a>
        </small>
      </section>
      <section className="preprocess card"><strong>截面预处理</strong><label><input type="checkbox" checked={winsorize} onChange={event => setWinsorize(event.target.checked)} /> MAD 3倍去极值</label><label><input type="checkbox" checked={standardize} onChange={event => setStandardize(event.target.checked)} /> Z-score标准化</label><label className="cost-input">单边成本 <input type="number" min="0" max="100" step="1" value={transactionCostBps} onChange={event => setTransactionCostBps(Number(event.target.value))} /> bps</label><small>按多空两边实际成员换手扣减固定成本。</small></section></>}
      {rawTask && !task && <div className="notice" role="status">研究配置已改变，工作台已隐藏旧任务的指标与图表。旧结果仍可在任务中心按 Run ID 查看；请重新运行当前配置。</div>}
      {task?.id && task.id !== "local-error" && <div className="result-provenance" role="status"><span>当前结果绑定 Run <code>{task.id.slice(0, 8)}</code> · 数据版本 {task.dataset_version ?? "处理中"} · {statusLabel(task.status)}</span><button type="button" className="secondary" onClick={() => openTask(task.id)}>查看任务详情</button></div>}
      {task?.result?.execution && <ExecutionPanel data={task.result.execution} runId={task.id} />}
      {task?.result?.portfolio_risk && <RiskPanel key={"risk-" + task.id} runId={task.id} risk={task.result.portfolio_risk} rolling={!!task.result.walk_forward} />}
      {task?.result?.walk_forward && <RollingPanel runId={task.id} plan={task.result.walk_forward} net={task.result.long_short_net_total_return} factorName={factorName} />}
      <section className="metrics"><article className="card"><label>有效观测</label><b>{task?.result?.coverage ?? "—"}</b><small>股票 × 交易日</small></article><article className="card"><label>IC 均值</label><b>{number(task?.result?.ic_mean)}</b><small>Pearson 相关</small></article><article className="card"><label>Rank IC</label><b>{number(task?.result?.rank_ic_mean)}</b><small>Spearman 相关</small></article><article className="card"><label>ICIR</label><b>{number(task?.result?.icir)}</b><small>未年化</small></article><article className="card"><label>IC为正比例</label><b>{number(task?.result?.ic_positive_ratio, true)}</b><small>方向稳定性</small></article><article className="card"><label>毛多空累计收益</label><b>{number(task?.result?.long_short_total_return, true)}</b><small>{longShortGroupLabel(groups)}</small></article><article className="card"><label>成本后多空收益</label><b>{number(task?.result?.long_short_net_total_return, true)}</b><small>单边 {task?.result?.transaction_cost_bps ?? transactionCostBps} bps</small></article><article className="card"><label>多空双边换手</label><b>{number(task?.result?.long_short_turnover, true)}</b><small>包含首次建仓</small></article></section>
      <section className="card result"><div className="section-title"><div><p className="eyebrow">QUANTILE RETURN</p><h2>分组平均下一日收益</h2></div><span className={`status ${task?.status ?? "idle"}`}>{task?.status === "success" ? "计算完成" : task?.status === "failed" ? "运行失败" : task?.status === "cancelled" ? "已取消" : task ? `${task.progress ?? 0}%` : "等待运行"}</span></div>{task?.error_summary && <p className="error">{task.error_summary}</p>}{task?.result?.group_returns.length ? <div className="bars">{task.result.group_returns.map(item => <div className="bar-row" key={item.group}><span>Q{item.group}</span><div><i style={{width: `${Math.min(100, Math.abs(item.mean_return) * 4000 + 8)}%`}} /></div><strong>{number(item.mean_return, true)}</strong></div>)}</div> : <div className="empty">{task?.result ? "本次没有可计算的分组收益；空值不代表零收益。" : "尚无当前配置的分组结果；未计算不代表零收益。"}</div>}</section>
      <div className="workspace-step results-step"><span>02</span><div><h2>图表与诊断</h2><p>先看关键指标与分组收益，再结合时间序列和限制解释结果。</p></div></div>
      {(task?.result?.group_skipped_constant_factor_days ?? 0) > 0 && <div className="notice">有 {task!.result!.group_skipped_constant_factor_days} 个交易日全截面因子同值：IC 不可计算，分组与多空收益未生成；图表仅展示其余可分组日期。</div>}
      {(task?.result?.group_skipped_insufficient_sample_days ?? 0) > 0 && <div className="notice">有 {task!.result!.group_skipped_insufficient_sample_days} 个交易日有效证券数少于分组数：未生成分组与多空收益，IC 可计算时仍保留。</div>}
      {task?.result?.time_split && <section className="card comparison-table"><h2>研究期／验证期 IC 诊断</h2><p>验证期从 {task.result.time_split.validation_start_date} 开始；边界前 {task.result.time_split.embargo_signal_date} 的信号已隔离。全区间指标仍单独保留；这里只比较 IC，不是可交易收益或前瞻有效性证明。</p><div className="preview-scroll"><table><thead><tr><th>阶段</th><th>日期</th><th>观测</th><th>有效 IC 日</th><th>IC 均值</th><th>Rank IC</th><th>ICIR</th><th>IC 为正</th></tr></thead><tbody>{([ ["研究期", task.result.time_split.research], ["验证期", task.result.time_split.validation] ] as const).map(([label, item]) => <tr key={label}><td>{label}</td><td>{item.start_date} 至 {item.end_date}</td><td>{item.observation_count}</td><td>{item.valid_ic_dates}</td><td>{number(item.ic_mean)}</td><td>{number(item.rank_ic_mean)}</td><td>{number(item.icir)}</td><td>{number(item.ic_positive_ratio, true)}</td></tr>)}</tbody></table></div></section>}
      {!!task?.result?.daily_coverage?.length && <DailyCoverageTable key={task.id} runId={task.id} rows={task.result.daily_coverage} candidateCoverage={task.result.candidate_coverage} coverage={task.result.coverage} coverageRatio={task.result.coverage_ratio} zeroObservationDays={task.result.zero_observation_days} />}
      {task?.result && <SavedSeriesCharts runId={task.id} result={task.result} onDownloadLongShort={downloadLongShort} onDownloadGroupNav={downloadGroupNav} />}
      {task?.result?.composite && <section className="card composite-result"><div className="section-title"><div><p className="eyebrow">COMPOSITE DIAGNOSTICS</p><h2>多因子合成诊断</h2></div><strong>共同样本 {task.result.composite.common_coverage}</strong></div><div className="weight-list">{Object.entries(task.result.composite.weights).map(([key, value]) => <span key={key}><b>{factorName(key)}</b>{number(value, true)}<small>原始覆盖 {task.result!.composite!.component_coverage[key]}</small></span>)}</div><ComponentIcTable rows={task.result.composite.component_ic} factorName={factorName} /><h3>因子相关矩阵</h3><div className="correlation-table">{task.result.composite.correlation_matrix.map(item => <span key={`${item.left}-${item.right}`}><b>{factorName(item.left)} × {factorName(item.right)}</b>{number(item.correlation)}</span>)}</div></section>}
      {task?.result?.composite?.screening && <ScreeningPanel dynamic={task.result.walk_forward?.weighting==="rolling_screen"} data={task.result.composite.screening} apply={data=>{
        setChosen(data.selected); setReversed(data.inverted); setHistoricalMethod("equal"); setScreening(false);
      }}/>}
      {task?.result && <AnnualPanel result={task.result} />}
      {task?.result?.historical_exposures && <HistoricalCoverage data={task.result.historical_exposures} />}
      {task?.result?.neutralization && <ExposurePanel data={task.result.neutralization} />}
      {task?.result?.historical_audit && <section className="card historical-audit"><div className="section-title"><div><p className="eyebrow">HISTORICAL AUDIT</p><h2>历史股票池与标签审计</h2></div><strong>沪深300</strong></div><p>以下审计覆盖所选期间，逐日按历史成分及交易状态筛选；下一日收益缺失不填零、不跳至复牌日。以下是研究样本检验，并非真实可成交收益。</p><div className="preview-scroll"><table><thead><tr><th>因子</th><th>候选</th><th>有效信号</th><th>有效收益</th><th>窗口或财务值无效</th><th>次日不可用</th></tr></thead><tbody>{Object.entries(task.result.historical_audit).map(([key, item]) => <tr key={key}><td>{factorName(key)}</td><td>{item.totals.candidate_count ?? 0}</td><td>{item.totals.factor_signal ?? 0}</td><td>{item.totals.valid_return ?? 0}</td><td>{(item.totals.invalid_contiguous_window ?? 0) + (item.totals.financial_unavailable ?? 0)}</td><td>{item.unlabeled_signals.length}</td></tr>)}</tbody></table></div><div className="task-actions"><button onClick={() => downloadHistoricalAudit("daily")}>下载逐日审计 CSV</button><button onClick={() => downloadHistoricalAudit("unlabeled")}>下载无标签信号 CSV</button></div><small>完整逐日计数及无标签信号的证券、日期、因子值和原因也保存在任务结果与复现包中。</small></section>}
    </> : view === "factors" ? <>
      <header><div><p className="eyebrow">FACTOR CATALOG</p><h1>因子库</h1><p>共 {factors.length} 个内置因子，列出公式、字段依赖和默认窗口，研究任务会固定因子版本。</p></div></header>
      <section className="factor-grid">{factors.map(item => <article className={`card factor-card ${selectedFactor?.id === item.id ? "selected" : ""}`} key={item.id} onClick={() => { setSelectedFactorKey(item.id); if (item.default_lookback) setLookback(item.default_lookback); }}><div className="section-title"><span className="factor-category">{item.category}</span><small>v{item.version}</small></div><h2>{item.name}</h2><p>{item.description}</p><code>{item.formula}</code><div><label>所需字段</label><span>{item.required_columns.join(" · ")}</span></div><button onClick={() => { setResearchMode("single"); setView("research"); }}>用于研究</button></article>)}</section>
    </> : view === "datasets" ? <>
      <header><div><p className="eyebrow">DATA GOVERNANCE</p><h1>数据集</h1><p>导入日行情 CSV 或 Parquet，或注册封存的历史数据包，核验后发布为研究输入。</p></div></header>
      {(weekendDatasetAlerts(datasets).length > 0 || calendarDatasetAlerts(datasets).length > 0 || datasets.some(isKnownSyntheticDemo)) &&
        <section className="dataset-alerts" aria-label="数据版本日期提醒">
          <h2>需要核对的日期</h2>
          {weekendDatasetAlerts(datasets).map(item =>
            <p className="notice" key={`weekend-${item.id}`}>
              {item.name}（{item.dataset_key} · {item.version}）含 {item.quality_report.weekend_date_count} 个周末日期、{item.quality_report.weekend_row_count} 行行情。请核对源文件；这不是完整交易所日历校验，也未自动删行。
            </p>) }
          {calendarDatasetAlerts(datasets).map(item => <p className="notice" key={`closure-${item.id}`}>{item.name}（{item.dataset_key} · {item.version}）公告休市核对：{(item.quality_report.announced_weekday_closure_row_count ?? 0) > 0 && `${item.quality_report.announced_weekday_closure_date_count} 个休市工作日、${item.quality_report.announced_weekday_closure_row_count} 行行情；`}{(item.quality_report.calendar_uncovered_years?.length ?? 0) > 0 && `${item.quality_report.calendar_uncovered_years?.join("、")} 年未覆盖；`}请人工核对。版本 {item.quality_report.announced_closure_calendar_version ?? "未知"}；此项不是完整开市日认证。</p>)}
          {datasets.filter(isKnownSyntheticDemo).map(item => <p className="notice" key={`demo-calendar-${item.id}`}>{item.name}（{item.dataset_key} · {item.version}）是内置合成演示数据：按工作日生成而非真实沪深交易日历。只读复核发现 11 个公告休市工作日、220 行行情；仅用于软件功能验收，不作为真实市场研究证据。</p>)}
        </section>}
      {datasets.some(item => importedCsvProvenanceNotice(item) !== null) && <div className="notice" role="note">普通行情数据版本的质量检查不认证来源真实性、使用授权或完整交易日历；发布前请核对原始来源和交易所记录。</div>}
      {calendarPreviewDetails && <div className="notice" role="alert">导入前日历核对：{calendarPreviewDetails}</div>}
      {isAdmin && uploadIssues.length > 0 && <section className="csv-issues" role="alert">
        <h2>行情检查未通过</h2>
        <p>请修正后重新选择文件。{uploadIssues.length === 20 && "本次仅列出前 20 个问题。"}</p>
        <ul>{uploadIssues.map((issue, index) => <li key={index}>{issue}</li>)}</ul>
      </section>}
      {isAdmin ? <><form className="card upload adapted-upload" onSubmit={uploadDataset}><div><label htmlFor="dataset_key">数据集标识</label><input id="dataset_key" name="dataset_key" required pattern="[a-z][a-z0-9_]{2,49}" placeholder="例如 csi300_daily" /></div><div><label htmlFor="name">显示名称</label><input id="name" name="name" required maxLength={200} placeholder="例如 沪深300日行情" /></div><div><label htmlFor="file">CSV / Parquet 文件</label><input id="file" name="file" type="file" accept=".csv,.parquet,text/csv,application/vnd.apache.parquet" required disabled={loading} onChange={e => { setIsParquet(e.target.files?.[0]?.name.toLowerCase().endsWith(".parquet") ?? false); setUploadIssues([]); if (adapterPreviewAttempted) setAdapterPreviewInvalidated(true); setAdapterPreview(null); }} /></div><label className="adapter-toggle"><input name="normalize_cn_csv" type="checkbox" disabled={isParquet} value="true" /> CSV 字段适配</label><button type="button" className="secondary" onClick={previewAdapter} disabled={loading || isParquet}>适配预览</button><button disabled={loading}>{loading ? "处理中…" : "导入并检查"}</button></form>{adapterPreview && <section className="card adapter-preview"><div className="section-title"><div><p className="eyebrow">CN CSV ADAPTER</p><h2>标准化预览</h2></div><span>{adapterPreview.report.converted_rows} 行 · {adapterPreview.report.source_encoding}</span></div><p>预览原文件 SHA-256：{adapterPreview.source_sha256}</p><div className="mapping-list">{Object.entries(adapterPreview.report.column_mapping).map(([source, target]) => <span key={source}><b>{source}</b> → {target}</span>)}</div>{adapterPreview.report.dropped_columns.length > 0 && <p>未导入字段：{adapterPreview.report.dropped_columns.join("、")}</p>}<div className="preview-scroll"><table><thead><tr>{Object.keys(adapterPreview.preview[0] ?? {}).map(column => <th key={column}>{column}</th>)}</tr></thead><tbody>{adapterPreview.preview.map((row, index) => <tr key={index}>{Object.keys(row).map(column => <td key={column}>{row[column]}</td>)}</tr>)}</tbody></table></div><ul>{adapterPreview.report.warnings.map(item => <li key={item}>{item}</li>)}</ul></section>}</> : <div className="notice">当前角色可以查看数据版本，但只有管理员可以导入和发布。</div>}
      {isAdmin && <form className="card bundle-registration" onSubmit={registerHistoricalBundle}><div><p className="eyebrow">SEALED HISTORICAL BUNDLE</p><h2>注册本机历史数据包</h2><small>先将私有包放在 DATA_ROOT 同级的 real/bundles 目录；输入包 ID 注册草稿，核对后再发布。</small></div><label htmlFor="bundle-id">包 ID<input id="bundle-id" value={bundleId} onChange={event => setBundleId(event.target.value)} placeholder="hs300_2024_…" pattern="hs300_(2024|2020_2025)_[0-9a-f]{16}" required /></label><button disabled={loading}>{loading ? "校验中…" : "注册历史包"}</button></form>}
      {isAdmin && <p className="notice">CSV 和 Parquet 导入后保留源文件，另存标准行情快照。Parquet 请使用标准字段 trade_date、symbol、close，证券代码须为字符串。</p>}
      <section className="card task-filters"><label>检索数据集<input type="search" placeholder="名称、标识或版本" value={datasetQuery} onChange={e => setDatasetQuery(e.target.value)} /></label>
        <label>发布状态<select value={datasetStatus} onChange={e => setDatasetStatus(e.target.value)}><option value="all">全部状态</option><option value="published">已发布</option><option value="draft">草稿</option></select></label>
        <span role="status">显示 {filteredDatasets.length}/{datasets.length} 个版本</span></section>
      <section className="dataset-list">{!filteredDatasets.length && <div className="card empty">{datasets.length ? "没有匹配的版本，请调整名称或发布状态。" : "暂无数据版本。"}</div>}{filteredDatasets.map(item => <article className="card dataset" key={item.id}><div className="section-title"><div><p className="eyebrow">{item.dataset_key}</p><h2>{item.name}</h2></div><span className={`status ${item.status === "published" ? "success" : "idle"}`}>{item.status === "published" ? "已发布" : "草稿"}</span></div><div className="dataset-stats"><span><b>{item.row_count}</b> 行</span><span><b>{item.symbol_count}</b> 只证券</span><span><b>{item.start_date ?? "—"}</b> 起始</span><span><b>{item.end_date ?? "—"}</b> 结束</span></div><div className="quality-summary">{isHistoricalDataset(item) ? <><span><b>{item.quality_report.verified_files ?? "—"}</b>已校验文件</span><span><b>{item.quality_report.member_trading_days ?? "—"}</b>历史成员日</span><span><b>整包摘要</b>非逐字段质量检查</span></> : <><span><b>{item.quality_report.columns?.length ?? 3}</b>字段</span><span><b>{Object.values(item.quality_report.missing_counts ?? {}).reduce((sum, value) => sum + value, 0)}</b>缺失单元格</span><span><b>{item.quality_report.valid === false ? "异常" : "通过"}</b>质量检查</span><span><b>{item.quality_report.internal_calendar_gap_count ?? "—"}</b>活跃期缺日</span></>}</div>{!isHistoricalDataset(item) && (item.quality_report.internal_calendar_gap_count ?? 0) > 0 && <p className="notice">推断日历中有 {item.quality_report.symbols_with_internal_calendar_gaps} 只证券在自身首末记录之间合计缺少 {item.quality_report.internal_calendar_gap_count} 个证券日；可能涉及停牌或源数据缺行，非导入错误。</p>}<p className="checksum">{isHistoricalDataset(item) ? "清单" : "数据版本"} SHA-256 · {item.checksum}</p>
        {item.quality_report.market_exposures && <ExposureAudit audit={item.quality_report.market_exposures} />}
        {item.quality_report.adapter_report?.source_sha256 && <p className="checksum">适配前原文件 SHA-256 · {item.quality_report.adapter_report.source_sha256}</p>}
        {isAdmin && <div className="dataset-history">
          <span>创建人 <b>{item.created_by ?? (isKnownSyntheticDemo(item) ? "系统预置" : "未记录")}</b> · {formatTime(item.created_at)}</span>
          {item.status === "published" && <span>首次发布人 <b>{item.published_by ?? (isKnownSyntheticDemo(item) ? "系统预置" : "未记录")}</b> · {formatTime(item.published_at)}</span>}
        </div>}
        <div className="dataset-actions"><span>{item.source_filename} · 版本 {item.version}
        {item.quality_report.columnar && <small> · DuckDB / Parquet · {(item.quality_report.columnar.bytes/1024).toFixed(1)} KiB</small>}</span><div><button className="secondary" onClick={() => toggleDatasetPreview(item.id)} disabled={loading}>{datasetPreview?.dataset_id === item.id ? "收起详情" : isHistoricalDataset(item) ? "查看清单摘要" : "质量与预览"}</button>{isAdmin && item.status === "draft" && <button onClick={() => publishDataset(item.id)} disabled={loading}>确认发布</button>}</div></div>{datasetPreview?.dataset_id === item.id && <div className="dataset-preview">{isHistoricalDataset(item) ? <><h3>封存包清单摘要</h3><p>展示包身份与文件计数，不代表对行情字段完整率的逐项检查。</p></> : <><h3>字段完整率</h3><div className="field-quality">{(item.quality_report.columns ?? datasetPreview.columns).map(column => <span key={column}><b>{column}</b><i>{number(item.quality_report.completeness?.[column] ?? 1, true)}</i><small>缺失 {item.quality_report.missing_counts?.[column] ?? 0}</small></span>)}</div>{Object.keys(item.quality_report.numeric_summary ?? {}).length > 0 && <><h3>数值字段范围</h3><div className="numeric-quality">{Object.entries(item.quality_report.numeric_summary ?? {}).map(([column, stats]) => <span key={column}><b>{column}</b><small>最小 {number(stats.min)}</small><small>均值 {number(stats.mean)}</small><small>最大 {number(stats.max)}</small></span>)}</div></>}</>}{item.quality_report.columnar && (isAdmin || item.status==="published") && <>
          <h3>DuckDB 行情查询</h3>
          <p className="checksum">Parquet SHA-256 · {item.quality_report.columnar.sha256}</p>
          <form className="price-query" onSubmit={e=>{
            e.preventDefault();
            const params=new URLSearchParams();
            new FormData(e.currentTarget).forEach((value,key)=>{if(String(value).trim()) params.set(key,String(value).trim())});
            if ((params.get("start") || "") > (params.get("end") || "9999-12-31")) {
              setNotice("结束日期不能早于开始日期");
              return;
            }
            void toggleDatasetPreview(item.id,params);
          }}>
            <label>证券代码<input name="symbol" placeholder="留空查询全部"/></label>
            <label>起始日<input name="start" type="date"/></label>
            <label>结束日<input name="end" type="date"/></label>
            <button disabled={loading}>查询行情</button>
            <button type="button" className="secondary" disabled={loading} onClick={e=>{e.currentTarget.form?.reset();void toggleDatasetPreview(item.id,new URLSearchParams())}}>重置</button>
          </form>
          <small>按证券代码精确匹配，日期含首尾。筛选只影响下方行情，质量统计仍覆盖整个版本。</small>
        </>}
        <h3>{isHistoricalDataset(item) ? "清单项目" : `行情预览 · ${datasetPreview.preview_count} / ${datasetPreview.total_rows} 行`}</h3><div className="preview-scroll"><table><thead><tr>{datasetPreview.columns.map(column => <th key={column}>{column}</th>)}</tr></thead><tbody>{datasetPreview.rows.map((row, index) => <tr key={index}>{datasetPreview.columns.map(column => <td key={column}>{row[column] || <em>空</em>}</td>)}</tr>)}</tbody></table></div>{datasetPreview.truncated && <small>仅展示前 {datasetPreview.preview_count} 行，共 {datasetPreview.total_rows} 行。</small>}</div>}</article>)}{!datasets.length && <div className="empty card">尚无数据版本。</div>}</section>
    </> : view === "tasks" ? <>
      <header><div><p className="eyebrow">RUN REGISTRY</p><h1>任务中心</h1><p>查看任务进度、失败原因、版本绑定与不可变研究结果。运行中每 2 秒刷新，全部结束后每 30 秒刷新。</p></div><button onClick={() => loadTasks().catch(error => setNotice(String(error)))} disabled={loading}>刷新任务</button></header>
      <section className="card task-filters"><label>检索任务<input type="search" value={taskQuery} onChange={event => setTaskQuery(event.target.value)} placeholder="Run ID 或研究名称" /></label><label>任务状态<select value={taskStatusFilter} onChange={event => setTaskStatusFilter(event.target.value as TaskStatusFilter)}><option value="all">全部状态</option><option value="success">成功</option><option value="running">运行中</option><option value="pending">等待中</option><option value="failed">失败</option><option value="cancelled">已取消</option></select></label><span aria-live="polite">显示 {visibleTasks.length}/{tasks.length} 项任务</span></section>
      <section className="task-layout">
        <div className="card task-list">{visibleTasks.map(item => <button key={item.id} className={selectedTask?.id === item.id ? "selected" : ""} aria-pressed={selectedTask?.id === item.id} onClick={() => { setSelectedTaskId(item.id); revealDetail(".task-detail"); }}><span className={`status ${item.status}`}>{statusLabel(item.status)}</span><strong>{item.experiment_name ?? "研究任务"}</strong><small>{item.id.slice(0,8)} · {formatTime(item.queued_at)}</small><i><b style={{width: `${item.progress ?? 0}%`}} /></i></button>)}{!tasks.length ? <div className="empty" role="status">{listLoading ? "正在加载任务…" : "尚无研究任务。"}</div> : !visibleTasks.length && <div className="empty">没有符合检索和状态条件的任务。</div>}</div>
        <div className="card task-detail" key={selectedTask?.id}>{selectedTask ? <><div className="section-title"><div><p className="eyebrow">RUN · {selectedTask.id.slice(0, 8)}</p><h2>{selectedTask.experiment_name}</h2></div><div className="task-actions"><span className={`status ${selectedTask.status}`}>{statusLabel(selectedTask.status)}</span><button onClick={downloadReproducibilityBundle}>下载复现包</button>
          {canResearch && selectedTask.observation_parquet && <button className="secondary" title={"信号日期、证券代码、因子值和次日收益。组合另含各成分原始信号 · SHA-256 "+selectedTask.observation_parquet.sha256} onClick={()=>downloadMatrix(selectedTask)}>下载因子矩阵 · Parquet（{selectedTask.observation_parquet.rows.toLocaleString()} 行）</button>}{selectedTask.status === "success" && <button onClick={openSelectedTaskReport}>查看同 Run 报告</button>}{canResearch && (selectedTask.status === "pending" || selectedTask.status === "running") && <button onClick={() => taskAction("cancel")} disabled={loading || Boolean(selectedTask.cancellation_requested_at)}>{selectedTask.cancellation_requested_at ? "等待取消" : "取消任务"}</button>}{canResearch && (selectedTask.status === "failed" || selectedTask.status === "cancelled") && <button onClick={() => taskAction("retry")} disabled={loading}>重新运行</button>}</div></div>
          {selectedTask.error_summary && <p className="error">{selectedTask.error_summary}</p>}
          {selectedTask.result && <><div className="compact-metrics"><span><label>有效观测</label><b>{selectedTask.result.coverage}</b></span><span><label>IC均值</label><b>{number(selectedTask.result.ic_mean)}</b></span><span><label>Rank IC</label><b>{number(selectedTask.result.rank_ic_mean)}</b></span><span><label>ICIR</label><b>{number(selectedTask.result.icir)}</b></span><span><label>毛多空收益</label><b>{number(selectedTask.result.long_short_total_return, true)}</b></span><span><label>成本后多空收益</label><b>{number(selectedTask.result.long_short_net_total_return, true)}</b></span></div><h3>分组平均收益</h3><div className="bars">{selectedTask.result.group_returns.map(item => <div className="bar-row" key={item.group}><span>Q{item.group}</span><div><i style={{width: `${Math.min(100, Math.abs(item.mean_return) * 4000 + 8)}%`}} /></div><strong>{number(item.mean_return, true)}</strong></div>)}</div></>}
          {visibleTaskConclusion && <section className={`conclusion ${visibleTaskConclusion.grade}`}><div className="section-title"><div><p className="eyebrow">RULE-BASED DRAFT · v{visibleTaskConclusion.method.version}</p><h3>结构化研究结论</h3></div><span>{visibleTaskConclusion.grade}</span></div><strong>{visibleTaskConclusion.headline}</strong><details><summary>查看支持证据、限制条件与后续建议</summary><div className="conclusion-columns"><div><h3>支持证据</h3><ul>{visibleTaskConclusion.evidence.map(item => <li key={item}>{item}</li>)}</ul></div><div><h3>限制条件</h3><ul>{visibleTaskConclusion.limitations.map(item => <li key={item}>{item}</li>)}</ul></div><div><h3>建议下一步</h3><ol>{visibleTaskConclusion.next_steps.map(item => <li key={item}>{item}</li>)}</ol></div></div></details><small>{visibleTaskConclusion.disclaimer}</small></section>}
          <details className="fold"><summary>数据、因子与代码版本 · 执行时间</summary><div className="repro-grid"><span><label>数据版本</label><b>{selectedTask.dataset_version}</b><small>{selectedTask.dataset_version_id}</small></span><span><label>因子版本</label><b>{selectedTask.factor_version}</b><small>{selectedTask.factor_version_id}</small></span><span><label>代码版本</label><b>{selectedTask.code_version}</b><small>实验创建时固定</small></span><span><label>执行时间</label><b>{formatTime(selectedTask.started_at)}</b><small>结束：{formatTime(selectedTask.finished_at)}</small></span></div></details>
          {detailId && !selectedTask.result && (detailError === detailId
            ? <div role="alert">结果加载失败 <button onClick={() => setRetryDetail(n => n + 1)}>重试</button></div>
            : <p role="status">正在加载研究结果…</p>)}
          <details className="fold" key={"params"+selectedTask.id}><summary>研究参数</summary><pre>{JSON.stringify(selectedTask.parameters, null, 2)}</pre></details>
          {selectedTask.result && <div className="task-actions task-series-export"><button className="secondary" onClick={() => saveBlobAsFile(new Blob([icSeriesCsv(selectedTask.id, selectedTask.result!.ic_series)], { type: "text/csv;charset=utf-8" }), icSeriesFilename(selectedTask.id))}>下载每日 IC CSV</button><button className="secondary" onClick={() => downloadLongShort(selectedTask.id, selectedTask.result!)}>下载多空逐日 CSV</button><button className="secondary" onClick={() => downloadGroupNav(selectedTask.id, selectedTask.result!)}>下载各组逐日净值 CSV</button><small>按各自有效日期导出原值，空值不补零；与当前 Run 的复现包同源。</small></div>}
          {selectedTask.result?.composite?.screening && <Fold title="因子筛选与边际贡献" key={"ScreeningPanel"+selectedTask.id}><ScreeningPanel dynamic={selectedTask.result.walk_forward?.weighting==="rolling_screen"} data={selectedTask.result.composite.screening}/></Fold>}
          {selectedTask.result && <AnnualPanel result={selectedTask.result} />}
          {selectedTask.result && <Fold title="逐日 IC、多空收益与分组净值" key={selectedTask.id}><p>仅回看该 Run 保存的 IC、多空和各组净值；毛／成本后口径与上方下载文件一致，不重新运行研究。</p><SavedSeriesCharts runId={selectedTask.id} result={selectedTask.result} onDownloadLongShort={downloadLongShort} onDownloadGroupNav={downloadGroupNav} showActions={false} includeDistribution={false} /></Fold>}
          {selectedTask.result?.execution && <Fold title="交易回测与成交明细" key={"ExecutionPanel"+selectedTask.id}><ExecutionPanel data={selectedTask.result.execution} runId={selectedTask.id} /></Fold>}
          {selectedTask.result?.portfolio_risk && <Fold title="组合风险分析" key={"RiskPanel"+selectedTask.id}><RiskPanel key={"risk-" + selectedTask.id} runId={selectedTask.id} risk={selectedTask.result.portfolio_risk} rolling={!!selectedTask.result.walk_forward} /></Fold>}
          {selectedTask.result?.walk_forward && <Fold title="滚动训练与样本外验证" key={"RollingPanel"+selectedTask.id}><RollingPanel runId={selectedTask.id} plan={selectedTask.result.walk_forward} net={selectedTask.result.long_short_net_total_return} factorName={factorName} /></Fold>}
          {selectedTask.result?.composite && <Fold title="成分因子 IC 与共同样本"><section className="task-component-ic"><p>该 Run 的多因子共同样本：{selectedTask.result.composite.common_coverage} 条证券×日期观测。</p>{selectedTask.result.composite.component_ic?.length ? <div className="task-actions"><button className="secondary" onClick={() => saveBlobAsFile(new Blob([componentIcCsv(selectedTask.id, selectedTask.result!.composite!.common_coverage, selectedTask.result!.composite!.component_ic!)], { type: "text/csv;charset=utf-8" }), componentIcFilename(selectedTask.id))}>下载成分 IC CSV</button>{selectedTask.result.composite.component_ic?.every(row => row.daily?.length === row.signal_date_count) && selectedTask.result.composite.component_ic.length > 0 ? <button className="secondary" onClick={() => saveBlobAsFile(new Blob([componentIcDailyCsv(selectedTask.id, selectedTask.result!.composite!.component_ic!)], { type: "text/csv;charset=utf-8" }), componentIcDailyFilename(selectedTask.id))}>下载逐日成分 IC CSV</button> : null}</div> : null}<ComponentIcTable rows={selectedTask.result.composite.component_ic} factorName={factorName} /><ComponentDailyIcPanel key={selectedTask.id} runId={selectedTask.id} rows={selectedTask.result.composite.component_ic ?? []} factorName={factorName} /></section></Fold>}
          <h3>执行日志</h3><div className="run-logs">{visibleTaskLogs?.map(item => <div className={item.level} key={item.id}><time>{formatTime(item.created_at)}</time><b>{item.event}</b><span>{item.message}</span></div>)}{visibleTaskLogs === null ? <div className="empty">正在加载日志…</div> : visibleTaskLogs.length === 0 && <div className="empty">暂无日志。</div>}</div>
        </> : <div className="empty">从左侧选择一项任务查看详情。</div>}</div>
      </section>
      {!!selectedTask?.result?.daily_coverage?.length && <Fold title="每日样本覆盖" key={"DailyCoverageTable"+selectedTask.id}><DailyCoverageTable key={selectedTask.id} runId={selectedTask.id} rows={selectedTask.result.daily_coverage} candidateCoverage={selectedTask.result.candidate_coverage} coverage={selectedTask.result.coverage} coverageRatio={selectedTask.result.coverage_ratio} zeroObservationDays={selectedTask.result.zero_observation_days} /></Fold>}
    </> : view === "comparisons" ? <>
      <header><div><p className="eyebrow">EXPERIMENT COMPARISON</p><h1>实验对比</h1><p>选择 2–6 个成功任务；首个选择作为差值基准，系统会检查数据版本、分组数和共同日期。空闲时每 30 秒刷新候选。</p></div><div className="task-actions"><button className="secondary" onClick={() => loadTasks().catch(error => setNotice(String(error)))}>刷新候选</button><button onClick={runComparison} disabled={comparisonLoading || comparisonRunIds.length < 2}>{comparisonLoading ? "对比中…" : `生成对比（${comparisonRunIds.length}）`}</button></div></header>
      <section className="card task-filters"><label>检索候选任务<input type="search" placeholder="Run ID 或研究名称" value={candidateQuery} onChange={e => setCandidateQuery(e.target.value)} /></label>
        <span role="status">匹配 {candidates.length} 项 · 已选 {comparisonRunIds.length}/6</span>
        <button className="secondary" disabled={!candidateQuery} onClick={() => setCandidateQuery("")}>清除检索</button></section>
      {!!comparisonRunIds.length && <div className="selection-strip" aria-label="已选对比任务">
        {comparisonRunIds.map((id,index) => <button key={id} className="secondary"
          title={tasks.find(t => t.id === id)?.experiment_name} aria-label={"移除任务 " + id.slice(0,8)}
          onClick={() => toggleComparisonRun(id)}>{index ? "对照" : "基准"} · {id.slice(0,8)} ×</button>)}
      </div>}
      <section className="comparison-picker card">{candidateQuery && !candidates.length && <div className="empty">未找到匹配任务，已选项仍保留。</div>}{candidates.map(item => <label key={item.id} className={comparisonRunIds.includes(item.id) ? "selected" : ""}><input type="checkbox" checked={comparisonRunIds.includes(item.id)} onChange={() => toggleComparisonRun(item.id)} disabled={!comparisonRunIds.includes(item.id) && comparisonRunIds.length >= 6} /><span><b>{item.experiment_name}</b><small>{factorName(String(item.parameters?.factor ?? ""))} · {comparisonDatasetLabel(item.dataset_version, item.dataset_version_id)} · {formatTime(item.finished_at)}</small></span></label>)}{comparisonCandidateHint(tasks, comparisonCandidatesLoading) && <div className="empty">{comparisonCandidateHint(tasks, comparisonCandidatesLoading)}</div>}</section>
      {comparison && <><section className={`comparison-summary card ${comparison.comparable ? "ready" : "warning"}`}><div><p className="eyebrow">COMPARABILITY CHECK</p><h2>{comparison.comparable ? "所列口径检查通过，仍属描述性回溯" : "存在口径差异，请谨慎解释"}</h2></div><span>共同 IC 日期 <b>{comparison.common_ic_date_count}</b> · 共同多空分组日期 <b>{comparison.common_group_date_count}</b></span><div className="comparison-downloads"><button onClick={() => downloadComparison("csv")} disabled={comparisonLoading}>下载 CSV</button><button onClick={() => downloadComparison("html")} disabled={comparisonLoading}>下载 HTML 报告</button><button onClick={downloadComparisonJson} disabled={comparisonLoading}>下载 JSON 快照</button></div>{comparison.warnings.map(message => <p key={message}>{message}</p>)}</section><section className="card comparison-table"><div className="preview-scroll"><table><thead><tr><th>指标（原始全区间）</th>{comparison.items.map((item, index) => <th key={item.run_id}>{item.experiment_name}<small>{index === 0 ? "基准" : factorName(item.factor)}</small></th>)}</tr></thead><tbody>{comparisonMetrics.map(([key, label, percent]) => <tr key={key}><th>{label}</th>{comparison.items.map((item, index) => <td key={item.run_id}><b>{key === "coverage" ? item.metrics[key] ?? "—" : number(item.metrics[key], percent)}</b>{index > 0 && <small>较基准 {comparisonDelta(item.delta_from_baseline[key], key === "coverage" ? "count" : percent ? "percent" : "decimal")}</small>}</td>)}</tr>)}</tbody></table></div></section><section className="card comparison-table"><h2>验证期 IC 摘要</h2><p>仅展示已保存的时间切分结果；未切分任务显示为缺失。原始排名不是验证期排名，也不代表同股票样本或验证期收益。{comparison.common_validation_ic_date_count !== null && `共同验证期有效 IC 日：${comparison.common_validation_ic_date_count}。`}</p><div className="preview-scroll"><table><thead><tr><th>验证期</th>{comparison.items.map(item => <th key={item.run_id}>{item.experiment_name}</th>)}</tr></thead><tbody><tr><th>起始日</th>{comparison.items.map(item => <td key={item.run_id}>{item.validation_start_date ?? "—"}</td>)}</tr>{([ ["valid_ic_dates", "有效 IC 日", false], ["ic_mean", "IC 均值", false], ["rank_ic_mean", "Rank IC", false], ["icir", "ICIR", false], ["ic_positive_ratio", "IC 为正", true] ] as const).map(([key, label, percent]) => <tr key={key}><th>{label}</th>{comparison.items.map(item => <td key={item.run_id}>{key === "valid_ic_dates" ? item.validation_ic?.[key] ?? "—" : number(item.validation_ic?.[key], percent)}</td>)}</tr>)}</tbody></table></div></section><section className="comparison-rankings">{Object.entries(comparison.rankings).map(([metric, runIds]) => <article className="card" key={metric}><label>{comparisonMetrics.find(item => item[0] === metric)?.[1] ?? metric} 原始排名</label>{runIds.map((id, index) => { const item = comparison.items.find(value => value.run_id === id); return <span key={id}><b>{index + 1}</b>{item?.experiment_name}</span>; })}</article>)}</section></>}
      {comparison && <div className="notice">共同日期摘要只对齐有效 IC 日期；下方严格样本摘要进一步对齐证券×日期，并在交集截面重算 IC。两者均不重算多空收益或换手；原始指标及排名仍采用各任务全区间。</div>}
      {comparison && <section className="card comparison-table"><h2>共同日期 IC 摘要</h2><p>共同有效 IC 日 {comparison.common_ic_date_count} 天；Rank IC 空值另行排除。</p><div className="preview-scroll"><table><thead><tr><th>指标</th>{comparison.items.map(item => <th key={item.run_id}>{item.experiment_name}</th>)}</tr></thead><tbody>{([ ["ic_mean", "IC 均值", false], ["rank_ic_mean", "Rank IC", false], ["icir", "ICIR", false], ["ic_positive_ratio", "IC 为正", true] ] as const).map(([key, label, percent]) => <tr key={key}><th>{label}</th>{comparison.items.map(item => <td key={item.run_id}>{number(item.common_date_ic[key], percent)}</td>)}</tr>)}<tr><th>Rank IC 有效日</th>{comparison.items.map(item => <td key={item.run_id}>{item.common_date_ic.rank_ic_valid_dates}</td>)}</tr></tbody></table></div></section>}
      {comparison && <section className="card comparison-table"><h2>严格样本 IC 摘要</h2>{comparison.matched_sample.available ? <><p>共同证券×日期观测 {comparison.matched_sample.observation_count} 条，覆盖 {comparison.matched_sample.date_count} 天；次日收益标签差异 {comparison.matched_sample.label_mismatch_count} 条。每个任务按原预处理口径在交集截面重算 IC；不重算多空与交易收益。</p><div className="preview-scroll"><table><thead><tr><th>指标</th>{comparison.items.map(item => <th key={item.run_id}>{item.experiment_name}</th>)}</tr></thead><tbody>{([ ["ic_mean", "IC 均值", false], ["rank_ic_mean", "Rank IC", false], ["icir", "ICIR", false], ["ic_positive_ratio", "IC 为正", true] ] as const).map(([key, label, percent]) => <tr key={key}><th>{label}</th>{comparison.items.map(item => <td key={item.run_id}>{number(comparison.matched_sample.items?.find(value => value.run_id === item.run_id)?.[key], percent)}</td>)}</tr>)}<tr><th>有效 IC 日</th>{comparison.items.map(item => <td key={item.run_id}>{comparison.matched_sample.items?.find(value => value.run_id === item.run_id)?.valid_ic_dates ?? "—"}</td>)}</tr></tbody></table></div></> : <p>{comparison.matched_sample.reason}</p>}</section>}
      {comparison?.matched_sample.available && <p className="comparison-evidence-note">全区间严格样本：共同有效 IC 日 {comparison.matched_sample.min_valid_ic_dates}；{comparison.matched_sample.evidence?.note}</p>}
      {comparison && <section className="card comparison-table"><h2>验证期严格样本 IC 摘要</h2>{comparison.matched_validation_sample.available ? <><p>切分日 {comparison.matched_validation_sample.validation_start_date}；验证期共同证券×日期观测 {comparison.matched_validation_sample.observation_count} 条，覆盖 {comparison.matched_validation_sample.date_count} 天；次日收益标签差异 {comparison.matched_validation_sample.label_mismatch_count} 条。各任务在共同样本上按原预处理口径重算 IC，不重算交易收益。</p><div className="preview-scroll"><table><thead><tr><th>指标</th>{comparison.items.map(item => <th key={item.run_id}>{item.experiment_name}</th>)}</tr></thead><tbody>{([ ["ic_mean", "IC 均值", false], ["rank_ic_mean", "Rank IC", false], ["icir", "ICIR", false], ["ic_positive_ratio", "IC 为正", true] ] as const).map(([key, label, percent]) => <tr key={key}><th>{label}</th>{comparison.items.map(item => <td key={item.run_id}>{number(comparison.matched_validation_sample.items?.find(value => value.run_id === item.run_id)?.[key], percent)}</td>)}</tr>)}<tr><th>有效 IC 日</th>{comparison.items.map(item => <td key={item.run_id}>{comparison.matched_validation_sample.items?.find(value => value.run_id === item.run_id)?.valid_ic_dates ?? "—"}</td>)}</tr></tbody></table></div></> : <p>{comparison.matched_validation_sample.reason}</p>}</section>}
      {comparison?.matched_validation_sample.available && <p className="comparison-evidence-note">验证期严格样本：共同有效 IC 日 {comparison.matched_validation_sample.min_valid_ic_dates}；{comparison.matched_validation_sample.evidence?.note}</p>}
      {comparison && <section className="card comparison-table"><h2>共同样本保留率与产物核对</h2><p>保留率＝所有任务共有的证券×日期观测 ÷ 各任务原观测。原观测与逐股产物条数应一致；不一致会在上方提示。保留率仅披露交集缩小幅度，不设新的合格阈值。</p><div className="preview-scroll"><table><thead><tr><th>任务</th><th>全区间原观测</th><th>产物观测</th><th>全区间保留率</th><th>验证期原观测</th><th>验证期产物观测</th><th>验证期保留率</th></tr></thead><tbody>{comparison.items.map(item => { const full = comparison.matched_sample.items?.find(value => value.run_id === item.run_id); const validation = comparison.matched_validation_sample.items?.find(value => value.run_id === item.run_id); return <tr key={item.run_id}><th>{item.experiment_name}</th><td>{full?.source_observation_count ?? "—"}</td><td>{item.observation_artifact_count ?? "—"}</td><td>{number(full?.retention_ratio, true)}</td><td>{validation?.source_observation_count ?? "—"}</td><td>{item.validation_artifact_count ?? "—"}</td><td>{number(validation?.retention_ratio, true)}</td></tr>; })}</tbody></table></div></section>}
      {comparison && <section className="card comparison-table" style={{marginTop: 16}}><h2>实际研究口径</h2><p className="comparison-scroll-hint">表格可左右滚动，查看完整数据身份与研究口径。</p><div className="preview-scroll"><table><thead><tr><th>任务</th><th>数据版本</th><th>IC日期范围</th><th>证券筛选</th><th>价格口径</th><th>预处理</th><th>代码版本</th></tr></thead><tbody>{comparison.items.map(item => <tr key={item.run_id}><td>{item.experiment_name}<small>{item.run_id.slice(0, 8)}</small></td><td>{item.dataset_version}<small className="comparison-dataset-id">{item.dataset_version_id}</small><small className="comparison-dataset-id">SHA-256 {item.dataset_checksum_sha256}</small></td><td>{item.ic_start_date ?? "—"} 至 {item.ic_end_date ?? "—"}<small>{item.ic_date_count} 个有效截面</small></td><td>{item.sample_symbols.length ? item.sample_symbols.join(", ") : "数据集全部证券"}</td><td>{item.price_basis === "factor_adjusted" ? "close × adj_factor" : "导入的 close"}</td><td>{item.preprocessing.winsorize ? `MAD ${item.preprocessing.mad_scale}倍` : "不去极值"}<small>{item.preprocessing.standardize ? "Z-score标准化" : "不标准化"}</small><small>{controlNames[item.preprocessing.neutralization ?? "none"]}</small></td><td>{item.code_version}</td></tr>)}</tbody></table></div></section>}
      {comparison && <section className="card comparison-table" style={{marginTop: 16}}><h2>数据来源性质</h2><p>来源类别只说明进入平台的方式，不证明市场数据真实性、使用许可或披露时点。</p>{comparison.items.map(item => <p key={item.run_id}>{item.experiment_name} · {comparisonSourceLabel(item.dataset_source_kind)}{item.dataset_source_kind === "bundled_demo" ? "；结果仅用于功能验收" : ""}</p>)}</section>}
    </> : view === "users" && isAdmin ? <>
      <header><div><p className="eyebrow">ACCESS CONTROL</p><h1>用户管理</h1><p>由管理员创建账号、分配角色并控制启停；平台不开放自行注册。</p></div></header>
      <form className="card user-create" onSubmit={createPlatformUser}><div><label>用户名</label><input name="username" autoComplete="username" required pattern="[A-Za-z][A-Za-z0-9_]+" minLength={3} placeholder="researcher2" /></div><div><label>显示名称</label><input name="display_name" required placeholder="研究员二号" /></div><div><label>初始密码</label><input name="password" type="password" autoComplete="new-password" required minLength={10} placeholder="至少10位" /></div><div><label>角色</label><select name="role" defaultValue="researcher"><option value="researcher">研究员</option><option value="viewer">只读用户</option><option value="admin">管理员</option></select></div><button disabled={loading}>创建账号</button></form>
      <section className="card user-table"><div className="user-row heading"><span>用户</span><span>角色</span><span>状态</span><span>创建时间</span><span>操作</span></div>{users.map(item => <div className="user-row" key={item.id}><span><b>{item.display_name}</b><small>{item.username}</small></span><span><select value={item.role} disabled={loading || item.id === user.id} onChange={event => updatePlatformUser(item.id, { role: event.target.value })}><option value="admin">管理员</option><option value="researcher">研究员</option><option value="viewer">只读用户</option></select></span><span><i className={item.is_active ? "active" : "disabled"}>{item.is_active ? "已启用" : "已停用"}</i></span><span><small>{formatTime(item.created_at)}</small></span><span><button disabled={loading || item.id === user.id} onClick={() => updatePlatformUser(item.id, { is_active: !item.is_active })}>{item.is_active ? "停用" : "启用"}</button></span></div>)}</section>
    </> : <>
      <header><div><p className="eyebrow">REPORT ARCHIVE</p><h1>报告中心</h1><p>每份报告对应一次研究任务。可在线预览，或下载附有数据来源说明的 HTML 文件离线阅读。列表每 30 秒自动刷新，也可手动刷新。</p></div><div className="task-actions"><button className="secondary" onClick={() => loadReports().catch(error => setNotice(String(error)))}>刷新报告</button>{selectedReport && <button className="download" onClick={downloadReport}>下载披露版HTML</button>}</div></header>
      {isKnownSyntheticDemo(selectedReportDataset) && <div className="notice" role="note">当前报告对应内置合成演示数据，按工作日生成且含公告休市日行情；仅用于功能验收，不能作为真实市场证据。历史归档 HTML 按原始校验和提供，未被改写。</div>}
      {importedCsvProvenanceNotice(selectedReportDataset) && <div className="notice" role="note">当前报告对应的{importedCsvProvenanceNotice(selectedReportDataset)}归档 HTML 保持原始字节，下载交付副本会附加当前披露。</div>}
      {selectedReportDataset && !isKnownSyntheticDemo(selectedReportDataset) && (selectedReportDataset.quality_report.weekend_row_count ?? 0) > 0 && <div className="notice" role="alert">当前报告的数据版本含周末日期行情；请先核对源文件。历史归档 HTML 未改写。</div>}
      {reportCalendarNotice && <div className="notice" role="alert">{reportCalendarNotice}</div>}
      <section className="card task-filters"><label>检索报告<input type="search" value={reportQuery} onChange={event => setReportQuery(event.target.value)} placeholder="Run ID 或研究名称" /></label><span aria-live="polite">显示 {visibleReports.length}/{reports.length} 份报告</span></section>
      <section className="report-layout"><div className="card report-list">{visibleReports.map(item => <button key={item.run_id} className={selectedReport?.run_id === item.run_id ? "selected" : ""} aria-pressed={selectedReport?.run_id === item.run_id} onClick={() => { setSelectedReportId(item.run_id); revealDetail(".report-detail"); }}><strong>{item.experiment_name}</strong><span>Run {item.run_id.slice(0, 8)} · 数据 {item.dataset_version} · 因子 {item.factor_version}</span><small>{formatTime(item.created_at)}</small></button>)}{reportListHint(reports.length, reportListLoading) && <div className="empty">{reportListHint(reports.length, reportListLoading)}</div>}{reports.length > 0 && visibleReports.length === 0 && <div className="empty">没有符合检索条件的报告。</div>}</div><div className="report-detail">{selectedReport && <section className="card report-identity" aria-label="当前报告身份"><div><span>完整 Run ID</span><code>{selectedReport.run_id}</code></div><div><span>归档 SHA-256</span><code>{selectedReport.checksum}</code></div><button className="secondary" onClick={openSelectedReportTask}>查看对应任务</button></section>}<div className="card report-preview">{selectedReport && visibleReportHtml ? <iframe title={selectedReport.experiment_name} srcDoc={visibleReportHtml} onLoad={e => bindReportNavigation(e.currentTarget.contentDocument)} sandbox="allow-same-origin" /> : <div className="empty">{selectedReport ? previewError === selectedReport.run_id ? <span role="alert">报告预览加载失败 <button onClick={() => setPreviewRetry(n => n + 1)}>重新加载</button></span> : "正在加载报告预览…" : reports.length > 0 && visibleReports.length === 0 ? "没有符合检索条件的报告可预览。" : "暂无可预览报告。"}</div>}</div></div></section>
    </>}<footer><button className="secondary" onClick={() => window.scrollTo(0,0)}>返回顶部 ↑</button>研究结果仅用于课程研究，不构成投资建议。</footer></main></div>;
}

createRoot(document.getElementById("root")!).render(<App />);
