import { saveBlobAsFile } from "./blob-download";
import { csvCell } from "./csv-cell";
import type { ExecutionConfig } from "./research-config";

type Day = { date: string; adjustment_cash: number; equity: number; cash: number; market_value: number; drawdown: number; positions: number; rebalance: boolean };
type Order = { signal_date: string; date: string; symbol: string; side: string; requested: number; filled: number;
  open: number | null; amount: number; commission: number; stamp: number; slippage: number; reason: string };
export type ExecutionResult = {
  config: ExecutionConfig; daily: Day[]; orders: Order[]; filled_orders: number; total_return: number; max_drawdown: number;
  commission: number; stamp: number; slippage: number; notice: string; adjustments: number;
  constraints: Record<string,number>; holdings: {symbol: string; shares: number; close: number}[];
};

const yuan = (x: number) => x.toLocaleString("zh-CN", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const pct = (x: number) => (100 * x).toFixed(2) + "%";

export function ExecutionPanel({data, runId}: {data: ExecutionResult; runId: string}) {
  const { daily, orders, config } = data;
  const last = daily[daily.length - 1];
  const values = daily.map(row => row.equity);
  const low = Math.min(...values), high = Math.max(...values);
  const y = (v: number) => high === low ? 70 : 130 - 120 * (v - low) / (high - low);
  const points = values.map((v,i) => [i * 800 / (daily.length - 1), y(v)].join(",")).join(" ");
  function download(name: string, rows: (Day | Order | ExecutionResult["holdings"][number])[]) {
    const fields = Object.keys(rows[0]);
    const csv = ["run_id," + fields.join(","), ...rows.map(row => [runId, ...fields.map(k => {
      const v = (row as Record<string, unknown>)[k];
      return typeof v === "number" ? v : String(v ?? "");
    })].map(csvCell).join(","))].join("\r\n");
    saveBlobAsFile(new Blob(["\uFEFF", csv], {type:"text/csv;charset=utf-8"}), name + "-" + runId.slice(0,8) + ".csv");
  }
  return <section className="card portfolio-risk">
    <div className="section-title"><div><p className="eyebrow">NEXT OPEN · LONG ONLY</p>
      <h2>交易账户 · 次日开盘</h2></div><span>{daily[0].date} 至 {last.date}</span></div>
    <p>初始 {yuan(config.capital)} 元 · 目标 {config.top_n} 只 · 每 {config.interval} 个交易日调仓 · 期末持有 {last.positions} 只</p>
    <div className="exposure-values">
      <div>期末权益（元） <b>{yuan(last.equity)}</b></div><div>累计收益 <b>{pct(data.total_return)}</b></div>
      <div>最大回撤 <b>{pct(data.max_drawdown)}</b></div><div>可用现金（元） <b>{yuan(last.cash)}</b></div>
      <div>成交订单 <b>{data.filled_orders} / {orders.length}</b></div>
    </div>
    <svg role="img" aria-label="交易账户每日收盘权益，虚线为初始资金" viewBox="0 0 800 140" width="100%">
      <path d={"M0 " + y(config.capital) + " h800"} stroke="#8a9b98" strokeDasharray="5 5" />
      <polyline points={points} fill="none" stroke="#176548" strokeWidth="2.5"/>
    </svg>
    <small>收盘权益范围 {yuan(low)} 至 {yuan(high)} 元，虚线为初始资金。</small>
    <p>佣金 {yuan(data.commission)} 元 · 卖出印花税 {yuan(data.stamp)} 元 · 滑点 {yuan(data.slippage)} 元</p>
    <p>受限订单（含部分成交） {Object.entries(data.constraints).map(([k,n]) => k + " " + n + " 笔").join(" · ") || "无"}</p>
    <details><summary>最近 10 笔委托</summary><div className="risk-scroll"><table>
      <thead><tr>{["信号日","委托日","证券","方向","申请股数","成交股数","开盘价","受限原因"].map(k => <th key={k}>{k}</th>)}</tr></thead>
      <tbody>{orders.slice(-10).reverse().map((o,i) => <tr key={i}><td>{o.signal_date}</td><td>{o.date}</td><td>{o.symbol}</td>
        <td>{o.side}</td><td>{o.requested}</td><td>{o.filled}</td><td>{o.open ?? "—"}</td><td>{o.reason || "—"}</td></tr>)}</tbody>
    </table></div></details>
    <p><small>{data.notice}</small></p>
    <button className="secondary" onClick={() => download("equity",daily)}>下载每日账户 CSV</button>{" "}
    <button className="secondary" disabled={!orders.length} onClick={() => download("orders",orders)}>下载委托流水 CSV</button>{" "}
    <button className="secondary" disabled={!data.holdings.length} onClick={() => download("holdings",data.holdings)}>下载期末持仓 CSV</button>
  </section>;
}
