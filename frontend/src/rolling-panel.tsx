import { saveBlobAsFile } from "./blob-download";

type Fold = {
  train_start: string; train_end: string; embargo: string; valid_days: number;
  test_start: string; test_end: string; test_days: number; valid_ic_days: number;
  weights: Record<string, number>; mean_ic: Record<string, number>;
  ic_mean: number | null; rank_ic_mean: number | null;
};
type Metrics = { ic: number | null; rank_ic: number | null };
export type RollingPlan = {
  training_window: number; rebalance_interval: number; folds: Fold[];
  paired: { paired_days: number; before: Metrics; after: Metrics };
  universe?: {
    roster_days: number; unique_members: number; candidate_count: number; oos_members: number;
    changes: {date: string; previous_date: string; added: string[]; removed: string[]}[];
  };
  excluded_labels: number; equal_net_return: number | null; same_portfolio_dates: boolean;
};

function exportFolds(id: string, folds: Fold[]) {
  const rows = [["run_id","train_start","train_end","valid_training_days","embargo","test_start","test_end",
    "test_days","valid_ic_days","factor","training_ic_mean","weight","oos_ic","oos_rank_ic"].join(",")];
  for (const f of folds) {
    for (const [key, weight] of Object.entries(f.weights)) {
      rows.push([id,f.train_start,f.train_end,f.valid_days,f.embargo,f.test_start,f.test_end,
        f.test_days,f.valid_ic_days,key,f.mean_ic[key],weight,f.ic_mean,f.rank_ic_mean].join(","));
    }
  }
  saveBlobAsFile(new Blob([rows.join("\r\n")], {type:"text/csv;charset=utf-8"}), "rolling-ic-" + id + ".csv");
}

const fmt = (v: number | null) => v == null ? "—" : v.toFixed(4);

export function RollingPanel({plan, runId, factorName, net}: {
  plan: RollingPlan; net?: number | null; runId: string; factorName: (key: string) => string;
}) {
  const {folds, paired} = plan;
  return <section className="card rolling-panel">
    <div className="section-title"><div><p className="eyebrow">WALK FORWARD</p>
      <h2>滚动样本外验证 · {folds.length} 段</h2></div>
      <button className="secondary" onClick={() => exportFolds(runId, folds)}>导出分段权重 CSV</button></div>
    {plan.universe && <details className="roster-changes">
      <summary>沪深 300 动态股票池 · 全年 {plan.universe.roster_days} 日 · {plan.universe.unique_members} 只证券 · {plan.universe.changes.length} 次名单变化</summary>
      <p>全年候选 {plan.universe.candidate_count.toLocaleString()} 条，样本外有有效收益的证券共 {plan.universe.oos_members} 只。以当日历史名单为准，首日不计为调入。</p>
      {plan.universe.changes.map(change => <div key={change.date}><b>{change.date} · 相对 {change.previous_date}</b>
        <p>调入 {change.added.length} 只　{change.added.join("、")}</p>
        <p>调出 {change.removed.length} 只　{change.removed.join("、")}</p></div>)}
    </details>}
    <p>仅统计 {folds[0].test_start} 至 {folds[folds.length - 1].test_end} 的样本外信号。
      每 {plan.rebalance_interval} 日用过去 {plan.training_window} 日重估权重，隔离前一日，段内权重固定。</p>
    <div className="rolling-pairs">
      <span>共同有效 <b>{paired.paired_days} 日</b></span>
      <span>等权 IC <b>{fmt(paired.before.ic)}</b></span>
      <span>滚动 IC <b>{fmt(paired.after.ic)}</b></span>
      <span>等权 / 滚动 Rank IC <b>{fmt(paired.before.rank_ic)} / {fmt(paired.after.rank_ic)}</b></span>
      {plan.same_portfolio_dates && plan.equal_net_return != null && net != null && <span>等权 / 滚动多空净收益 <b>{(100 * plan.equal_net_return).toFixed(2)}% / {(100 * net).toFixed(2)}%</b></span>}
    </div>
    <div className="rolling-scroll" tabIndex={0}><table>
      <thead><tr><th>训练期 · 有效日</th><th>隔离日</th><th>样本外 · 有效 IC 日</th>
        <th>成分 · 训练 IC / 权重</th><th>样本外 IC</th><th>Rank IC</th></tr></thead>
      <tbody>{folds.map(f => <tr key={f.test_start}>
        <td>{f.train_start} 至 {f.train_end}<br/>{f.valid_days} / {plan.training_window}</td>
        <td>{f.embargo}</td><td>{f.test_start} 至 {f.test_end}<br/>{f.valid_ic_days} / {f.test_days}</td>
        <td>{Object.entries(f.weights).map(([k,w]) => <div key={k}>{factorName(k)} · {fmt(f.mean_ic[k])} / <b>{(100*w).toFixed(2)}%</b></div>)}</td>
        <td>{fmt(f.ic_mean)}</td><td>{fmt(f.rank_ic_mean)}</td></tr>)}</tbody>
    </table></div>
    <p>按次日收益可用性排除 {plan.excluded_labels} 条信号。分组收益仅基于可核对收益的股票，无法模拟停牌成交。已实现的验证收益可进入后续训练，反复调参会削弱验证独立性。</p>
  </section>;
}
