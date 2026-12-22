import { csvCell } from "./csv-cell.ts";

type RiskStats = {
  status: "ok" | "invalid_nav"; total_return: number | null; max_drawdown: number | null;
  annual_volatility: number | null; sharpe: number | null; underwater_days: number | null;
  peak: string | null; trough: string | null; recovery: string | null;
};
export type RiskPoint = {
  date: string; net_return: number; net_drawdown: number | null;
  top_return: number; top_nav: number; top_drawdown: number | null;
  benchmark_return: number; benchmark_nav: number; benchmark_drawdown: number | null;
  active_return: number;
};
export type PortfolioRisk = {status: "no_group_days"; days: 0; daily: []} | {
  status: "ok"; days: number; daily: RiskPoint[]; net: RiskStats; top: RiskStats; benchmark: RiskStats;
  excess_return: number | null; tracking_error: number | null; information_ratio: number | null;
  annualization: number; risk_free_rate: number;
};

export function riskCsv(runId: string, rows: RiskPoint[]) {
  const fields = ["date", "net_return", "net_drawdown", "top_return", "top_nav", "top_drawdown",
    "benchmark_return", "benchmark_nav", "benchmark_drawdown", "active_return"] as const;
  const lines = rows.map(r => [runId, ...fields.map(k => r[k])].map(csvCell).join(","));
  return "\uFEFFrun_id," + fields.join(",") + "\r\n" + lines.map(line => line + "\r\n").join("");
}
