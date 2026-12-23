"""Sequential one-step IC fitting. Only realized labels enter each training slice."""
from collections import defaultdict
from dataclasses import replace
from itertools import combinations
from math import ceil, isfinite, isnan
from statistics import fmean

from app.domain.screening import analyze, dynamic_fit
from app.domain.weight_optimizer import fit_icir, options, training_turnover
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


def _common_keys(indexed):
    maps = iter(indexed.values())
    common = set(next(maps))
    for mapping in maps:
        common.intersection_update(mapping)
    return sorted(common)


def walk_forward(components, rows, positions, params, *, signals=None):
    keys = list(components)
    indexed = {k: _transform(v, params) for k, v in components.items()}
    common = _common_keys(indexed)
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
    method = params.get("weighting", "rolling_ic")
    dynamic = method == "rolling_screen"
    rank_cache = {}
    config = options(params, len(keys)) if method == "optimized" else None
    enhanced = method in ("rolling_icir", "optimized")
    history, folds, weighted, equal = {}, [], [], []
    pair_history, alternatives, holdings = {}, {}, {}
    if enhanced:
        alternatives["ic_weights"] = []
    if config:
        alternatives["icir_weights"] = []
    for i in range(first, len(days), step):
        train, test = days[i-window-1:i-1], days[i:i+step]
        if dynamic:
            fit = dynamic_fit(indexed, by_day, train, params, rank_cache, folds[-1] if folds else None)
            history.update({d: rank_cache[d][0] for d in train})
        else:
            for day in train:
                if day in history:
                    continue
                sample = [s for s in by_day[day] if isfinite(indexed[keys[0]][s].forward_return)]
                returns = [indexed[keys[0]][s].forward_return for s in sample]
                history[day] = {k: pearson([indexed[k][s].factor for s in sample], returns)
                                if len(sample) >= 2 else None for k in keys}
                if config and all(v is not None for v in history[day].values()):
                    cross = {k: [indexed[k][s].factor for s in sample] for k in keys}
                    pair_history[day] = {(a, b): abs(pearson(cross[a], cross[b])) for a, b in combinations(keys, 2)}
                    groups = params["groups"]
                    if config["holding_penalty"] and len(sample) >= groups:
                        holdings[day] = {}
                        for k in keys:
                            ordered = sorted(sample, key=lambda s: (indexed[k][s].factor, s[1]))
                            holdings[day][k] = ({s[1] for s in ordered[:ceil(len(sample)/groups)]},
                                                {s[1] for s in ordered[-(len(sample)//groups):]})
            fit = fit_weights(train, history, keys)
            if config and config["holding_penalty"]:
                fit.update(training_turnover(train, holdings, keys))
            if enhanced:
                valid = [d for d in train if all(v is not None for v in history[d].values())]
                correlations = {p: fmean(pair_history[d][p] for d in valid)
                                for p in combinations(keys, 2)} if config else {}
                fit_icir(fit, [history[d] for d in valid], keys, folds[-1]["weights"] if folds else None,
                         config, correlations)
        folds.append({"train_start": str(train[0]), "train_end": str(train[-1]),
                      "embargo": str(days[i-1]), "test_start": str(test[0]),
                      "test_end": str(test[-1]), "test_days": len(test), **fit})
        for day in test:
            for s in by_day[day]:
                source = indexed[keys[0]][s]
                weighted.append(replace(source, factor=sum(indexed[k][s].factor * fit["weights"][k] for k in keys)))
                equal.append(replace(source, factor=fmean(indexed[k][s].factor for k in keys)))
                for name, items in alternatives.items():
                    items.append(replace(source, factor=sum(indexed[k][s].factor * fit[name][k] for k in keys)))

    # Fit exposure controls before masking missing t+1 labels, on both arms.
    scores, controls = prepare_signal(weighted, rows, params, True)
    if signals is not None:
        signals.extend(scores)
    reference, _ = prepare_signal(equal, rows, params, True)
    if controls:
        controls = (_labeled(controls[0]), controls[1])
    oos = {k: _labeled([x for x in m.values() if x.trade_date >= days[first]]) for k, m in indexed.items()}
    screening = analyze(indexed, common, days, rows, params, scores, folds) if params.get("screening") else None
    del indexed, common, by_day
    _, diag = combine_factor_observations(oos, dict.fromkeys(keys, 1.), winsorize=False, standardize=False)
    if screening:
        diag["screening"] = screening
    clip = params.get("winsorize", True)
    diag.update(method=method, weights={}, component_preprocessing={
        "winsorize": clip, "standardize": True, "method": "MAD" if clip else "none",
        "mad_scale": params.get("mad_scale", 3.) if clip else None})
    base = evaluate(_labeled(reference), params["groups"], winsorize=False, standardize=False,
                    transaction_cost_bps=params["transaction_cost_bps"])
    plan = {"training_window": window, "rebalance_interval": step, "folds": folds,
            "training_ic": {str(day): values for day, values in history.items()},
            "excluded_labels": len(scores) - diag["common_coverage"]}
    if dynamic:
        plan.update(weighting=method, training_rank_correlations={
            str(d): [pairs.get(pair) for pair in combinations(keys, 2)]
            for d, (_, pairs) in rank_cache.items()})
    if enhanced:
        plan.update(weighting=method, optimization=config)
        if config:
            plan["training_correlations"] = {str(d): list(pairs.values()) for d, pairs in pair_history.items()}
        plan["strategies"] = [_strategy("equal", base, base)]
        for name, items in alternatives.items():
            signals, _ = prepare_signal(items, rows, params, True)
            comparison = evaluate(_labeled(signals), params["groups"], winsorize=False, standardize=False,
                                  transaction_cost_bps=params["transaction_cost_bps"])
            plan["strategies"].append(_strategy("rolling_ic" if name == "ic_weights" else "rolling_icir",
                                                comparison, base))
    return _labeled(scores), controls, diag, plan, base


def _strategy(method, result, base):
    risk = result["portfolio_risk"].get("net", {})
    return {"method": method, "ic": result["ic_mean"], "rank_ic": result["rank_ic_mean"],
            "valid_ic_days": sum(r["ic"] is not None for r in result["ic_series"]),
            "portfolio_days": len(result["long_short_series"]),
            "matched_dates": [p["date"] for p in result["long_short_series"]] ==
                             [p["date"] for p in base["long_short_series"]],
            "turnover": result["long_short_turnover"], "net_return": risk.get("total_return"),
            "drawdown": risk.get("max_drawdown"), "sharpe": risk.get("sharpe")}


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
    if "strategies" in plan:
        plan["strategies"].append(_strategy(plan["weighting"], result, base))
    result["walk_forward"] = plan


def historical_walk_forward(components, calendar, members, params, rows, signals=None):
    """Fit on roster days only. The post-year calendar supplies the final label."""
    dates = sorted(members)
    if not dates or [day for day in calendar if dates[0] <= day <= dates[-1]] != dates:
        raise ValueError("历史股票池缺少市场日成分，无法滚动训练")
    positions = {day: i for i, day in enumerate(calendar)}
    scores, controls, diagnostics, plan, base = walk_forward(
        components, rows, positions, {**params, "end_date": str(dates[-1])}, signals=signals)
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
    return scores, controls, diagnostics, plan, base



def historical_scores(components, calendar, members, params, rows, *, signals=None):
    controlled = params.get("neutralization", "none") != "none"
    if controlled:
        available = {(r.trade_date, r.symbol) for r in rows}
        components = {k: [x for x in items if (x.trade_date, x.symbol) in available]
                      for k, items in components.items()}
    if params.get("weighting", "equal") != "equal":
        return historical_walk_forward(components, calendar, members, params, rows, signals)
    if len(components) == 1:
        items = next(iter(components.values()))
        if controlled:
            scores, (baseline, info) = prepare_signal(items, rows, params, False)
            controls = (_labeled(baseline), info)
        else:
            scores = list(_transform(items, params).values())
            controls = None
        if signals is not None:
            signals.extend(scores)
        return _labeled(scores), controls, None, None, None
    weights = dict.fromkeys(components, 1 / len(components))
    custom = params.get("factor_set") == "custom"
    if not custom and not controlled and signals is None:
        scores, diag = combine_factor_observations(components, weights)
        return scores, None, diag, None, None

    # Preserve suspended next-day securities in both standardization and OLS.
    indexed = {k: _transform(items, params) for k, items in components.items()}
    common = _common_keys(indexed)
    first = next(iter(indexed.values()))
    equal = [replace(first[s], factor=fmean(m[s].factor for m in indexed.values())) for s in common]
    scores, controls = prepare_signal(equal, rows, params, True)
    if signals is not None:
        signals.extend(scores)
    if not controlled and not custom:
        # Keep the original conditional IC series unchanged when execution is enabled.
        labeled, diag = combine_factor_observations({k: _labeled(v) for k, v in components.items()}, weights)
        return labeled, None, diag, None, None
    if controls:
        baseline, info = controls
        controls = (_labeled(baseline), info)
    labeled_components = {k: _labeled(m.values()) for k, m in indexed.items()}
    screening = analyze(indexed, common, sorted(members), rows, params, scores) if params.get("screening") else None
    del indexed, first, common
    _, diag = combine_factor_observations(labeled_components, weights, winsorize=False, standardize=False)
    if screening:
        diag["screening"] = screening
    diag["component_preprocessing"] = dict(winsorize=True, standardize=True, method="MAD", mad_scale=3.)
    return _labeled(scores), controls, diag, None, None


def add_historical_controls(result, controls, report, groups):
    if controls:
        baseline, info = controls
        raw = evaluate(baseline, groups, winsorize=False, standardize=False, transaction_cost_bps=10.)
        info.update(paired_summary(raw, result))
        result["neutralization"] = info
        result["historical_exposures"] = report
        result["preprocessing"] = {**result["preprocessing"], "neutralization": info["mode"]}
