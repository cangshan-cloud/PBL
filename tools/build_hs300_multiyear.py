"""Build the 2020–25 research snapshot offline. Requires DuckDB only at import time.

raw.tar: noblechang/a-share-data FREE_DATA_v0, a-share-raw-v0.tar
qlib.zip: joshuaxql/qlib_data ee0fa6b2299cb5e927d2df491888c84f6c9c027a cn_data.zip
index-YYYY.json: Tencent sh000300 daily bars (one file per study year).
"""
import argparse
import csv
from collections import Counter, defaultdict
from bisect import bisect_right
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import tarfile
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.domain.historical_research import PRICE_FIELDS, ROSTER_FIELDS, CALENDAR_FIELDS
from app.services.benchmark import INDEX

RAW = "9e5d9d7386f695f5b255b4d44adb435aec410c5df4276f8db44be111deed0d35"
QLIB = "50d6fbb35634eb858f0e665e4811cbcbdcaccfba1d1e0084e8b7227deae17757"
FIRST, LAST = "2020-01-01", "2025-12-31"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def symbol(s):
    return s[-2:].lower() + "." + s[:6]


def write(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def intervals(archive, name):
    return list(csv.reader(archive.read("cn_data/" + name + ".txt").decode().splitlines(), delimiter="\t"))


def universe(archive, days, original):
    spans = intervals(archive, "instruments/csi300")
    out = {}
    for d in days:
        codes = {symbol(s) for s, a, b in spans if a <= d <= b}
        if d.startswith("2024"):
            path = original / "members_source/daily_rosters" / (d + ".csv")
            codes = {r["code"] for r in csv.DictReader(path.read_text().splitlines())}
        # Two documented merger exits preceded the monthly snapshot change.
        for start, end, old, new in [("2025-03-04", "2025-03-31", "sh.600837", "sh.601058"),
                                     ("2025-09-05", "2025-09-30", "sh.601989", "sh.601298")]:
            if start <= d < end:
                codes.remove(old)
                codes.add(new)
        if len(codes) != 300:
            raise ValueError(f"{d}: {len(codes)} members")
        out[d] = codes
    return out


def series(archive, ticker, field, days):
    raw = archive.read(f"cn_data/features/{ticker}/{field}.day.bin")
    start, *values = struct.unpack(f"<{len(raw)//4}f", raw)
    return dict(zip(days[int(start):], values))


def chain_factor(previous, reference, factor):
    """Use the exchange reference price so a vendor factor reset cannot create a return."""
    if previous is None:
        return factor
    if not reference or not math.isfinite(float(reference)) or float(reference) <= 0:
        raise ValueError("invalid previous reference price")
    return factor * (previous / float(reference))


def build(source, original, root):
    import duckdb
    from app.services.historical_bundle import verify_historical_bundle
    base = verify_historical_bundle(original / "manifest.json")
    if base["manifest"]["schema_version"] != 1:
        raise ValueError("expected a sealed 2024 reference bundle")
    if digest(source / "raw.tar") != RAW or digest(source / "qlib.zip") != QLIB:
        raise ValueError("source archive checksum mismatch")
    archive = zipfile.ZipFile(source / "qlib.zip")
    calendar = archive.read("cn_data/calendars/day.txt").decode().splitlines()
    days = [d for d in calendar if FIRST <= d <= LAST]
    window = calendar[calendar.index(days[0])-20:calendar.index(days[-1])+2]
    rosters = universe(archive, days, original)
    union = sorted(set.union(*rosters.values()))
    industry = defaultdict(list)
    db = duckdb.connect()
    db.execute("SET threads=2")
    tar = tarfile.open(source / "raw.tar", "r:")
    def query(key, columns, where):
        part = root.parent / "part.parquet"
        part.write_bytes(tar.extractfile("raw/" + key + ".parquet").read())
        return db.execute(f"SELECT {columns} FROM read_parquet(?) WHERE {where} ORDER BY 1", [str(part)]).fetchall()

    snapshots = query("industry_snapshots/industry_monthly", "snapshot_date,code,industry",
                      "snapshot_date >= '2019-12' AND industry <> '' AND updateDate <= snapshot_date")
    for stamp, code, label in snapshots:
        industry[code].append((stamp, label))
    trading = query("trade_calendar/trade_calendar", "calendar_date", "is_trading_day='1'")
    if [x[0] for x in trading if window[0] <= x[0] <= window[-1]] != window:
        raise ValueError("BaoStock and Qlib calendars disagree")
    index = []
    for y in range(2020, 2026):
        payload = json.loads((source / f"index-{y}.json").read_bytes())
        index.extend(payload["data"]["sh000300"]["day"])
    if [x[0] for x in index] != days:
        raise ValueError("index calendar mismatch")
    cross = dict(query("index_daily/sh_000300", "date, close", "code='sh.000300'"))
    max_diff = max(abs(float(r[2])-float(cross[r[0]])) for r in index)
    if max_diff > .01:
        raise ValueError("index cross-check discrepancy above 0.01")
    print("index difference", max_diff, flush=True)
    (root / INDEX).parent.mkdir(parents=True, exist_ok=True)
    (root / INDEX).write_text(json.dumps({"code": 0, "data": {"sh000300": {"day": index}}}, separators=(",", ":")))
    write(root / "prices_source/trade_calendar.csv", CALENDAR_FIELDS, [(d, 1) for d in window])
    previous, updated = None, None
    for d, codes in rosters.items():
        if codes != previous:
            updated, previous = d, codes
        write(root / "members_source/daily_rosters" / (d + ".csv"), ROSTER_FIELDS,
              [(d, s, updated) for s in sorted(codes)])
    stats = Counter()
    examples = defaultdict(list)
    def issue(reason, code, d):
        stats[reason] += 1
        if len(examples[reason]) < 4:
            examples[reason].append((code, d))
    window_set = set(window)
    for code in union:
        ticker = code[3:] + "." + code[:2].upper()
        key = ("CN_SSE_" if code.startswith("sh") else "CN_SZSE_") + code[3:]
        mv = series(archive, ticker, "total_mv", calendar)
        raw_close = series(archive, ticker, "close", calendar)
        previous_close, factor = None, 1.
        raw = query("bars_daily/" + key, "date,code,open,high,low,close,preclose,volume,turn,tradestatus,isST,adjustflag",
                    f"date BETWEEN '{window[0]}' AND '{window[-1]}'")
        prices, exposures = [], []
        seen = set()
        for d, stock, op, high, low, close, pre, vol, turn, status, st, flag in raw:
            if stock != code or flag != "3" or d in seen or d not in window_set:
                raise ValueError((stock, d, flag))
            seen.add(d)
            member = code in rosters.get(d, ())
            factor = chain_factor(previous_close, pre, factor)
            previous_close = float(close)
            if not math.isfinite(previous_close) or previous_close <= 0:
                raise ValueError((code, d, close))
            if not math.isfinite(factor) or factor <= 0:
                raise ValueError((code, d, factor))
            adj = [f"{float(p)*factor:.10f}" if p else "" for p in (op, high, low, close)]
            prices.append((d, code, *adj, vol, turn, status, st, 1))
            if d not in rosters:
                continue
            pos = bisect_right(industry[code], (d, chr(0x10ffff)))
            stamp, label = industry[code][pos-1] if pos else ("", "")
            group, name = label[:3], label[3:]
            cap = mv.get(d, math.nan)
            valid = math.isfinite(cap) and cap > 0
            agree = close and abs(float(close) - raw_close.get(d, math.nan)) < .005
            if member:
                if not group: issue("no_industry", code, d)
                if not valid: issue("no_mv_" + status, code, d)
                if not agree: issue("close_diff_" + status, code, d)
                if status != "1": issue("suspended",code,d)
            exposures.append((d, code, close, stamp, group, name, round(cap * 10000, 2) if valid and agree else ""))
        for d in days:
            if code in rosters[d] and d not in seen:
                issue("no_member_bar",code,d)
        stats["rows"] += len(prices)
        write(root / "prices_source/symbols" / (code.replace(".", "_") + ".csv"), PRICE_FIELDS, prices)
        write(root / "fundamentals" / (code + ".csv"), ("date","code","raw_close","snapshot_date","industry","name","total_mv"), exposures)
    print(stats, dict(examples), flush=True)
    if any(stats[k] for k in ("no_member_bar", "no_industry", "no_mv_1", "close_diff_1")):
        raise ValueError("member coverage incomplete")
    facts = {"adjustment": "chain_previous_close_over_preclose", "raw_sha256": RAW, "qlib_sha256": QLIB, "base_sha256": base["checksum"],
             "index_max_difference": max_diff, "audit": stats}
    tar.close()
    archive.close()
    db.close()
    (root / "sources.json").write_text(json.dumps(facts, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("original", type=Path)
    args = parser.parse_args()
    from app.services.historical_bundle import verify_historical_bundle
    with tempfile.TemporaryDirectory(dir=args.source) as tmp:
        stage = Path(tmp) / "stage"
        build(args.source, args.original, stage)
        hashes = {p.relative_to(stage).as_posix(): digest(p) for p in stage.rglob("*") if p.is_file()}
        identity = dict(schema_version=2, research_start=FIRST, research_end=LAST, price_basis="source_close",
                        price_adjustflag="1", factor_windows=dict(momentum=20, reversal=5, volatility=20, turnover=20),
                        file_sha256=hashes)
        version = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        name = "hs300_2020_2025_" + version[:16]
        audit = json.loads((stage / "sources.json").read_bytes())["audit"]
        manifest = dict(**identity, version_sha256=version, bundle_id=name, price_rows=audit["rows"],
                        price_symbols=len(list((stage / "prices_source/symbols").glob("*.csv"))),
                        member_trading_days=1455, member_rows=436500, member_day_audit=audit)
        (stage / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2), encoding="utf-8")
        sealed = stage.rename(Path(tmp) / name)
        checksum = verify_historical_bundle(sealed / "manifest.json")["checksum"]
        target = args.original.parent / name
        if target.exists():
            verify_historical_bundle(target / "manifest.json", checksum)
        else:
            sealed.rename(target)
        print(name, checksum)
