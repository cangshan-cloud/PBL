"""Check every saved CSI 300 four-factor observation against raw daily rosters and labels.

Run after the sealed-bundle and V2 checks. This independently verifies the eligible
symbol-date intersection and returns, not the factor scores or provider timestamps.
"""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def traded(row):
    return bool(row and row["tradestatus"] == "1" and float(row["volume"] or 0) > 0
                and float(row["close"] or 0) > 0)


def check_day(calendar, index, roster, prices, saved, eligible=None, factors=None):
    """Apply only the selected windows, then check a strictly t+1 label."""
    if factors is None:
        factors = set() if eligible is not None else {"momentum_20d", "turnover_20d"}
    history = max([0] + [n for k, n in (("momentum_20d", 20), ("volatility_20d", 20),
                                        ("reversal_5d", 5), ("turnover_20d", 19)) if k in factors])
    day = calendar[index]
    if index < history or index + 1 >= len(calendar):
        raise ValueError(f"missing warmup or next market day: {day}")
    expected = {}
    for symbol in roster:
        series = prices[symbol]
        if eligible is not None and symbol not in eligible:
            continue
        window = [series.get(d) for d in calendar[index-history:index+1]]
        if not all(map(traded, window)) or window[-1]["isST"] != "0":
            continue
        if "turnover_20d" in factors and any(not row["turn"] or float(row["turn"]) < 0 for row in window[-20:]):
            continue
        label = series.get(calendar[index+1])
        if traded(label) and label["isST"] == "0":
            expected[symbol] = float(label["close"]) / float(window[-1]["close"]) - 1
    if set(expected) != set(saved):
        raise ValueError(f"{day}: roster or eligibility mismatch")
    for symbol, value in expected.items():
        if not math.isclose(saved[symbol], value, rel_tol=0, abs_tol=1e-12):
            raise ValueError(f"{day} {symbol}: wrong next-day return")


def financial_eligibility(root, rosters, factors):
    # Independently join the last visible revision of the latest applicable period.
    from datetime import date
    from calendar import monthrange
    reports = {}
    for row in read_csv(root / "financial/disclosures.csv"):
        year, q = divmod(int(row["period"]), 100)
        end = date(year, q * 3, monthrange(year, q * 3)[1])
        reports.setdefault(row["symbol"], []).append((end, row["announcement"], row))
    eligible = {}
    for day, roster in rosters.items():
        current = date.fromisoformat(day)
        eligible[day] = set()
        for code in roster:
            visible = [x for x in reports[code] if x[1] < day]
            for factor in factors:
                annual = factor == "pe"
                point = max((x for x in visible if not annual or x[0].month == 12), default=None)
                if not point or (current - point[0]).days > (550 if annual else 210):
                    break
                value = point[2][{"pe": "eps", "pb": "bps"}.get(factor, factor)]
                if not value or (factor in {"pe", "pb"} and float(value) <= 0):
                    break
            else:
                eligible[day].add(code)
    return eligible


def verify(root: Path, artifact: Path, snapshot: Path):
    result = json.loads(snapshot.read_bytes())["result"]
    plan = result.get("walk_forward")
    universe = plan["universe"] if plan else None
    days = [r["calendar_date"] for r in read_csv(root / "prices_source/trade_calendar.csv")
            if r["is_trading_day"] == "1"]
    sample = result.get("sample", {})
    rosters = {d: {row["code"] for row in read_csv(root / "members_source/daily_rosters" / (d + ".csv"))}
               for d in days if sample.get("start_date", "2024-01-01") <= d <= sample.get("end_date", "2024-12-31")}
    prices = {path.stem.replace("_", "."): {row["date"]: row for row in read_csv(path)}
              for path in (root / "prices_source/symbols").glob("*.csv")}
    actual = {}
    with gzip.open(artifact, "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            daily = actual.setdefault(row["date"], {})
            if row["symbol"] in daily:
                raise ValueError("duplicate observation")
            daily[row["symbol"]] = row["forward_return"]
    excluded = set()
    if result.get("historical_exposures", {}).get("schema") == "qlib_baostock_v2":
        gaps = {}
        for code in set.union(*rosters.values()):
            values = {row["date"]: row["total_mv"] for row in read_csv(root / "fundamentals" / (code + ".csv"))}
            for day, roster in rosters.items():
                if code in roster and not values[day]:
                    if prices[code][day]["tradestatus"] != "0":
                        raise ValueError(f"missing valuation: {code}")
                    gaps[day] = gaps.get(day, 0) + 1
        expected = result["historical_exposures"]["excluded_by_date"]
        if gaps != {d: n for d, n in expected.items() if d in rosters}:
            raise ValueError("incorrect suspended counts")
    elif result.get("neutralization"):
        for code in set.union(*rosters.values()):
            source = root / "exposures" / (code[3:] + "." + code[:2].upper() + ".json")
            payload = json.loads(source.read_bytes())
            if payload.get("code") == 9201 and payload.get("success") is False and payload.get("result") is None:
                excluded.add(code)
            else:
                dates = {row["TRADE_DATE"][:10] for row in payload["result"]["data"]}
                if any(code in roster and d not in dates for d, roster in rosters.items()):
                    raise ValueError(f"missing valuation: {code}")
        gaps = {s: sum(s in day for day in rosters.values()) for s in excluded}
        if result["historical_exposures"]["excluded_by_symbol"] != gaps:
            raise ValueError("incorrect exposure exclusions")
    start = plan["folds"][0]["test_start"] if plan else min(rosters)
    target = [d for d in rosters if d >= start]
    if not target or set(actual) - set(target) or target != [r["date"] for r in result["daily_coverage"]]:
        raise ValueError("incorrect out-of-sample dates")
    factors = set(result.get("historical_audit", {}))
    financial = factors & {"pe", "pb", "roe", "netprofit_yoy"}
    eligible = financial_eligibility(root, rosters, financial) if financial else {}
    for d in target:
        check_day(days, days.index(d), rosters[d] - excluded, prices, actual.get(d, {}), eligible.get(d), factors or None)
    changes = []
    for previous, today in zip(rosters, list(rosters)[1:]):
        if rosters[today] != rosters[previous]:
            changes.append(dict(date=today, previous_date=previous,
                                added=sorted(rosters[today] - rosters[previous]),
                                removed=sorted(rosters[previous] - rosters[today])))
    if (universe is not None and changes != universe["changes"]) or sum(map(len, actual.values())) != result["coverage"]:
        raise ValueError("incorrect roster changes or coverage")
    return {"dates": len(target), "observations": result["coverage"], "changes": len(changes),
            "exit_labels": sum(len(set(actual.get(c["previous_date"], {})).intersection(c["removed"])) for c in changes),
            "entry_signals": sum(len(set(actual.get(c["date"], {})).intersection(c["added"])) for c in changes)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("bundle_dir", "observations_gz", "snapshot_json"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.bundle_dir, args.observations_gz, args.snapshot_json)))
