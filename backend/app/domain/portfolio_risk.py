"""Risk from matched, valid signal dates. No interpolation across skipped dates."""
from math import isfinite, sqrt
from statistics import fmean, stdev

YEAR = 252


def _stats(values):
    if len(values) < 2:
        return None, None
    sigma = stdev(values)
    if sigma <= 1e-15:
        return 0.0, None
    return sigma * sqrt(YEAR), fmean(values) / sigma * sqrt(YEAR)


def _path(daily, field, values):
    nav = peak = 1.0
    high_date = peak_date = trough = recovery = None
    bottom = 0.0
    underwater = 0
    for row, value in zip(daily, values, strict=True):
        nav *= 1 + value
        if not isfinite(nav) or nav <= 0:
            # A leveraged spread can exhaust capital. Do not restart at a later positive NAV.
            for point in daily:
                point[field + "_drawdown"] = None
            return {"status": "invalid_nav", "total_return": None, "max_drawdown": None,
                    "annual_volatility": None, "sharpe": None, "peak": None, "trough": None,
                    "recovery": None, "underwater_days": None}
        if nav >= peak:
            if trough and recovery is None:
                recovery = row["date"]
            high_date, peak = row["date"], nav
        dd = nav / peak - 1
        row[field + "_drawdown"] = dd
        if dd < 0:
            underwater += 1
        if dd < bottom:
            bottom, peak_date, trough, recovery = dd, high_date, row["date"], None
    vol, sharpe = _stats(values)
    return {"status": "ok", "total_return": nav - 1, "max_drawdown": bottom,
            "annual_volatility": vol, "sharpe": sharpe, "peak": peak_date, "trough": trough,
            "recovery": recovery, "underwater_days": underwater}


def portfolio_risk(spread, top_returns, benchmark_returns):
    """Compare the top group to the eligible stock universe, both before costs."""
    if not spread:
        return {"days": 0, "daily": [], "status": "no_group_days"}
    daily = []
    benchmark_nav = top_nav = 1.0
    for point, top, benchmark in zip(spread, top_returns, benchmark_returns, strict=True):
        benchmark_nav *= 1 + benchmark
        top_nav *= 1 + top
        daily.append({"date": point["date"], "net_return": point["net_return"],
                      "top_return": top, "benchmark_return": benchmark, "active_return": top - benchmark,
                      "top_nav": top_nav, "benchmark_nav": benchmark_nav})
    net = _path(daily, "net", [row["net_return"] for row in daily])
    top = _path(daily, "top", top_returns)
    benchmark = _path(daily, "benchmark", benchmark_returns)
    comparable = top["status"] == benchmark["status"] == "ok"
    tracking, ratio = _stats([r["active_return"] for r in daily]) if comparable else (None, None)
    return {"status": "ok", "days": len(daily), "annualization": YEAR, "risk_free_rate": 0.,
            "benchmark_method": "daily_equal_weight_eligible_gross", "net": net, "top": top,
            "benchmark": benchmark, "daily": daily, "tracking_error": tracking, "information_ratio": ratio,
            "excess_return": top_nav - benchmark_nav if comparable else None}
