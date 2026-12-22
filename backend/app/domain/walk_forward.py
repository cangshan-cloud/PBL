"""Sequential one-step IC fitting. Only realized labels enter each training slice."""
from collections import defaultdict
from dataclasses import replace
from math import ceil, isfinite, isnan
from statistics import fmean

from app.domain.composite import combine_factor_observations
from app.domain.neutralization import paired_summary, prepare_signal
from app.domain.research import evaluate, pearson, preprocess_observations


def fit_weights(days, history, keys):
    valid = [history[d] for d in days if d in history and all(
        history[d][k] is not None for k in keys)]
    if len(valid) < ceil(len(days) * 0.8):
        raise ValueError(f"{days[0]} 至 {days[-1]} 共同有效 IC 仅 {len(valid)} 天，低于训练窗口的 80%")
    means = {k: fmean(v[k] for v in valid) for k in keys}
    norm = sum(map(abs, means.values()))
    if norm <= 1e-12:
        raise ValueError(f"{days[-1]} 各成分平均 IC 均接近零，无法确定权重")
    return {"valid_days": len(valid), "mean_ic": means,
            "weights": {k: v / norm for k, v in means.items()}}


def _labeled(items):
    return [x for x in items if not isnan(x.forward_return)]


def _transform(items, params):
    scores = preprocess_observations(items, winsorize=params.get("winsorize", True),
                                    standardize=True, mad_scale=params.get("mad_scale", 3.0))
    # Constant sections carry no signal. Never inject their raw scale into a z-score sum.
    daily = defaultdict(set)
    for x in scores:
        daily[x.trade_date].add(x.factor)
    return {(x.trade_date, x.symbol): x if len(daily[x.trade_date]) > 1 else replace(x, factor=0.)
            for x in scores}


def walk_forward(components, rows, positions, params):
    keys = list(components)
    indexed = {k: _transform(v, params) for k, v in components.items()}
    common = sorted(set.intersection(*(set(m) for m in indexed.values())))
    if not common:
        raise ValueError("成分因子没有共同信号")
    by_day = defaultdict(list)
    for key in common:
        by_day[key[0]].append(key)
    # Advance on market dates even when all selected securities are missing.
    days = [d for d in sorted(positions)[:-1] if d >= common[0][0]
            and (not params.get("end_date") or d.isoformat() <= params["end_date"])]
    window, step = params["training_window"], params["rebalance_interval"]
    cutoff = params.get("validation_start_date")
    first = next((i for i, d in enumerate(days) if d.isoformat() >= cutoff), len(days)) if cutoff else window + 1
    if first < window + 1 or first >= len(days):
        raise ValueError(f"历史不足，需在首个样本外信号前保留 {window} 个训练日和 1 个隔离日，并提供次日行情")
    history, folds, weighted, equal = {}, [], [], []
    for i in range(first, len(days), step):
        train, test = days[i-window-1:i-1], days[i:i+step]
        for day in train:
            if day in history:
                continue
            sample = [s for s in by_day[day] if isfinite(indexed[keys[0]][s].forward_return)]
            returns = [indexed[keys[0]][s].forward_return for s in sample]
            history[day] = {k: pearson([indexed[k][s].factor for s in sample], returns)
                            if len(sample) >= 2 else None for k in keys}
        fit = fit_weights(train, history, keys)
        folds.append({"train_start": str(train[0]), "train_end": str(train[-1]),
                      "embargo": str(days[i-1]), "test_start": str(test[0]),
                      "test_end": str(test[-1]), "test_days": len(test), **fit})
        for day in test:
            for s in by_day[day]:
                source = indexed[keys[0]][s]
                weighted.append(replace(source, factor=sum(indexed[k][s].factor * fit["weights"][k] for k in keys)))
                equal.append(replace(source, factor=fmean(indexed[k][s].factor for k in keys)))

    # Fit exposure controls before masking missing t+1 labels, on both arms.
    scores, controls = prepare_signal(weighted, rows, params, True)
    reference, _ = prepare_signal(equal, rows, params, True)
    if controls:
        controls = (_labeled(controls[0]), controls[1])
    oos = {k: _labeled([x for x in m.values() if x.trade_date >= days[first]]) for k, m in indexed.items()}
    _, diag = combine_factor_observations(oos, dict.fromkeys(keys, 1.), winsorize=False, standardize=False)
    clip = params.get("winsorize", True)
    diag.update(method="rolling_ic", weights={}, component_preprocessing={
        "winsorize": clip, "standardize": True, "method": "MAD" if clip else "none",
        "mad_scale": params.get("mad_scale", 3.) if clip else None})
    base = evaluate(_labeled(reference), params["groups"], winsorize=False, standardize=False,
                    transaction_cost_bps=params["transaction_cost_bps"])
    plan = {"training_window": window, "rebalance_interval": step, "folds": folds,
            "training_ic": {str(day): values for day, values in history.items()},
            "excluded_labels": len(scores) - diag["common_coverage"]}
    return _labeled(scores), controls, diag, plan, base


def summarize(plan, base, result):
    ordered = iter(result["ic_series"])
    row = next(ordered, None)
    for fold in plan["folds"]:
        values = []
        while row and row["date"] <= fold["test_end"]:
            values.append(row)
            row = next(ordered, None)
        for key in ("ic", "rank_ic"):
            valid = [x[key] for x in values if x[key] is not None]
            fold[key + "_mean"] = fmean(valid) if valid else None
            fold["valid_" + key + "_days"] = len(valid)
    plan["paired"] = paired_summary(base, result)
    plan["equal_net_return"] = base["long_short_net_total_return"]
    plan["same_portfolio_dates"] = ([x["date"] for x in base["long_short_series"]] ==
                                    [x["date"] for x in result["long_short_series"]])
    result["walk_forward"] = plan


def historical_walk_forward(components, calendar, members, params):
    """Fit on roster days only. The post-year calendar supplies the final label."""
    dates = sorted(members)
    if not dates or [day for day in calendar if dates[0] <= day <= dates[-1]] != dates:
        raise ValueError("历史股票池缺少市场日成分，无法滚动训练")
    if params.get("neutralization", "none") != "none":
        raise ValueError("历史包缺少行业和市值暴露")
    positions = {day: i for i, day in enumerate(calendar)}
    scores, _, diagnostics, plan, base = walk_forward(
        components, [], positions, {**params, "end_date": str(dates[-1])})
    changes = []
    for previous, day in zip(dates, dates[1:]):
        added, removed = members[day] - members[previous], members[previous] - members[day]
        if added or removed:
            changes.append({"date": str(day), "previous_date": str(previous),
                            "added": sorted(added), "removed": sorted(removed)})
    plan["universe"] = {
        "roster_days": len(dates), "unique_members": len(set.union(*members.values())),
        "candidate_count": sum(map(len, members.values())), "changes": changes,
        "oos_members": len({x.symbol for x in scores}),
    }
    return scores, diagnostics, plan, base
