import { weightingNames, type Weighting } from "./research-config";
import { saveBlobAsFile } from "./blob-download";

type Fold = {
  selection?: {selected:string[]; inverted:string[]; entered:string[]; exited:string[]; fallback:boolean;
    factors:{key:string;reason:string;train_days:number;peer:string|null;correlation:number|null}[]};
  train_start: string; train_end: string; embargo: string; valid_days: number;
  test_start: string; test_end: string; test_days: number; valid_ic_days: number;
  icir?: Record<string, number | null>; icir_weights?: Record<string, number>;
  holding_turnover?: Record<string, number>; holding_transitions?: number;
  redundancy?: Record<string, number>; weight_turnover?: number | null;
  weights: Record<string, number>; mean_ic: Record<string, number|null>;
  ic_mean: number | null; rank_ic_mean: number | null;
};
type Metrics = { ic: number | null; rank_ic: number | null };
export type RollingPlan = {
  weighting?: Weighting;
  optimization?: {max_weight: number; correlation_penalty: number; turnover_penalty: number; holding_penalty: number};
  strategies?: {method: Weighting; ic: number | null; rank_ic: number | null; valid_ic_days: number;
    portfolio_days: number; matched_dates: boolean; net_return: number | null; turnover: number | null;
    drawdown: number | null; sharpe: number | null}[];
  training_window: number; rebalance_interval: number; folds: Fold[];
  paired: { paired_days: number; before: Metrics; after: Metrics };
  universe?: {
    roster_days: number; unique_members: number; candidate_count: number; oos_members: number;
    changes: {date: string; previous_date: string; added: string[]; removed: string[]}[];
  };
  excluded_labels: number; equal_net_return: number | null; same_portfolio_dates: boolean;
};

function exportFolds(id: string, plan: RollingPlan) {
  const {folds, optimization: config} = plan;
  const rows = [["run_id","train_start","train_end","valid_training_days","embargo","test_start","test_end",
    "test_days","valid_ic_days","factor","training_ic_mean","weight","oos_ic","oos_rank_ic",
    "method","training_icir","icir_weight","mean_abs_correlation","factor_turnover","max_weight","correlation_penalty","turnover_penalty","holding_penalty","training_holding_turnover","training_transitions",
    ...(plan.weighting==="rolling_screen" ? ["rank_ic_mean","valid_rank_days","decision","peer","correlation","direction","fallback","entered","exited"] : [])].join(",")];
  for (const f of folds) {
    for (const [key, weight] of Object.entries(f.weights)) {
      const sel=f.selection, decision=sel?.factors.find(x=>x.key===key);
      rows.push([id,f.train_start,f.train_end,f.valid_days,f.embargo,f.test_start,f.test_end,
        f.test_days,f.valid_ic_days,key,sel ? "" : f.mean_ic[key],weight,f.ic_mean,f.rank_ic_mean,plan.weighting ?? "rolling_ic",
        f.icir?.[key],f.icir_weights?.[key],f.redundancy?.[key],f.weight_turnover,config?.max_weight,config?.correlation_penalty,config?.turnover_penalty,config?.holding_penalty,f.holding_turnover?.[key],f.holding_transitions,
        ...(sel ? [f.mean_ic[key],decision?.train_days,decision?.reason,decision?.peer,decision?.correlation,
          sel.selected.includes(key) ? (sel.inverted.includes(key)?"反向":"正向") : "",sel.fallback,sel.entered.includes(key),sel.exited.includes(key)] : [])].join(","));
    }
  }
  saveBlobAsFile(new Blob([rows.join("\r\n")], {type:"text/csv;charset=utf-8"}), "rolling-ic-" + id + ".csv");
}

const fmt = (v: number | null) => v == null ? "—" : v.toFixed(4);

const pct = (v?: number | null) => v == null ? "—" : (v*100).toFixed(2)+"%";

export function RollingPanel({plan, runId, factorName, net}: {
  plan: RollingPlan; net?: number | null; runId: string; factorName: (key: string) => string;
}) {
  const {folds, paired} = plan;
  return <section className="card rolling-panel">
    <div className="section-title"><div><p className="eyebrow">WALK FORWARD</p>
      <h2>滚动样本外验证 · {folds.length} 段</h2></div>
      <button className="secondary" onClick={() => exportFolds(runId, plan)}>导出分段权重 CSV</button></div>
    {plan.weighting==="rolling_screen" && <>
      <h3>滚动动态筛选 · {folds.filter(f=>f.selection?.fallback).length} 段回退</h3>
      <p>每段按训练期 Rank IC 决定方向，入选因子等权。未入选权重为零，无入选时按原始方向全量等权。下表权重相对输入方向，训练有效日为全项共同有效日。</p>
      <div className="rolling-scroll"><table><thead><tr><th>生效日</th><th>实际方向与入选项</th><th>新增</th><th>退出</th><th>权重调整</th></tr></thead>
        <tbody>{folds.map(f=>{
          const s=f.selection!;
          return <tr key={f.test_start}><td>{f.test_start}</td><td>{s.fallback?"全量等权回退":s.selected.map(k=>(s.inverted.includes(k)?"−":"+")+factorName(k)).join("、")}</td>
            <td>{s.entered.map(k=>factorName(k)).join("、")||"—"}</td><td>{s.exited.map(k=>factorName(k)).join("、")||"—"}</td><td>{pct(f.weight_turnover)}</td></tr>;
        })}</tbody></table></div>
    </>}
    {plan.universe && <details className="roster-changes">
      <summary>沪深 300 动态股票池 · 研究期间 {plan.universe.roster_days} 日 · {plan.universe.unique_members} 只证券 · {plan.universe.changes.length} 次名单变化</summary>
      <p>研究期间候选 {plan.universe.candidate_count.toLocaleString()} 条，样本外有有效收益的证券共 {plan.universe.oos_members} 只。以当日历史名单为准，首日不计为调入。</p>
      {plan.universe.changes.map(change => <div key={change.date}><b>{change.date} · 相对 {change.previous_date}</b>
        <p>调入 {change.added.length} 只　{change.added.join("、")}</p>
        <p>调出 {change.removed.length} 只　{change.removed.join("、")}</p></div>)}
    </details>}
    <p>仅统计 {folds[0].test_start} 至 {folds[folds.length - 1].test_end} 的样本外信号。
      每 {plan.rebalance_interval} 日用过去 {plan.training_window} 日重估权重，隔离前一日，段内权重固定。</p>
    {plan.strategies && <>
      <h3>同样本策略对比 · {weightingNames[plan.weighting!]}</h3>
      {plan.optimization && <p>单因子上限 {pct(plan.optimization.max_weight)}，相关性惩罚 {plan.optimization.correlation_penalty}，权重调整惩罚 {plan.optimization.turnover_penalty}，持仓换手惩罚 {plan.optimization.holding_penalty}。相关性按训练期日截面相关系数的绝对值取平均。</p>}
      <div className="rolling-scroll strategy-table" tabIndex={0}><table><thead><tr>
        <th>策略</th><th>IC 日 / 分组日</th><th>IC</th><th>Rank IC</th><th>日均双边换手</th><th>多空净收益</th><th>最大回撤</th><th>夏普</th>
      </tr></thead><tbody>{plan.strategies.map(s => <tr key={s.method} className={s.method === plan.weighting ? "chosen-method" : ""}>
        <td>{weightingNames[s.method]}</td><td>{s.valid_ic_days} / {s.portfolio_days}</td><td>{fmt(s.ic)}</td><td>{fmt(s.rank_ic)}</td>
        <td>{pct(s.turnover)}</td><td>{pct(s.net_return)}</td><td>{pct(s.drawdown)}</td><td>{fmt(s.sharpe)}</td>
      </tr>)}</tbody></table></div>
      <p>各策略使用相同的样本外信号和成本口径，按各自有效日汇总。{plan.strategies.some(s => !s.matched_dates) && "分组日期不一致，收益不可直接比较。"}权重调整率为相邻两段绝对权重差之和的一半，与每日持仓换手分开计算。</p>
    </>}
    <div className="rolling-pairs">
      <span>共同有效 <b>{paired.paired_days} 日</b></span>
      <span>等权 IC <b>{fmt(paired.before.ic)}</b></span>
      <span>滚动 IC <b>{fmt(paired.after.ic)}</b></span>
      <span>等权 / 滚动 Rank IC <b>{fmt(paired.before.rank_ic)} / {fmt(paired.after.rank_ic)}</b></span>
      {plan.same_portfolio_dates && plan.equal_net_return != null && net != null && <span>等权 / 滚动多空净收益 <b>{(100 * plan.equal_net_return).toFixed(2)}% / {(100 * net).toFixed(2)}%</b></span>}
    </div>
    <div className="rolling-scroll" tabIndex={0}><table>
      <thead><tr><th>训练期 · 有效日</th><th>隔离日</th><th>样本外 · 有效 IC 日</th>
        <th>成分 · 训练 {plan.weighting==="rolling_screen"?"Rank IC":"IC"} / 权重</th>{plan.strategies && <th>ICIR / 原始权重 / 平均绝对相关 / 训练换手</th>}<th>样本外 IC</th><th>Rank IC</th></tr></thead>
      <tbody>{folds.map(f => <tr key={f.test_start}>
        <td>{f.train_start} 至 {f.train_end}<br/>{f.valid_days} / {plan.training_window}{plan.strategies && <div>权重调整 {pct(f.weight_turnover)}</div>}</td>
        <td>{f.embargo}</td><td>{f.test_start} 至 {f.test_end}<br/>{f.valid_ic_days} / {f.test_days}</td>
        <td>{Object.entries(f.weights).map(([k,w]) => <div key={k}>{factorName(k)} · {fmt(f.mean_ic[k])} / <b>{(100*w).toFixed(2)}%</b> {f.selection?.factors.find(x=>x.key===k)?.reason}</div>)}</td>
        {plan.strategies && <td>{Object.keys(f.weights).map(k => <div key={k}>{fmt(f.icir?.[k] ?? null)} / {pct(f.icir_weights?.[k])} / {fmt(f.redundancy?.[k] ?? null)} / {pct(f.holding_turnover?.[k])}</div>)}</td>}
        <td>{fmt(f.ic_mean)}</td><td>{fmt(f.rank_ic_mean)}</td></tr>)}</tbody>
    </table></div>
    <p>按次日收益可用性排除 {plan.excluded_labels} 条信号。分组收益仅基于可核对收益的股票，无法模拟停牌成交。已实现的验证收益可进入后续训练，反复调参会削弱验证独立性。</p>
  </section>;
}
