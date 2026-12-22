import { saveBlobAsFile } from "./blob-download";
import { riskCsv, type PortfolioRisk } from "./risk-export";

function fmt(value: number | null, pct = false) {
  if (value == null) return "—";
  return pct ? (100 * value).toFixed(2) + "%" : value.toFixed(3);
}

export function RiskPanel({risk, runId, rolling}: {risk: PortfolioRisk; runId: string; rolling: boolean}) {
  if (risk.status === "no_group_days") return <p className="notice">没有可分组日期，组合风险暂不可计算。</p>;
  const net = risk.net;
  const groups = [["多空 · 扣费后", net], ["最高组 · 毛收益", risk.top], ["样本等权 · 毛收益", risk.benchmark]] as const;
  return <section className="card portfolio-risk">
    <div className="section-title"><div><p className="eyebrow">PORTFOLIO RISK</p>
      <h2>组合风险分析 · {rolling ? "滚动样本外" : "全区间"}</h2></div>
      <button className="secondary" onClick={() => saveBlobAsFile(new Blob([riskCsv(runId, risk.daily)],
        {type:"text/csv;charset=utf-8"}), "portfolio-risk-" + runId.slice(0,8) + ".csv")}>下载风险明细 CSV</button></div>
    <div className="risk-scroll" tabIndex={0}><table><thead><tr><th>组合</th><th>累计收益</th>
      <th>最大回撤</th><th>年化波动率</th><th>夏普比率</th><th>低于前高天数</th></tr></thead>
      <tbody>{groups.map(([label,s]) => <tr key={label}><th>{label}</th><td>{fmt(s.total_return,true)}</td>
        <td>{fmt(s.max_drawdown,true)}</td><td>{fmt(s.annual_volatility,true)}</td>
        <td>{fmt(s.sharpe)}</td><td>{s.underwater_days ?? "—"}</td></tr>)}</tbody></table></div>
    <p>{net.status === "invalid_nav" ? "多空净值触及零或以下，无法继续估计该组合风险。" : net.trough
      ? <>多空最大回撤从 <b>{net.peak ?? "期初净值 1"}</b> 至 <b>{net.trough}</b>，{net.recovery ? net.recovery + " 恢复前高。" : "截至期末仍未恢复前高。"}</>
      : "多空净值未出现回撤。"}</p>
    <div className="rolling-pairs"><span>最高组累计超额 <b>{fmt(risk.excess_return,true)}</b></span>
      <span>年化跟踪误差 <b>{fmt(risk.tracking_error,true)}</b></span><span>信息比率 <b>{fmt(risk.information_ratio)}</b></span></div>
    <p>基准为每天有效股票的等权组合，未跟踪官方指数。累计超额取最高组与基准的累计毛收益之差，跟踪误差和信息比率使用逐日收益差。</p>
    <small>共 {risk.days} 个可分组信号日，按 {risk.annualization} 日年化，无风险利率假设为零。跳过无法分组的日期。样本少于两日时不估算波动率，零波动时比率留空。</small>
  </section>;
}
