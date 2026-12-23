import { saveBlobAsFile } from "./blob-download";
import { csvCell } from "./csv-cell";
import type { ExecutionConfig } from "./research-config";

type Day = { industry_gap?: number; industry_weight?: number; industry_reference?: number; industry_name?: string;
  largest_holding?: string; max_stock_weight?: number; index_nav?: number; unconstrained_nav?: number; date: string; adjustment_cash: number; equity: number; cash: number; market_value: number; drawdown: number; positions: number; rebalance: boolean };
type Order = { signal_date: string; date: string; symbol: string; side: string; requested: number; filled: number;
  open: number | null; amount: number; commission: number; stamp: number; slippage: number; reason: string };
export type ExecutionResult = {
  enhancement?: { index_return: number; excess_return: number; tracking_error: number | null; information_ratio: number | null;
    stock_breach_days: number; industry_breach_days: number; unconstrained_return: number; unconstrained_drawdown: number;
    industry_basis: string; notice: string; source: string; targets: {date: string; weights: Record<string,number>; cash: number}[] };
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
  const active = data.enhancement;
  const benchmark = daily.map(row => (row.index_nav ?? 1) * config.capital);
  const original = daily.map(row => (row.unconstrained_nav ?? 1) * config.capital);
  const low = Math.min(...values, ...benchmark, ...original), high = Math.max(...values, ...benchmark, ...original);
  const y = (v: number) => high === low ? 70 : 130 - 120 * (v - low) / (high - low);
  const points = (series: number[]) => series.map((v,i) => [i * 800 / (daily.length - 1), y(v)].join(",")).join(" ");
  function download(name: string, rows: (Day | Order | ExecutionResult["holdings"][number] | {date:string; symbol:string; weight:number})[]) {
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
      {active && <>
        <polyline points={points(original)} fill="none" stroke="#b67c2a" strokeWidth="2" strokeDasharray="4 3"/>
        <polyline points={points(benchmark)} fill="none" stroke="#4869bc" strokeWidth="2"/>
      </>}
      <polyline points={points(values)} fill="none" stroke="#176548" strokeWidth="2.5"/>
    </svg>
    <small>收盘权益范围 {yuan(low)} 至 {yuan(high)} 元，灰色虚线为初始资金。</small>
    {active && config.enhancement && <>
      <h3>沪深300指数增强 · {daily.length - 1} 个收益日</h3>
      <p><b style={{color:"#176548"}}>约束账户 {pct(data.total_return)}</b>　<b style={{color:"#4869bc"}}>沪深300 {pct(active.index_return)}</b>　<b style={{color:"#946017"}}>无约束账户 {pct(active.unconstrained_return)}</b></p>
      <div className="exposure-values">
        <div>累计超额 <b>{pct(active.excess_return)}</b></div>
        <div>年化跟踪误差 <b>{active.tracking_error == null ? "—" : pct(active.tracking_error)}</b></div>
        <div>信息比率 <b>{active.information_ratio?.toFixed(3) ?? "—"}</b></div>
        <div>个股超限 <b>{active.stock_breach_days} 日</b></div>
        <div>行业越界 <b>{active.industry_breach_days} 日</b></div>
      </div>
      <p>{active.source} · 000300　个股上限 {config.enhancement.stock_cap_pct}%　行业偏离 ±{config.enhancement.industry_band_pct} 个百分点 · {active.industry_basis}</p>
      <details><summary>行业偏离最大的 5 个收盘日</summary><div className="risk-scroll"><table>
        <thead><tr>{["日期","行业","实际权重","参照权重","偏离","最大持仓","个股权重"].map(k => <th key={k}>{k}</th>)}</tr></thead>
        <tbody>{daily.slice(1).sort((a,b) => Math.abs(b.industry_gap ?? 0) - Math.abs(a.industry_gap ?? 0)).slice(0,5).map(d =>
          <tr key={d.date}><td>{d.date}</td><td>{d.industry_name}</td><td>{pct(d.industry_weight ?? 0)}</td>
          <td>{pct(d.industry_reference ?? 0)}</td><td>{pct(d.industry_gap ?? 0)}</td><td>{d.largest_holding ?? "—"}</td>
          <td>{pct(d.max_stock_weight ?? 0)}</td></tr>)}</tbody></table></div></details>
      <p><small>{active.notice}</small></p>
      <button className="secondary" disabled={!active.targets.length} onClick={() => download("targets",active.targets.flatMap(t =>
        [...Object.entries(t.weights), ["CASH",t.cash] as const].map(([symbol,weight]) => ({date:t.date,symbol,weight}))))}>下载调仓目标 CSV</button>
    </>}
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
