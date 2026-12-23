import React from "react";
import { mixedNames } from "./research-config";

type Metric = number | null;
type Pair = { days:number; full_ic:Metric; variant_ic:Metric; delta_ic:Metric;
  full_bp:Metric; variant_bp:Metric; delta_bp:Metric };
export type Screening = {
  train_start:string; train_end:string; embargo:string; test_start:string; test_end:string;
  minimum_days:number; test_days:number; min_abs_rank_ic:number; max_correlation:number;
  selected:string[]; inverted:string[]; shortlist:Pair;
  factors:{ key:string; train_days:number; rank_ic:Metric; reason:string; peer:string|null;
    correlation:Metric; omission:Pair }[];
};
const fmt = (v:Metric, digits=4) => v == null ? "—" : v.toFixed(digits);
const columns = ["因子","训练日","训练 Rank IC","决策","对照项","相关度","配对日","原 Rank IC","剔除后","Δ Rank IC","Δ 毛收益 bp"];

function download(data:Screening) {
  const rows = data.factors.map(({key,train_days,rank_ic,reason,peer,correlation,omission:m}) =>
    [mixedNames[key],train_days,rank_ic,reason,peer && mixedNames[peer],correlation,m.days,
      m.full_ic,m.variant_ic,m.delta_ic,m.delta_bp,data.selected.includes(key) ?
        (data.inverted.includes(key) ? "反向":"正向") : "",data.train_start,data.train_end,data.test_start,data.test_end,m.full_bp,m.variant_bp]);
  const header = [...columns,"候选方向","训练开始","训练结束","验证开始","验证结束","原毛收益 bp","剔除后毛收益 bp"];
  const csv = [header,...rows].map(row=>row.join(",")).join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["\uFEFF",csv],{type:"text/csv;charset=utf-8"}));
  link.download = "因子筛选与边际贡献-"+data.test_start+".csv";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}

export function ScreeningPanel({data,apply,dynamic}:{dynamic?:boolean; data:Screening; apply?:(s:Screening)=>void}) {
  const s = data.shortlist;
  const names = data.selected.map(k=>(data.inverted.includes(k)?"反向":"正向")+mixedNames[k]);
  return <section className="mix-panel screening-results">
    <h3>智能因子筛选与边际贡献</h3>
    {dynamic && <p>原组合使用逐段筛选的实际权重。下列候选仅在首次验证前筛选一次，填入将切换为固定组合。未持有某项的日期按零贡献计算。</p>}
    <p>训练 {data.train_start} 至 {data.train_end} · 隔离 {data.embargo} · 验证 {data.test_start} 至 {data.test_end}</p>
    <p>中性化前按单项 |平均 Rank IC| 从高到低筛选，至少 {data.minimum_days} 个有效日，强度非零且 ≥ {data.min_abs_rank_ic}。
      与已选项的日均绝对秩相关须 ≤ {data.max_correlation}。候选方向由训练期确定。</p>
    <strong>等权候选（{names.length}/{data.factors.length}） {names.join("、") || "无因子满足条件"}</strong>
    {names.length > 0 && <p>原组合 → 等权候选 · 验证期配对 {s.days}/{data.test_days} 日 · Rank IC {fmt(s.full_ic)} → {fmt(s.variant_ic)}
      {" · "}日均多空毛收益 {fmt(s.full_bp,2)} → {fmt(s.variant_bp,2)} bp</p>}
    <div className="screen-table"><table><thead><tr>{columns.map(c=><th key={c}>{c}</th>)}</tr></thead>
      <tbody>{data.factors.map(({key,train_days,rank_ic,reason,peer,correlation,omission:m}) =>
        <tr key={key}><th>{mixedNames[key]}</th><td>{train_days}</td><td>{fmt(rank_ic)}</td><td>{reason}</td>
          <td>{peer ? mixedNames[peer] : "—"}</td><td>{fmt(correlation)}</td><td>{m.days}</td>
          <td>{fmt(m.full_ic)}</td><td>{fmt(m.variant_ic)}</td><td><b>{fmt(m.delta_ic)}</b></td><td>{fmt(m.delta_bp,2)}</td></tr>)}</tbody>
    </table></div>
    <p>Δ 为原组合减去剔除该项后的结果，正数表示该项提高了对应指标。固定股票样本和当期权重，剩余权重按绝对值之和归一，沿用原中性化。仅统计双方有效日，缺失显示为 —。毛收益为最高组减最低组，未扣费用，不代表账户盈亏。</p>
    <div className="mix-actions"><button type="button" className="secondary" onClick={()=>download(data)}>导出贡献 CSV</button>
    {apply && names.length > 0 && <button type="button" onClick={()=>apply(data)}>填入等权候选</button>}</div>
    {apply && names.length > 0 && <p>填入后需重新运行，减少因子可能扩大有效样本。查看验证结果后再调参需另留验证期。</p>}
  </section>;
}
