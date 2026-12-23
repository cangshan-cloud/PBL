"""Transparent multi-factor alignment and weighted composition."""

from __future__ import annotations

import math
from collections import defaultdict
from statistics import fmean

from app.domain.research import Observation, _rank, pearson, preprocess_observations


def combine_factor_observations(
    components: dict[str, list[Observation]],
    weights: dict[str, float],
    *,
    winsorize: bool = True,
    standardize: bool = True,
    mad_scale: float = 3.0,
) -> tuple[list[Observation], dict]:
    if len(components) < 2:
        raise ValueError("composite research requires at least two factors")
    if set(components) != set(weights):
        raise ValueError("component factors and weights must match")
    if any(not math.isfinite(weight) or weight < 0 for weight in weights.values()):
        raise ValueError("factor weights must be finite and non-negative")
    total_weight = sum(weights.values())
    if not math.isfinite(total_weight) or total_weight <= 0:
        raise ValueError("factor weights must have a finite positive sum")
    for factor_key, values in components.items():
        for item in values:
            if not math.isfinite(item.factor) or not math.isfinite(item.forward_return):
                raise ValueError(f"non-finite factor observation: {factor_key} {item.trade_date} {item.symbol}")
    normalized_weights = {key: value / total_weight for key, value in weights.items()}
    processed = {
        key: preprocess_observations(
            values,
            winsorize=winsorize,
            standardize=standardize,
            mad_scale=mad_scale,
        )
        for key, values in components.items()
    }
    indexed = {}
    for factor_key, values in processed.items():
        by_key = {}
        for item in values:
            item_key = (item.trade_date, item.symbol)
            if item_key in by_key:
                raise ValueError(f"duplicate factor observation: {factor_key} {item.trade_date} {item.symbol}")
            by_key[item_key] = item
        indexed[factor_key] = by_key
    maps = iter(indexed.values())
    common_keys = set(next(maps))
    for mapping in maps:
        common_keys.intersection_update(mapping)
    if not common_keys:
        raise ValueError("selected factors have no common observations")
    ordered_keys = sorted(common_keys)
    factor_keys = list(components)

    combined: list[Observation] = []
    for item_key in ordered_keys:
        source = indexed[factor_keys[0]][item_key]
        if not math.isfinite(source.forward_return) or any(
            not math.isclose(indexed[key][item_key].forward_return, source.forward_return,
                             rel_tol=0, abs_tol=1e-12)
            for key in factor_keys[1:]
        ):
            raise ValueError(f"component forward returns disagree: {item_key[0]} {item_key[1]}")
        factor_value = sum(indexed[key][item_key].factor * normalized_weights[key] for key in indexed)
        if not math.isfinite(factor_value):
            raise ValueError(f"non-finite combined factor observation: {item_key[0]} {item_key[1]}")
        combined.append(Observation(source.trade_date, source.symbol, factor_value, source.forward_return))

    matrix: list[dict] = []
    aligned_by_date: dict[object, list[tuple[object, str]]] = defaultdict(list)
    for trade_date, symbol in ordered_keys:
        aligned_by_date[trade_date].append((trade_date, symbol))
    component_ic: list[dict] = []
    for factor_key in factor_keys:
        ic_values: list[float] = []
        rank_ic_values: list[float] = []
        daily: list[dict] = []
        for trade_date, keys in aligned_by_date.items():
            factors = [indexed[factor_key][key].factor for key in keys]
            returns = [indexed[factor_key][key].forward_return for key in keys]
            ic = pearson(factors, returns)
            rank_ic = pearson(_rank(factors), _rank(returns)) if len(keys) >= 2 else None
            daily.append({"date": trade_date.isoformat(), "ic": ic, "rank_ic": rank_ic, "observations": len(keys)})
            if ic is not None:
                ic_values.append(ic)
            if rank_ic is not None:
                rank_ic_values.append(rank_ic)
        component_ic.append({
            "factor": factor_key,
            "ic_mean": fmean(ic_values) if ic_values else None,
            "rank_ic_mean": fmean(rank_ic_values) if rank_ic_values else None,
            "valid_ic_dates": len(ic_values),
            "signal_date_count": len(aligned_by_date),
            "daily": daily,
        })
    # Build one cross-section at a time, reusing the symmetric half of the matrix.
    pairs = {(left, right): [] for i, left in enumerate(factor_keys) for right in factor_keys[i:]}
    for keys in aligned_by_date.values():
        cross = {k: [indexed[k][key].factor for key in keys] for k in factor_keys}
        for (left, right), values in pairs.items():
            value = pearson(cross[left], cross[right])
            if value is not None:
                values.append(value)
    for left in factor_keys:
        for right in factor_keys:
            values = pairs[left, right] if (left, right) in pairs else pairs[right, left]
            matrix.append({"left": left, "right": right, "correlation": fmean(values) if values else None})

    return combined, {
        "method": "weighted_sum",
        "weights": normalized_weights,
        "component_coverage": {key: len(values) for key, values in components.items()},
        "common_coverage": len(combined),
        "component_ic": component_ic,
        "correlation_matrix": matrix,
        "component_preprocessing": {
            "winsorize": winsorize,
            "standardize": standardize,
            "method": "MAD" if winsorize else "none",
            "mad_scale": mad_scale if winsorize else None,
        },
    }
