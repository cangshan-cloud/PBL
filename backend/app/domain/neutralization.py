"""Daily equal-weight least squares on industry indicators and/or log market cap."""
from collections import defaultdict
from dataclasses import replace
from decimal import Context, Decimal
from math import fsum, isfinite, log, sqrt
from statistics import fmean

from app.domain.research import Observation, PriceRow, pearson, preprocess_observations

SYNTHETIC_SHA256 = "3cfc0fe8a5dfa2f1c7223e8f5cd02098f4798837f18dbf77251bf6a22cfe6e69"
LABELS = {"none": "", "industry": "行业中性化", "size": "市值中性化", "industry_size": "行业与市值联合中性化"}

MODES = {
    "none": (),
    "industry": ("industry",),
    "size": ("total_mv",),
    "industry_size": ("industry", "total_mv"),
}


def check_exposures(mode: str, columns: set[str]) -> None:
    if mode not in MODES:
        raise ValueError("不支持的中性化模式")
    missing = [field for field in MODES[mode] if field not in columns]
    if missing:
        raise ValueError("中性化缺少字段 " + ", ".join(missing) + "，请更换数据版本或关闭中性化")


def neutralize(observations: list[Observation], rows: list[PriceRow], mode: str,
               *, standardize: bool, portable_log: bool = False) -> tuple[list[Observation], dict]:
    """Residualize a preprocessed signal. Never fill missing exposures across dates."""
    if mode not in MODES or mode == "none":
        raise ValueError("请选择有效的中性化模式")
    industry = "industry" in MODES[mode]
    size = "total_mv" in MODES[mode]
    if not observations:
        raise ValueError("没有可用于中性化的信号日观测，请检查窗口及样本范围")
    # Keep archived studies on their original libm path. New PIT studies need
    # bit-identical log exposures across macOS and Linux before the OLS fit.
    context = Context(prec=28)
    size_log = (lambda value: float(context.ln(Decimal.from_float(value)))) if portable_log else log
    lookup = {(r.trade_date, r.symbol): r for r in rows}
    days = defaultdict(list)
    for item in observations:
        days[item.trade_date].append(item)
    output, diagnostics = [], []
    for day, items in sorted(days.items()):
        groups = defaultdict(list)
        x, y = [], []
        for i, item in enumerate(items):
            row = lookup.get((day, item.symbol))
            label = (row.industry or "").strip() if row else ""
            if row is None or (industry and label.lower() in {"", "na", "n/a", "null", "none", "nan", "-", "未知"}):
                raise ValueError(f"{day} {item.symbol} 缺少信号日中性化数据或行业分类")
            if size and (not row.total_mv or row.total_mv <= 0 or not isfinite(row.total_mv)):
                raise ValueError(f"{day} {item.symbol} 中性化要求当日总市值 total_mv 为正数")
            groups[label if industry else ""].append(i)
            x.append(size_log(row.total_mv) if size else 0.0)
            y.append(item.factor)
        raw_logs = x.copy() if size else None
        df = len(items) - len(groups) - int(size)
        if df <= 0:
            raise ValueError(f"{day} 中性化自由度不足，请扩大证券样本或减少控制变量")
        # Within-group centering projects out the intercept or the industry indicators.
        scale = max(map(abs, y)) or 1.0
        y = [v / scale for v in y]
        for indices in groups.values():
            # Subtract a local reference first to reduce cancellation in narrow cap ranges.
            ref = x[indices[0]]
            for i in indices:
                x[i] -= ref
            mx, my = fmean(x[i] for i in indices), fmean(y[i] for i in indices)
            for i in indices:
                x[i] -= mx
                y[i] -= my
        xx = fsum(v * v for v in x)
        if size and xx <= len(items) * 1e-24:
            raise ValueError(f"{day} 对数市值无独立截面变动，无法估计市值暴露")
        slope = fsum(a * b for a, b in zip(x, y)) / xx if size else 0.0
        residual = [b - slope * a for a, b in zip(x, y)]
        if max(map(abs, residual)) <= 1e-12:
            residual = [0.0] * len(items)
        norm = sqrt(fsum(r * r for r in residual) / len(items))
        scores = [r / norm if standardize and norm else r * scale for r in residual]
        if not all(map(isfinite, scores)):
            raise ValueError(f"{day} 中性化结果超出数值范围")
        output.extend(replace(item, factor=value) for item, value in zip(items, scores))
        diagnostics.append({
            "date": day.isoformat(), "observations": len(items), "residual_df": df,
            "industry_count": len(groups) if industry else None,
            "singleton_count": sum(len(g) == 1 for g in groups.values()) if industry else 0,
            "max_abs_group_mean": max(abs(fmean(scores[i] for i in g)) for g in groups.values()),
            "log_size_correlation": pearson(scores, raw_logs) if size else None,
            "zero_residual": not norm,
        })
    return output, {"mode": mode, "method": "daily_equal_weight_ols_v1", "daily": diagnostics,
                    "standardize_residual": standardize}


def prepare_signal(observations, rows, parameters, composite):
    mode = parameters.get("neutralization", "none")
    if mode == "none":
        return observations, None
    baseline = observations if composite else preprocess_observations(
        observations, winsorize=parameters.get("winsorize", True), standardize=False,
        mad_scale=parameters.get("mad_scale", 3.0))
    adjusted, info = neutralize(baseline, rows, mode, standardize=parameters.get("standardize", True),
                                portable_log=parameters.get("factor_set", "price") != "price")
    info["target"] = "composite" if composite else "single"
    return adjusted, (baseline, info)


def paired_summary(before: dict, after: dict) -> dict:
    """Use only dates for which both measures exist before and after adjustment."""
    fields = ("ic", "rank_ic")
    pre = {row["date"]: row for row in before["ic_series"]}
    pairs = [(pre[r["date"]], r) for r in after["ic_series"] if r["date"] in pre
             and all(r[k] is not None and pre[r["date"]][k] is not None for k in fields)]
    return {"paired_days": len(pairs), **{
        side: {key: fmean(pair[i][key] for pair in pairs) if pairs else None for key in fields}
        for i, side in enumerate(("before", "after"))}}
