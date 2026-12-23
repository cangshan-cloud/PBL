"""Audit internal daily counts and series dates in a saved research result.

This checks arithmetic and alignment, not factor values or market-data provenance.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date
from itertools import combinations
from pathlib import Path
from statistics import fmean, pstdev, stdev

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.verify_reproducibility_export import load_verified_export


def _integer(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{label}: expected nonnegative integer")
    return value


def _number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label}: expected finite number")
    return float(value)


def _close(actual: object, expected: float, label: str) -> None:
    if not math.isclose(_number(actual, label), expected, rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError(f"{label}: arithmetic mismatch")


def _optional_close(actual: object, expected: float | None, label: str) -> None:
    if expected is None:
        if actual is not None:
            raise ValueError(f"{label}: expected null")
    else:
        _close(actual, expected, label)


def _dated_rows(value: object, label: str) -> tuple[list[dict], list[str]]:
    if not isinstance(value, list) or any(not isinstance(row, dict) or not isinstance(row.get("date"), str)
                                          for row in value):
        raise ValueError(f"{label}: invalid dated series")
    dates = [row["date"] for row in value]
    if dates != sorted(set(dates)):
        raise ValueError(f"{label}: dates are not unique and ordered")
    return value, dates


def _verify_ic_histogram(value: object, valid_ic: list[float]) -> None:
    """Check the ten fixed IC bins without invoking the research engine."""
    if not isinstance(value, list) or len(value) != 10 or any(not isinstance(row, dict) for row in value):
        raise ValueError("ic_histogram: expected ten bins")
    counts = [0] * 10
    for ic in valid_ic:
        if not -1 <= ic <= 1:
            raise ValueError("ic_series: IC outside correlation range")
        index = min(9, max(0, int((ic + 1.0) * 5 + 1e-12)))
        counts[index] += 1
    for index, row in enumerate(value):
        if set(row) != {"lower", "upper", "count"}:
            raise ValueError(f"ic_histogram[{index}]: unexpected fields")
        _close(row["lower"], round(-1 + index * 0.2, 1), f"ic_histogram[{index}].lower")
        _close(row["upper"], round(-0.8 + index * 0.2, 1), f"ic_histogram[{index}].upper")
        if _integer(row["count"], f"ic_histogram[{index}].count") != counts[index]:
            raise ValueError(f"ic_histogram[{index}].count: differs from daily IC series")


def _verify_component_ic_daily(result: dict, coverage_rows: list[dict]) -> dict[str, int]:
    composite = result.get("composite")
    if not isinstance(composite, dict) or not isinstance(composite.get("component_ic"), list):
        return {}
    components = composite["component_ic"]
    if not components or not any(isinstance(row, dict) and "daily" in row for row in components):
        return {}
    expected = {row["date"]: _integer(row.get("eligible_symbols"), f"{row['date']}.eligible_symbols")
                for row in coverage_rows if row.get("eligible_symbols", 0) > 0}
    factors: set[str] = set()
    for component in components:
        if not isinstance(component, dict) or not isinstance(component.get("factor"), str) or not component["factor"]:
            raise ValueError("component_ic: invalid factor")
        factor = component["factor"]
        if factor in factors:
            raise ValueError("component_ic: duplicate factor")
        factors.add(factor)
        daily, dates = _dated_rows(component.get("daily"), f"component_ic.{factor}.daily")
        if dates != list(expected):
            raise ValueError(f"component_ic.{factor}.daily: dates differ from common signal dates")
        values: list[float] = []
        ranks: list[float] = []
        for point in daily:
            day = point["date"]
            if _integer(point.get("observations"), f"component_ic.{factor}.{day}.observations") != expected[day]:
                raise ValueError(f"component_ic.{factor}.{day}.observations: differs from common coverage")
            for field, target in (("ic", values), ("rank_ic", ranks)):
                value = point.get(field)
                if value is not None:
                    measured = _number(value, f"component_ic.{factor}.{day}.{field}")
                    if not -1 <= measured <= 1 or expected[day] < 2:
                        raise ValueError(f"component_ic.{factor}.{day}.{field}: invalid correlation")
                    target.append(measured)
        if _integer(component.get("signal_date_count"), f"component_ic.{factor}.signal_date_count") != len(daily):
            raise ValueError(f"component_ic.{factor}.signal_date_count: differs from daily series")
        if _integer(component.get("valid_ic_dates"), f"component_ic.{factor}.valid_ic_dates") != len(values):
            raise ValueError(f"component_ic.{factor}.valid_ic_dates: differs from daily series")
        _optional_close(component.get("ic_mean"), fmean(values) if values else None, f"component_ic.{factor}.ic_mean")
        _optional_close(component.get("rank_ic_mean"), fmean(ranks) if ranks else None, f"component_ic.{factor}.rank_ic_mean")
    return {"component_ic_factors": len(factors), "component_ic_dates": len(expected)}


def verify_time_split_consistency(result: dict) -> dict[str, int]:
    """Reconcile saved split summaries with the full-range daily IC and coverage rows."""
    split = result.get("time_split")
    if not isinstance(split, dict):
        raise ValueError("time_split: missing split summary")
    daily, _ = _dated_rows(result.get("daily_coverage"), "daily_coverage")
    ic, _ = _dated_rows(result.get("ic_series"), "ic_series")
    ic_by_date = {row["date"]: row for row in ic}
    cutoff = split.get("validation_start_date")
    if not isinstance(cutoff, str):
        raise ValueError("time_split: missing validation start")
    try:
        if date.fromisoformat(cutoff).isoformat() != cutoff:
            raise ValueError("noncanonical date")
    except ValueError as exc:
        raise ValueError("time_split: invalid validation start date") from exc
    signal_dates = [row["date"] for row in daily if _integer(row.get("eligible_symbols"), "eligible_symbols") > 0]
    if any(row["eligible_symbols"] >= 2 and row["date"] not in ic_by_date for row in daily):
        raise ValueError("time_split: eligible cross-section has no IC point")
    earlier = [day for day in signal_dates if day < cutoff]
    later = [day for day in signal_dates if day >= cutoff]
    if len(earlier) < 3 or len(later) < 2:
        raise ValueError("time_split: insufficient signal dates")
    embargo = earlier[-1]
    if split.get("embargo_signal_date") != embargo:
        raise ValueError("time_split: embargo date differs from last pre-cutoff signal")
    if split.get("interpretation") != "retrospective_chronological_diagnostic_not_prospective_proof":
        raise ValueError("time_split: interpretation differs from research rule")

    summary = {}
    for name, dates in (("research", earlier[:-1]), ("validation", later)):
        saved = split.get(name)
        if not isinstance(saved, dict):
            raise ValueError(f"time_split.{name}: missing summary")
        selected = set(dates)
        if saved.get("start_date") != dates[0] or saved.get("end_date") != dates[-1]:
            raise ValueError(f"time_split.{name}: date bounds differ")
        count = sum(row["eligible_symbols"] for row in daily if row["date"] in selected)
        for field, expected in (("observation_count", count), ("signal_date_count", len(dates))):
            if _integer(saved.get(field), f"time_split.{name}.{field}") != expected:
                raise ValueError(f"time_split.{name}.{field}: count differs")
        points = [ic_by_date[day] for day in dates if day in ic_by_date]
        values = [_number(point["ic"], f"{point['date']}.ic") for point in points if point["ic"] is not None]
        ranks = [_number(point["rank_ic"], f"{point['date']}.rank_ic")
                 for point in points if point["rank_ic"] is not None]
        if _integer(saved.get("valid_ic_dates"), f"time_split.{name}.valid_ic_dates") != len(values):
            raise ValueError(f"time_split.{name}.valid_ic_dates: count differs")
        mean = fmean(values) if values else None
        deviation = (0.0 if max(values) - min(values) <= 1e-12 else pstdev(values)) if len(values) > 1 else None
        derived = {"ic_mean": mean, "rank_ic_mean": fmean(ranks) if ranks else None,
                   "icir": mean / deviation if mean is not None and deviation else None,
                   "ic_positive_ratio": sum(value > 0 for value in values) / len(values) if values else None}
        for field, expected in derived.items():
            actual = saved.get(field)
            if expected is None:
                if actual is not None:
                    raise ValueError(f"time_split.{name}.{field}: expected null")
            else:
                _close(actual, expected, f"time_split.{name}.{field}")
        summary[f"{name}_signal_dates"] = len(dates)
        summary[f"{name}_valid_ic_dates"] = len(values)
    return summary


def _verify_icir(plan, params, train, index, means, keys):
    """Independently verify capped weights via the budget optimality conditions."""
    fold = plan["folds"][index]
    previous = plan["folds"][index-1]["weights"] if index else {}
    history = plan["training_ic"]
    days = [d for d in train if all(history[d][k] is not None for k in keys)]
    scores = {}
    for k in keys:
        sd = pstdev(history[d][k] for d in days)
        ratio = means[k] / sd if sd > 1e-12 else None
        _optional_close(fold["icir"][k], ratio, "icir")
        scores[k] = ratio or 0.
    norm = sum(map(abs, scores.values()))
    if norm <= 1e-12:
        raise ValueError("icir: no informative factors")
    target = {k: v/norm for k, v in scores.items()}
    weights = fold["weights"]
    for k in keys:
        _close(fold["icir_weights"][k], target[k], "icir target")
    change = sum(abs(weights[k] - previous[k]) for k in keys)/2 if previous else None
    _optional_close(fold["weight_turnover"], change, "factor turnover")
    if plan["weighting"] == "rolling_icir":
        for k in keys:
            _close(weights[k], target[k], "icir weight")
        return
    cfg = plan["optimization"]
    if any(cfg[k] != params[k] for k in ("max_weight", "turnover_penalty", "correlation_penalty", "holding_penalty")):
        raise ValueError("optimization configuration mismatch")
    cap = cfg["max_weight"]
    inertia = cfg["turnover_penalty"] if previous else 0.
    redundancy = {k: [] for k in keys}
    pairs = list(combinations(keys, 2))
    if len(fold["correlations"]) != len(pairs):
        raise ValueError("correlation pair count")
    for j, (left, right) in enumerate(pairs):
        pair = fold["correlations"][j]
        if (pair["left"], pair["right"]) != (left, right):
            raise ValueError("correlation keys")
        values = [plan["training_correlations"][d][j] for d in days]
        if not all(0 <= v <= 1 for v in values):
            raise ValueError("correlation outside range")
        avg = fmean(values)
        _close(pair["mean_abs"], avg, "mean absolute correlation")
        redundancy[left].append(avg)
        redundancy[right].append(avg)
    _close(sum(map(abs, weights.values())), 1., "gross weight")
    lower, upper = -math.inf, math.inf
    for k in keys:
        penalty = fmean(redundancy[k])
        _close(fold["redundancy"][k], penalty, "redundancy")
        b = target[k] + inertia * previous.get(k, 0.)
        x = abs(weights[k])
        if x > cap + 1e-12 or weights[k] * (b or target[k]) < 0 or (not target[k] and x):
            raise ValueError("optimized weight cap or sign")
        if not target[k]:
            continue
        holding = 0.
        if cfg["holding_penalty"]:
            holding = _number(fold["holding_turnover"][k], "training turnover")
            if not 0 <= holding <= 4 or not 0 < fold["holding_transitions"] < len(train):
                raise ValueError("invalid training turnover")
        residual = abs(b) - (1 + inertia + cfg["correlation_penalty"] * penalty
                             + cfg["holding_penalty"] * holding) * x
        if x < cap - 1e-12:
            lower = max(lower, residual)
        if x > 1e-12:
            upper = min(upper, residual)
    if lower > upper + 1e-10:
        raise ValueError("optimized weights do not satisfy constrained minimum")


def _verify_dynamic(plan, params, train, index, valid):
    fold = plan["folds"][index]
    sel, keys = fold["selection"], params["factors"]
    config, minimum = params["screening"], max(60, math.ceil(.8 * len(train)))
    correlations = plan["training_rank_correlations"]
    if (len(train) < 60 or valid != fold["valid_days"] or sel["minimum_days"] != minimum
            or set(correlations) != set(plan["training_ic"])):
        raise ValueError("screening: invalid rolling history")
    histories = {k: [x for d in train if (x := plan["training_ic"][d][k]) is not None] for k in keys}
    means = {k: fmean(v) if v else None for k,v in histories.items()}
    pair_index = {frozenset(pair):i for i,pair in enumerate(combinations(keys,2))}
    ordered = sorted(keys, key=lambda k:-abs(means[k] or 0))
    if [item["key"] for item in sel["factors"]] != ordered:
        raise ValueError("screening: rolling priority mismatch")
    picks = []
    for item in sel["factors"]:
        k = item["key"]
        _optional_close(fold["mean_ic"][k], means[k], "screening.mean")
        _optional_close(item["rank_ic"], means[k], "screening.rank")
        reason, peer, peak = "入选", None, None
        if len(histories[k]) < minimum:
            reason = "有效日不足"
        elif not means[k] or abs(means[k]) < config["min_abs_rank_ic"]:
            reason = "信号偏弱"
        else:
            for other in picks:
                column = pair_index[frozenset((k,other))]
                rho = [x for d in train if (x := correlations[d][column]) is not None]
                if len(rho) < minimum:
                    reason, peer, peak = "共同日不足", other, None
                    break
                if peak is None or fmean(rho) > peak:
                    peak, peer = fmean(rho), other
            if peak is not None and peak > config["max_correlation"]:
                reason = "相关性过高"
        if reason == "入选":
            picks.append(k)
        _optional_close(item["correlation"], peak, "screening.correlation")
        if (item["reason"],item["peer"],item["train_days"]) != (reason,peer,len(histories[k])):
            raise ValueError("screening: rolling decision mismatch")
    prior = plan["folds"][index-1] if index else None
    previous = prior["selection"]["selected"] if prior else []
    inversions = [k for k in picks if (means[k] < 0) != (k in params["inverted_factors"])]
    if (sel["selected"] != picks or sel["inverted"] != inversions or sel["fallback"] != (not picks)
            or sel["entered"] != [k for k in picks if k not in previous]
            or sel["exited"] != [k for k in previous if k not in picks]):
        raise ValueError("screening: inconsistent rolling membership")
    for k in keys:
        expected = (math.copysign(1,means[k])/len(picks) if k in picks else 0) if picks else 1/len(keys)
        _close(fold["weights"][k], expected, "screening.weight")
    turnover = sum(abs(fold["weights"][k]-prior["weights"][k]) for k in keys)/2 if prior else None
    _optional_close(fold["weight_turnover"], turnover, "screening.turnover")


def verify_rolling_consistency(result: dict, params: dict) -> dict[str, int]:
    """Rebuild each fit from saved component ICs without invoking the engine."""
    plan = result.get("walk_forward")
    if not isinstance(plan, dict) or params.get("weighting") not in ("rolling_ic", "rolling_icir", "optimized", "rolling_screen") or "time_split" in result:
        raise ValueError("rolling_ic: inconsistent validation mode")
    if params["weighting"] != plan.get("weighting", "rolling_ic"):
        raise ValueError("rolling weight method mismatch")
    window, step = params["training_window"], params["rebalance_interval"]
    if not (20 <= window <= 252 and 1 <= step <= 60 and plan["training_window"] == window
            and plan["rebalance_interval"] == step and params["standardize"]):
        raise ValueError("rolling_ic: inconsistent fitting parameters")
    folds, history, keys = plan["folds"], plan["training_ic"], params["factors"]
    _, days = _dated_rows(result["daily_coverage"], "rolling_ic.coverage")
    if not days or len(folds) != math.ceil(len(days) / step):
        raise ValueError("rolling_ic: invalid fold count")
    embargo = folds[0]["embargo"]
    prefix = sorted(d for d in history if d < embargo)
    cutoff = params.get("validation_start_date")
    if len(prefix) != window or embargo >= days[0] or (cutoff and not embargo < cutoff <= days[0]):
        raise ValueError("rolling_ic: initial boundary mismatch")
    calendar = prefix + [embargo] + days
    for day in calendar:
        date.fromisoformat(day)
    daily = {r["date"]: r for r in result["ic_series"]}
    expected_history = set()
    for index, fold in enumerate(folds):
        offset = index * step
        train = calendar[offset:offset + window]
        test = days[offset:offset + step]
        expected_history.update(train)
        if (fold["train_start"], fold["train_end"], fold["embargo"], fold["test_start"],
                fold["test_end"], fold["test_days"]) != (
                train[0], train[-1], calendar[offset + window], test[0], test[-1], len(test)):
            raise ValueError("rolling_ic: overlapping or incorrect fold boundaries")
        if set(fold["weights"]) != set(keys) or set(fold["mean_ic"]) != set(keys):
            raise ValueError("rolling_ic: inconsistent components")
        valid = [history[d] for d in train if all(history[d][k] is not None for k in keys)]
        if params["weighting"] == "rolling_screen":
            _verify_dynamic(plan, params, train, index, len(valid))
        else:
            if len(valid) < math.ceil(window * .8) or len(valid) != fold["valid_days"]:
                raise ValueError("rolling_ic: insufficient or incorrect training coverage")
            means = {k: fmean(_number(r[k], "training IC") for r in valid) for k in keys}
            norm = sum(map(abs, means.values()))
            if norm <= 1e-12:
                raise ValueError("rolling_ic: zero norm")
            for k in keys:
                _close(fold["mean_ic"][k], means[k], "rolling_ic.mean")
                ic_weights = fold["weights"] if params["weighting"] == "rolling_ic" else fold["ic_weights"]
                _close(ic_weights[k], means[k] / norm, "rolling_ic.weight")
            if params["weighting"] != "rolling_ic":
                _verify_icir(plan, params, train, index, means, keys)
        for metric in ("ic", "rank_ic"):
            values = [daily[d][metric] for d in test if d in daily and daily[d][metric] is not None]
            if len(values) != fold["valid_" + metric + "_days"]:
                raise ValueError("rolling_ic: invalid test coverage")
            _optional_close(fold[metric + "_mean"], fmean(values) if values else None, "rolling_ic." + metric)
    if set(history) != expected_history:
        raise ValueError("rolling_ic: unexpected training dates")
    return {"rolling_folds": len(folds), "rolling_training_dates": len(history)}


def _verify_portfolio_risk(risk, spread, daily, group_returns):
    """Check the sample benchmark using exact quantile sizes and saved group NAVs."""
    points, dates = _dated_rows(risk["daily"], "portfolio_risk.daily")
    if dates != [r["date"] for r in spread] or risk["days"] != len(spread):
        raise ValueError("portfolio_risk: dates or count differ")
    if not spread:
        if risk["status"] != "no_group_days":
            raise ValueError("portfolio_risk: expected empty result")
        return
    if (risk["status"] != "ok" or risk["annualization"] != 252 or risk["risk_free_rate"] != 0
            or risk["benchmark_method"] != "daily_equal_weight_eligible_gross"):
        raise ValueError("portfolio_risk: unsupported methodology")
    counts = {row["date"]: row["eligible_symbols"] for row in daily}
    groups = len(group_returns)
    for i, row in enumerate(points):
        size = counts[row["date"]]
        _close(row["net_return"], spread[i]["net_return"], "portfolio_risk.net_return")
        returns = [group_returns[k][i] for k in range(1, groups + 1)]
        if None not in returns:
            edges = [(g * size + groups - 1) // groups for g in range(groups + 1)]
            avg = math.fsum(v * (edges[g+1] - edges[g]) for g, v in enumerate(returns)) / size
            _close(row["benchmark_return"], avg, "portfolio_risk.benchmark_return")
            _close(row["top_return"], returns[-1], "portfolio_risk.top_return")
        _close(row["active_return"], row["top_return"] - row["benchmark_return"], "portfolio_risk.active")

    def check_stats(values, vol, ratio):
        mean = fmean(values)
        sigma = math.sqrt(math.fsum((x - mean) ** 2 for x in values) / (len(values) - 1)) if len(values) > 1 else None
        sigma = 0. if sigma is not None and sigma <= 1e-15 else sigma
        _optional_close(vol, sigma * math.sqrt(252) if sigma is not None else None, "portfolio_risk.volatility")
        _optional_close(ratio, fmean(values) * math.sqrt(252) / sigma if sigma else None, "portfolio_risk.ratio")

    for key in ("net", "top", "benchmark"):
        item = risk[key]
        values = [r[key + "_return"] for r in points]
        nav = peak = 1.
        minimum = 0.
        high = start = low = recovery = None
        underwater = 0
        for r, value in zip(points, values):
            nav *= 1 + value
            if key != "net":
                _close(r[key + "_nav"], nav, "portfolio_risk.nav")
            if nav <= 0:
                if (item["status"] != "invalid_nav" or any(v is not None for k, v in item.items() if k != "status")
                        or any(p[key + "_drawdown"] is not None for p in points)):
                    raise ValueError("portfolio_risk: invalid NAV path")
                break
            if item["status"] == "invalid_nav":
                continue
            if nav >= peak:
                peak, high = nav, r["date"]
                if low and not recovery:
                    recovery = high
            drawdown = nav / peak - 1
            underwater += int(drawdown < 0)
            _close(r[key + "_drawdown"], drawdown, "portfolio_risk.drawdown")
            if drawdown < minimum:
                minimum, start, low, recovery = drawdown, high, r["date"], None
        else:
            if (item["status"], item["peak"], item["trough"], item["recovery"], item["underwater_days"]) != (
                    "ok", start, low, recovery, underwater):
                raise ValueError("portfolio_risk: inconsistent peak or recovery")
            _close(item["max_drawdown"], minimum, "portfolio_risk.max_drawdown")
            _close(item["total_return"], nav - 1, "portfolio_risk.total_return")
            check_stats(values, item["annual_volatility"], item["sharpe"])
    if risk["top"]["status"] == risk["benchmark"]["status"] == "ok":
        _close(risk["excess_return"], points[-1]["top_nav"] - points[-1]["benchmark_nav"], "portfolio_risk.excess")
        check_stats([p["active_return"] for p in points], risk["tracking_error"], risk["information_ratio"])
    elif any(risk[k] is not None for k in ("excess_return", "tracking_error", "information_ratio")):
        raise ValueError("portfolio_risk: invalid relative risk")


def verify_enhancement(sim, config):
    rows, data = sim["daily"], sim["enhancement"]
    cap, band = config["stock_cap_pct"] / 100, config["industry_band_pct"] / 100
    active = []
    for i, row in enumerate(rows):
        nav = row["index_close"] / rows[0]["index_close"]
        _close(row["index_nav"], nav, "index_nav")
        _close(row["excess_return"], row["equity"] / rows[0]["equity"] - nav, "excess_return")
        _close(row["industry_gap"], row["industry_weight"] - row["industry_reference"], "industry_gap")
        if i:
            prev = rows[i-1]
            active.append((row["equity"] - prev["equity"]) / prev["equity"]
                          - (row["index_close"] - prev["index_close"]) / prev["index_close"])
            _close(row["active_return"], active[-1], "active_return")
    scale = stdev(active) if len(active) > 1 else None
    _optional_close(data["tracking_error"], scale * math.sqrt(252) if scale is not None else None, "tracking_error")
    _optional_close(data["information_ratio"], fmean(active) * math.sqrt(252) / scale
                    if scale and scale > 1e-14 else None, "information_ratio")
    _close(data["index_return"], rows[-1]["index_nav"] - 1, "index_return")
    _close(data["excess_return"], sim["total_return"] - data["index_return"], "excess_return")
    _close(data["unconstrained_return"], rows[-1]["unconstrained_nav"] - 1, "unconstrained_return")
    if (sum(r["max_stock_weight"] > cap + 1e-12 for r in rows[1:]) != data["stock_breach_days"]
            or sum(abs(r["industry_gap"]) > band + 1e-12 for r in rows[1:]) != data["industry_breach_days"]):
        raise ValueError("enhancement: inconsistent breach count")
    if [t["date"] for t in data["targets"]] != [rows[i-1]["date"] for i, p in enumerate(rows) if p["rebalance"]]:
        raise ValueError("enhancement: target dates differ")
    for target in data["targets"]:
        weights = list(target["weights"].values())
        if any(not 0 <= w <= cap + 1e-12 for w in weights) or target["cash"] < 0:
            raise ValueError("enhancement: invalid target weight")
        _close(math.fsum(weights) + target["cash"], 1, "target_sum")


def verify_execution(sim, config, dates):
    """Reconcile the exported cash ledger independently of the matching engine."""
    if sim["config"] != config or [p["date"] for p in sim["daily"]] != dates or not dates:
        raise ValueError("execution: configuration or calendar mismatch")
    initial = cash = peak = config["capital"] * 100
    worst = 0.
    totals = dict(commission=0, stamp=0, slippage=0)
    fills = 0
    cursor = 0
    orders = sim["orders"]
    for point in sim["daily"]:
        day = point["date"]
        cash += round(_number(point["adjustment_cash"], "adjustment") * 100)
        bought = False
        while cursor < len(orders) and orders[cursor]["date"] == day:
            item = orders[cursor]
            cursor += 1
            sell = item["side"] == "卖出"
            q = _integer(item["filled"], "filled")
            if (item["side"] not in ("买入", "卖出") or (sell and bought)
                    or item["signal_date"] not in dates or item["signal_date"] >= day
                    or q > _integer(item["requested"], "requested")):
                raise ValueError("execution: invalid order sequence or size")
            bought |= not sell
            fills += int(q > 0)
            gross = round(_number(item["open"], "open") * 100) * q if q else 0
            _close(item["amount"], gross / 100, "amount")
            cash += gross if sell else -gross
            for key in totals:
                rate = config[key + "_bps"]
                cents = (gross * rate + 5000) // 10000
                if key == "commission" and q and rate:
                    cents = max(500, cents)
                if key == "stamp" and not sell:
                    cents = 0
                _close(item[key], cents / 100, key)
                totals[key] += cents
                cash -= cents
            if cash < 0:
                raise ValueError("execution: negative cash")
        _close(point["cash"], cash / 100, "cash")
        equity = cash + round(_number(point["market_value"], "market_value") * 100)
        _close(point["equity"], equity / 100, "equity")
        peak = max(equity, peak)
        worst = min(worst, equity / peak - 1)
        _close(point["drawdown"], equity / peak - 1, "drawdown")
    if cursor != len(orders) or fills != sim["filled_orders"]:
        raise ValueError("execution: unmatched orders")
    for key, cents in totals.items():
        _close(sim[key], cents / 100, key)
    _close(point["market_value"], sum(h["shares"] * h["close"] for h in sim["holdings"]), "holdings")
    _close(sim["max_drawdown"], worst, "max_drawdown")
    _close(sim["total_return"], equity / initial - 1, "total_return")
    if config.get("enhancement") or "enhancement" in sim:
        verify_enhancement(sim, config["enhancement"])
    return {"execution_days": len(dates), "execution_orders": cursor, "execution_fills": fills}


def verify_annual(result):
    points = result["ic_series"]
    daily = result.get("execution", {}).get("daily", [])
    rows = result["annual_breakdown"]
    if [r["year"] for r in rows] != sorted({p["date"][:4] for p in points}):
        raise ValueError("annual years mismatch")
    previous = None
    for row in rows:
        year = row["year"]
        signals = [p for p in points if p["date"][:4] == year]
        if len(signals) != row["days"]:
            raise ValueError("annual days mismatch")
        for key in ("ic", "rank_ic"):
            values = [p[key] for p in signals if p[key] is not None]
            if len(values) != row["valid_" + key]:
                raise ValueError("annual IC count mismatch")
            _optional_close(row[key], math.fsum(values) / len(values) if values else None, key)
        if daily:
            period = [p for p in daily if p["date"][:4] == year]
            start, end = previous or period[0], period[-1]
            earned = end["equity"] / start["equity"] - 1
            _close(row["account_return"], earned, "annual account")
            if "index_close" in end:
                ref = end["index_close"] / start["index_close"] - 1
                _close(row["index_return"], ref, "annual index")
                _close(row["excess"], earned - ref, "annual excess")
            previous = end
    return {"annual_periods": len(rows)}


def verify_screening(result, params):
    data = (result.get("composite") or {}).get("screening")
    config = params.get("screening")
    if data is None and config is None:
        return {}
    if not config or not data or any(data.get(k) != v for k, v in config.items()):
        raise ValueError("screening: missing or inconsistent thresholds")
    cutoff = params["validation_start_date"]
    if not data["train_start"] <= data["train_end"] < data["embargo"] < cutoff <= data["test_start"] <= data["test_end"]:
        raise ValueError("screening: invalid embargo")
    items = data["factors"]
    picks = [item["key"] for item in items if item["reason"] == "入选"]
    inverted = [item["key"] for item in items if item["reason"] == "入选" and
                ((item["key"] in params["inverted_factors"]) != (item["rank_ic"] < 0))]
    if (sorted(x["key"] for x in items) != sorted(params["factors"]) or picks != data["selected"]
            or inverted != data["inverted"] or (not picks and data["shortlist"]["days"])):
        raise ValueError("screening: inconsistent factors")
    for pair in [data["shortlist"], *(x["omission"] for x in items)]:
        days = _integer(pair["days"], "screening.days")
        if not 0 <= days <= data["test_days"]:
            raise ValueError("screening: invalid paired days")
        for unit in ("ic", "bp"):
            full, variant, delta = (pair[name+"_"+unit] for name in ("full", "variant", "delta"))
            if days:
                _close(delta, _number(full, unit)-_number(variant, unit), "screening.delta_"+unit)
            elif any(v is not None for v in (full, variant, delta)):
                raise ValueError("screening: metrics without pairs")
    return {"screened_factors": len(items), "selected_factors": len(picks)}


def verify_result_consistency(bundle_path: Path, *, require_v2: bool = False) -> dict[str, int]:
    bundle = load_verified_export(bundle_path, require_v2=require_v2)
    result = bundle["result"]
    daily, daily_dates = _dated_rows(result.get("daily_coverage"), "daily_coverage")
    ic, ic_dates = _dated_rows(result.get("ic_series"), "ic_series")
    long_short, long_short_dates = _dated_rows(result.get("long_short_series"), "long_short_series")
    expected_ic_dates: list[str] = []
    expected_group_dates: list[str] = []
    ic_by_date = {row["date"]: row for row in ic}
    candidate_total = eligible_total = zero_days = 0
    for row in daily:
        day = row["date"]
        candidates = _integer(row.get("candidate_symbols"), f"{day}.candidate_symbols")
        eligible = _integer(row.get("eligible_symbols"), f"{day}.eligible_symbols")
        excluded = _integer(row.get("excluded_symbols"), f"{day}.excluded_symbols")
        if candidates != eligible + excluded:
            raise ValueError(f"{day}: candidate/eligible/excluded counts differ")
        ratio = row.get("coverage_ratio")
        if candidates:
            _close(ratio, eligible / candidates, f"{day}.coverage_ratio")
        elif ratio is not None:
            raise ValueError(f"{day}.coverage_ratio: expected null for zero candidates")
        candidate_total += candidates
        eligible_total += eligible
        zero_days += eligible == 0

        ic_status = row.get("ic_status")
        group_status = row.get("group_status")
        if eligible == 0:
            expected_ic, expected_group = "no_observation", "no_observation"
        elif eligible == 1:
            expected_ic, expected_group = "insufficient_sample", "insufficient_sample"
        else:
            expected_ic_dates.append(day)
            point = ic_by_date.get(day)
            if point is None:
                raise ValueError(f"{day}: missing IC point for eligible cross-section")
            expected_ic = "valid" if point.get("ic") is not None else "constant_factor_or_return"
            if point.get("ic") is not None:
                _number(point["ic"], f"{day}.ic")
            if point.get("rank_ic") is not None:
                _number(point["rank_ic"], f"{day}.rank_ic")
            if group_status not in {"valid", "constant_factor", "insufficient_sample"}:
                raise ValueError(f"{day}.group_status: invalid for eligible cross-section")
            expected_group = group_status
            if group_status == "valid":
                expected_group_dates.append(day)
        if ic_status != expected_ic or group_status != expected_group:
            raise ValueError(f"{day}: IC/group status conflicts with eligible observations or IC point")

    if ic_dates != expected_ic_dates:
        raise ValueError("ic_series: dates differ from eligible cross-sections")
    valid_ic = [point["ic"] for point in ic if point["ic"] is not None]
    valid_rank_ic = [point["rank_ic"] for point in ic if point["rank_ic"] is not None]
    ic_mean = fmean(valid_ic) if valid_ic else None
    ic_std = (0.0 if max(valid_ic) - min(valid_ic) <= 1e-12 else pstdev(valid_ic)) if len(valid_ic) > 1 else None
    for field, expected in (
        ("ic_mean", ic_mean), ("ic_std", ic_std),
        ("rank_ic_mean", fmean(valid_rank_ic) if valid_rank_ic else None),
        ("icir", ic_mean / ic_std if ic_mean is not None and ic_std else None),
        ("ic_positive_ratio", sum(value > 0 for value in valid_ic) / len(valid_ic) if valid_ic else None),
    ):
        _optional_close(result.get(field), expected, field)
    _verify_ic_histogram(result.get("ic_histogram"), valid_ic)
    if long_short_dates != expected_group_dates:
        raise ValueError("long_short_series: dates differ from valid group dates")
    groups = result.get("group_nav")
    if not isinstance(groups, list):
        raise ValueError("group_nav: missing groups")
    group_ids = []
    group_daily_returns: dict[int, list[float | None]] = {}
    for group in groups:
        if not isinstance(group, dict):
            raise ValueError("group_nav: invalid group")
        group_ids.append(group.get("group"))
        _, dates = _dated_rows(group.get("points"), "group_nav.points")
        if dates != expected_group_dates:
            raise ValueError("group_nav: dates differ from valid group dates")
        previous_nav = 1.0
        daily_returns: list[float | None] = []
        for point in group["points"]:
            nav = _number(point.get("nav"), f"group_nav.{group['group']}.{point['date']}.nav")
            if previous_nav == 0:
                if nav != 0:
                    raise ValueError("group_nav: zero NAV cannot recover to a nonzero value")
                daily_returns.append(None)
            else:
                daily_returns.append(nav / previous_nav - 1.0)
            previous_nav = nav
        group_daily_returns[group["group"]] = daily_returns
    if group_ids != list(range(1, len(groups) + 1)):
        raise ValueError("group_nav: group IDs are not sequential")
    if expected_group_dates and len(groups) < 2:
        raise ValueError("group_nav: valid group dates require at least two groups")
    saved_group_returns = result.get("group_returns")
    if not isinstance(saved_group_returns, list) or any(not isinstance(item, dict) for item in saved_group_returns):
        raise ValueError("group_returns: invalid summary")
    expected_return_groups = group_ids if expected_group_dates else []
    if [item.get("group") for item in saved_group_returns] != expected_return_groups:
        raise ValueError("group_returns: group IDs differ from NAV series")
    for item in saved_group_returns:
        derived = group_daily_returns[item["group"]]
        if all(value is not None for value in derived):
            _close(item.get("mean_return"), fmean(derived), f"group_returns.{item['group']}.mean_return")
    for row in daily:
        if row["group_status"] == "valid" and row["eligible_symbols"] < len(groups):
            raise ValueError(f"{row['date']}: valid group has too few observations")
        if row["group_status"] == "constant_factor" and ic_by_date[row["date"]].get("ic") is not None:
            raise ValueError(f"{row['date']}: constant factor cannot have valid IC")

    gross_nav = net_nav = 1.0
    cost_bps = _number(result.get("transaction_cost_bps"), "transaction_cost_bps")
    group_return_dates_checked = 0
    for index, row in enumerate(long_short):
        day = row["date"]
        gross_return = _number(row.get("return"), f"{day}.return")
        if group_ids:
            bottom = group_daily_returns[1][index]
            top = group_daily_returns[len(groups)][index]
            if bottom is not None and top is not None:
                _close(gross_return, top - bottom, f"{day}.long_short_group_return")
                group_return_dates_checked += 1
        turnover = _number(row.get("turnover"), f"{day}.turnover")
        if turnover < 0 or cost_bps < 0:
            raise ValueError(f"{day}: negative turnover or transaction cost")
        cost = turnover * cost_bps / 10_000
        _close(row.get("cost"), cost, f"{day}.cost")
        net_return = gross_return - cost
        _close(row.get("net_return"), net_return, f"{day}.net_return")
        gross_nav *= 1 + gross_return
        net_nav *= 1 + net_return
        _close(row.get("nav"), gross_nav, f"{day}.nav")
        _close(row.get("net_nav"), net_nav, f"{day}.net_nav")
    gross_returns = [row["return"] for row in long_short]
    net_returns = [row["net_return"] for row in long_short]
    turnovers = [row["turnover"] for row in long_short]
    for field, expected in (
        ("long_short_mean", fmean(gross_returns) if gross_returns else None),
        ("long_short_net_mean", fmean(net_returns) if net_returns else None),
        ("long_short_total_return", gross_nav - 1.0 if long_short else None),
        ("long_short_net_total_return", net_nav - 1.0 if long_short else None),
        ("long_short_turnover", fmean(turnovers) if turnovers else None),
    ):
        _optional_close(result.get(field), expected, field)

    for field, expected in (("candidate_coverage", candidate_total), ("coverage", eligible_total),
                            ("zero_observation_days", zero_days),
                            ("group_skipped_constant_factor_days", sum(row["group_status"] == "constant_factor" for row in daily)),
                            ("group_skipped_insufficient_sample_days", sum(row["group_status"] == "insufficient_sample" for row in daily))):
        if _integer(result.get(field), field) != expected:
            raise ValueError(f"{field}: aggregate differs from daily coverage")
    if candidate_total:
        _close(result.get("coverage_ratio"), eligible_total / candidate_total, "coverage_ratio")
    elif result.get("coverage_ratio") is not None:
        raise ValueError("coverage_ratio: expected null for zero candidates")
    summary = {"daily_dates": len(daily_dates), "ic_dates": len(ic_dates),
               "group_dates": len(expected_group_dates), "eligible_observations": eligible_total,
               "group_return_dates_checked": group_return_dates_checked,
               "histogram_ic_count": len(valid_ic)}
    if "portfolio_risk" in result:
        _verify_portfolio_risk(result["portfolio_risk"], long_short, daily, group_daily_returns)
    summary.update(_verify_component_ic_daily(result, daily))
    task = bundle.get("task")
    parameters = task.get("parameters") if isinstance(task, dict) else None
    summary.update(verify_screening(result, parameters or {}))
    if "execution" in result or (parameters or {}).get("execution") is not None:
        summary.update(verify_execution(result["execution"], parameters["execution"], [x["date"] for x in daily]))
    if (parameters or {}).get("mode") == "historical_hs300":
        summary.update(verify_annual(result))
    declared_cutoff = parameters.get("validation_start_date") if isinstance(parameters, dict) else None
    if "walk_forward" in result or (parameters or {}).get("weighting") in ("rolling_ic", "rolling_icir", "optimized", "rolling_screen"):
        summary.update(verify_rolling_consistency(result, parameters or {}))
    elif "time_split" in result:
        if not isinstance(result["time_split"], dict) or declared_cutoff != result["time_split"].get("validation_start_date"):
            raise ValueError("time_split: cutoff differs from declared task parameter")
        summary.update(verify_time_split_consistency(result))
    elif declared_cutoff is not None:
        raise ValueError("time_split: declared task cutoff has no saved split summary")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reproducibility_json", type=Path)
    parser.add_argument("--require-v2", action="store_true", help="Reject legacy V1 bundles")
    args = parser.parse_args()
    try:
        print(json.dumps(verify_result_consistency(args.reproducibility_json,
                                                   require_v2=args.require_v2), ensure_ascii=False))
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        parser.exit(1, f"research result consistency failed: {exc}\n")


if __name__ == "__main__":
    main()
