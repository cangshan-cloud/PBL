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


def check_day(calendar, index, roster, prices, saved):
    """Intersect 21 closing prices, 20 turnover values and a strictly t+1 label."""
    day = calendar[index]
    if index < 20 or index + 1 >= len(calendar):
        raise ValueError(f"missing warmup or next market day: {day}")
    expected = {}
    for symbol in roster:
        series = prices[symbol]
        window = [series.get(d) for d in calendar[index-20:index+1]]
        if not all(map(traded, window)) or window[-1]["isST"] != "0":
            continue
        if any(not row["turn"] or float(row["turn"]) < 0 for row in window[1:]):
            continue
        label = series.get(calendar[index+1])
        if traded(label) and label["isST"] == "0":
            expected[symbol] = float(label["close"]) / float(window[-1]["close"]) - 1
    if set(expected) != set(saved):
        raise ValueError(f"{day}: roster or eligibility mismatch")
    for symbol, value in expected.items():
        if not math.isclose(saved[symbol], value, rel_tol=0, abs_tol=1e-12):
            raise ValueError(f"{day} {symbol}: wrong next-day return")


def verify(root: Path, artifact: Path, snapshot: Path):
    result = json.loads(snapshot.read_bytes())["result"]
    universe = result["walk_forward"]["universe"]
    days = [r["calendar_date"] for r in read_csv(root / "prices_source/trade_calendar.csv")
            if r["is_trading_day"] == "1"]
    rosters = {d: {row["code"] for row in read_csv(root / "members_source/daily_rosters" / (d + ".csv"))}
               for d in days if d.startswith("2024-")}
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
    start = result["walk_forward"]["folds"][0]["test_start"]
    target = [d for d in rosters if d >= start]
    if not target or set(actual) - set(target) or target != [r["date"] for r in result["daily_coverage"]]:
        raise ValueError("incorrect out-of-sample dates")
    for d in target:
        check_day(days, days.index(d), rosters[d], prices, actual.get(d, {}))
    changes = []
    for previous, today in zip(rosters, list(rosters)[1:]):
        if rosters[today] != rosters[previous]:
            changes.append(dict(date=today, previous_date=previous,
                                added=sorted(rosters[today] - rosters[previous]),
                                removed=sorted(rosters[previous] - rosters[today])))
    if changes != universe["changes"] or sum(map(len, actual.values())) != result["coverage"]:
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
