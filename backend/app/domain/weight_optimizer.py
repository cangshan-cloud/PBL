"""Closed-form signs and bounded simplex projection for signed factor weights."""
from math import copysign, isfinite
from statistics import fmean, pstdev

METHODS = {"equal": "等权", "rolling_ic": "滚动 IC 加权",
           "rolling_icir": "滚动 ICIR", "optimized": "ICIR 约束优化", "rolling_screen": "滚动动态筛选"}
DEFAULTS = {"max_weight": .5, "correlation_penalty": 1., "turnover_penalty": .5, "holding_penalty": 0.}


def options(params, count):
    result = {}
    for name, default in DEFAULTS.items():
        value = params.get(name, default)
        if type(value) not in (float, int) or not isfinite(value) or not 0 <= value <= (1 if name == "max_weight" else 10):
            raise ValueError(f"优化参数 {name} 超出范围")
        result[name] = float(value)
    if count * result["max_weight"] < 1:
        raise ValueError("单因子绝对权重上限与因子数量的乘积不能小于 1")
    return result


def project(target, redundancy, previous, config, turnover=None):
    """Minimize squared tracking distance + redundancy*w² + penalty*(w-prev)².

    Given magnitudes the linear term determines the optimal signs. Solve the
    remaining strictly convex problem by bisection of its budget multiplier.
    """
    cap = config["max_weight"]
    inertia = config["turnover_penalty"] if previous else 0.
    active = [k for k, v in target.items() if v]
    if len(active) * cap < 1:
        raise ValueError("有效 ICIR 因子不足，无法满足权重上限，请增加因子或提高上限")
    b = {k: target[k] + inertia * (previous or {}).get(k, 0.) for k in active}
    a = {k: 1 + inertia + config["correlation_penalty"] * redundancy[k]
         + config["holding_penalty"] * (turnover[k] if turnover else 0.) for k in active}
    lo = min(abs(b[k]) - a[k] * cap for k in active)
    hi = max(map(abs, b.values()))
    for _ in range(64):
        mid = (lo + hi) / 2
        magnitudes = {k: min(cap, max(0., (abs(b[k]) - mid) / a[k])) for k in active}
        if sum(magnitudes.values()) > 1:
            lo = mid
        else:
            hi = mid
    return {k: copysign(magnitudes[k], b[k] or target[k]) if k in b else 0. for k in target}


def training_turnover(train, holdings, keys):
    """Average both legs of each standalone factor over adjacent valid training days."""
    changes = []
    for before, after in zip(train, train[1:]):
        if before not in holdings or after not in holdings:
            continue
        values = {}
        for key in keys:
            # Equal-weight traded notional is twice the fraction of capital not retained.
            values[key] = sum(2 * (1 - len(a & b) / max(len(a), len(b)))
                              for a, b in zip(holdings[before][key], holdings[after][key]))
        changes.append(values)
    if not changes:
        raise ValueError("训练期没有可计算持仓换手的相邻分组日，请扩大样本或关闭持仓惩罚")
    return {"holding_turnover": {k: fmean(row[k] for row in changes) for k in keys},
            "holding_transitions": len(changes)}


def fit_icir(fit, valid, keys, previous, config, correlations):
    ratios = {}
    for k in keys:
        sigma = pstdev(v[k] for v in valid)
        ratios[k] = fit["mean_ic"][k] / sigma if sigma > 1e-12 else None
    norm = sum(abs(v or 0.) for v in ratios.values())
    if norm <= 1e-12:
        raise ValueError("训练窗口没有可用的非零 ICIR，请调整因子或训练窗口")
    target = {k: (v or 0.) / norm for k, v in ratios.items()}
    fit.update(ic_weights=fit["weights"], icir=ratios, icir_weights=target, weights=target)
    if config:
        redundancy = {k: fmean(correlations[p] for p in correlations if k in p) for k in keys}
        fit.update(redundancy=redundancy, weights=project(target, redundancy, previous, config, fit.get("holding_turnover")),
                   correlations=[{"left": a, "right": b, "mean_abs": v} for (a, b), v in correlations.items()])
    fit["weight_turnover"] = sum(abs(fit["weights"][k] - previous[k]) for k in keys) / 2 if previous else None
