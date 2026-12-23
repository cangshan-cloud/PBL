"""Frozen training-only shortlist and paired fixed-weight signal attribution."""
from collections import defaultdict
from dataclasses import replace
from itertools import combinations
from math import ceil, isfinite
from statistics import fmean

from app.domain.neutralization import prepare_signal
from app.domain.research import _rank, pearson


def _select(indexed, by_day, train, params):
    keys = list(indexed)
    config = params["screening"]
    history = {k: [] for k in keys}
    pairs = {p: [] for p in combinations(keys, 2)}
    first = indexed[keys[0]]
    for day in train:
        sample = [s for s in by_day[day] if isfinite(first[s].forward_return)]
        if len(sample) < params["groups"]:
            continue
        returns = _rank([first[s].forward_return for s in sample])
        ranks = {k: _rank([indexed[k][s].factor for s in sample]) for k in keys}
        for k in keys:
            value = pearson(ranks[k], returns)
            if value is not None:
                history[k].append(value)
        for (a, b), values in pairs.items():
            rho = pearson(ranks[a], ranks[b])
            if rho is not None:
                values.append(abs(rho))

    minimum = max(60, ceil(.8 * len(train)))
    metrics = {k: fmean(v) if v else None for k, v in history.items()}
    selected, inversions, details = [], [], []
    for k in sorted(keys, key=lambda key: -abs(metrics[key] or 0)):
        ic = metrics[k]
        reverse = (k in params["inverted_factors"]) != ((ic or 0) < 0)
        reason, peer, peak = "入选", None, None
        if len(history[k]) < minimum:
            reason = "有效日不足"
        elif not ic or abs(ic) < config["min_abs_rank_ic"]:
            reason = "信号偏弱"
        else:
            for other in selected:
                values = pairs.get((k, other), pairs.get((other, k)))
                if len(values) < minimum:
                    reason, peer, peak = "共同日不足", other, None
                    break
                rho = fmean(values)
                if peak is None or rho > peak:
                    peak, peer = rho, other
            if peak is not None and peak > config["max_correlation"]:
                reason = "相关性过高"
        if reason == "入选":
            selected.append(k)
            if reverse:
                inversions.append(k)
        details.append(dict(key=k, train_days=len(history[k]), rank_ic=ic, reason=reason,
                            peer=peer, correlation=peak))
    return selected, inversions, details, minimum


def _metrics(items, groups):
    sample = [x for x in items if isfinite(x.forward_return)]
    if len(sample) < groups:
        return None
    ordered = sorted(sample, key=lambda x: (x.factor, x.symbol))
    returns = [x.forward_return for x in ordered]
    ic = pearson(_rank([x.factor for x in ordered]), _rank(returns))
    if ic is None:
        return None
    spread = fmean(returns[-(len(sample)//groups):]) - fmean(returns[:ceil(len(sample)/groups)])
    return ic, spread * 10000


def _paired(pairs):
    names = ("full_ic", "variant_ic", "delta_ic", "full_bp", "variant_bp", "delta_bp")
    result = dict.fromkeys(names)
    if pairs:
        for i, unit in enumerate(("ic", "bp")):
            full = fmean(a[i] for a, b in pairs)
            variant = fmean(b[i] for a, b in pairs)
            result.update({"full_"+unit: full, "variant_"+unit: variant, "delta_"+unit: full-variant})
    return dict(days=len(pairs), **result)


def analyze(indexed, common, dates, rows, params, scores, folds=None):
    keys = list(indexed)
    by_day, exposures, actual = defaultdict(list), defaultdict(list), defaultdict(list)
    for s in common:
        by_day[s[0]].append(s)
    dates = [d for d in dates if d >= common[0][0]]
    split = next((i for i, d in enumerate(dates) if str(d) >= params["validation_start_date"]), len(dates))
    if split < 2 or split == len(dates):
        raise ValueError("筛选需要训练期、隔离日及验证期")
    train, test = dates[:split-1], dates[split:]
    selected, inversions, details, minimum = _select(indexed, by_day, train, params)
    recommendation = {k: (-1 if k in params["inverted_factors"] else 1) *
                      (-1 if k in inversions else 1) for k in selected}
    for row in rows or ():
        if row.trade_date >= test[0]:
            exposures[row.trade_date].append(row)
    for x in scores:
        if x.trade_date >= test[0]:
            actual[x.trade_date].append(x)
    comparisons = defaultdict(list)
    first = indexed[keys[0]]
    for day in test:
        baseline = _metrics(actual[day], params["groups"])
        if baseline is None:
            continue
        weights = next(f["weights"] for f in folds if f["test_start"] <= str(day) <= f["test_end"]) if folds else dict.fromkeys(keys, 1.)
        variants = {k: {j: w for j, w in weights.items() if j != k} for k in keys}
        variants["shortlist"] = recommendation
        for name, w in variants.items():
            norm = sum(map(abs, w.values()))
            if not norm:
                continue
            # Keep the original universe, including unlabelled names, through OLS.
            items = [replace(first[s], factor=fmean(indexed[k][s].factor * v for k, v in w.items())
                             * (len(w) / norm)) for s in by_day[day]]
            adjusted, _ = prepare_signal(items, exposures[day], params, True)
            variant = _metrics(adjusted, params["groups"])
            if variant is not None:
                comparisons[name].append((baseline, variant))
    for item in details:
        item["omission"] = _paired(comparisons[item["key"]])
    return dict(**params["screening"], train_start=str(train[0]), train_end=str(train[-1]),
                embargo=str(dates[split-1]), test_start=str(test[0]), test_end=str(test[-1]),
                minimum_days=minimum, test_days=len(test), selected=selected, inverted=inversions,
                factors=details, shortlist=_paired(comparisons["shortlist"]))
