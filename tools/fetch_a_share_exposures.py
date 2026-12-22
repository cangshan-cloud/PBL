"""Join the local backward-adjusted BaoStock sample with daily Eastmoney valuations.

Default mode consumes previously saved JSON without network access. Use --download
with a new folder for acquisition and --verify to replay a completed snapshot.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services.datasets import validate_csv  # noqa: E402
from app.services.exposure_data import FIELDS, SCHEMA, DISCLOSURE  # noqa: E402

URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
COLUMNS = "SECUCODE,SECURITY_CODE,TRADE_DATE,BOARD_NAME,BOARD_CODE,TOTAL_MARKET_CAP,TOTAL_SHARES,CLOSE_PRICE"
REPORT = "RPT_VALUEANALYSIS_DET"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def request_url(symbol: str, start: str, end: str) -> str:
    if not re.fullmatch(r"[0-9]{6}\.(SH|SZ)", symbol):
        raise ValueError(f"invalid A-share symbol: {symbol}")
    query = f"""(SECURITY_CODE="{symbol[:6]}")(TRADE_DATE>='{start}')(TRADE_DATE<='{end}')"""
    return URL + "?" + urlencode(dict(reportName=REPORT, columns=COLUMNS, filter=query, pageSize=500))


def parse_valuations(data: bytes, symbol: str) -> dict:
    payload = json.loads(data, parse_float=Decimal)
    result = payload.get("result") or {}
    records = result.get("data")
    if (payload.get("success") is not True or not isinstance(records, list) or not records
            or result.get("count") != len(records) or result.get("pages") != 1):
        raise ValueError(f"{symbol}: incomplete valuation response, use a shorter interval")
    output = {}
    for row in records:
        if row.get("SECUCODE") != symbol or row.get("SECURITY_CODE") != symbol[:6]:
            raise ValueError(f"{symbol}: provider returned a different security")
        day = datetime.strptime(row["TRADE_DATE"], "%Y-%m-%d 00:00:00").date().isoformat()
        if day in output:
            raise ValueError(f"{symbol}: duplicate date {day}")
        if any(row.get(key) is None for key in COLUMNS.split(",")):
            raise ValueError(f"{symbol} {day}: incomplete valuation fields")
        output[day] = {
            "mv_symbol": symbol, "mv_date": day, "industry": str(row["BOARD_NAME"]).strip(),
            "industry_code": str(row["BOARD_CODE"]), "total_mv": str(row["TOTAL_MARKET_CAP"]),
            "mv_close": str(row["CLOSE_PRICE"]), "mv_shares": str(row["TOTAL_SHARES"]),
        }
    return output


def combine(prices: bytes, raw: dict[str, bytes], *,
            excluded: set[tuple[str, str]] | None = None,
            unavailable: tuple[str, ...] = (), fixed50: bool = False) -> tuple[bytes, dict]:
    info = validate_csv(prices)
    reader = csv.DictReader(io.StringIO(prices.decode("utf-8-sig"), newline=""))
    columns = reader.fieldnames or []
    if set(columns).intersection(FIELDS) or "adj_factor" in columns:
        raise ValueError("refusing to overwrite exposures or adjust prices a second time")
    if unavailable and not fixed50:
        raise ValueError("explicit data gaps supported only for fixed50")
    for symbol in unavailable:
        if symbol not in raw:
            raise ValueError("missing source evidence for exclusion")
        payload = json.loads(raw[symbol])
        if payload.get("code") != 9201 or payload.get("success") is not False or payload.get("result") is not None:
            raise ValueError("only confirmed no-data responses may be excluded")
    values = {(symbol, day): row for symbol, data in raw.items() if symbol not in unavailable
              for day, row in parse_valuations(data, symbol).items()}
    inputs = {"prices": sha(prices), "valuation_files": {symbol: sha(data) for symbol, data in raw.items()}}
    identity = sha(json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode())
    stream = io.StringIO(newline="")
    cohort = {"exposure_cohort": "hs300_20240102_fixed50", "unavailable_symbols": "|".join(sorted(unavailable))} if fixed50 else {}
    writer = csv.DictWriter(stream, fieldnames=[*columns, *FIELDS, *cohort], lineterminator="\n")
    writer.writeheader()
    for row in reader:
        key = row["symbol"].strip(), row["trade_date"].strip()
        if key[0] in unavailable:
            continue
        if key not in values:
            raise ValueError(f"missing exact valuation key: {key}")
        writer.writerow({**row, **values.pop(key), **cohort, "exposure_schema": SCHEMA, "exposure_source_sha256": identity})
    # A suspended security may still receive a vendor valuation. Such rows
    # cannot become observations, even if the close is carried forward.
    unexpected = values.keys() - (excluded or set())
    if unexpected:
        raise ValueError(f"unexpected valuation keys: {len(unexpected)}")
    data = stream.getvalue().encode()
    report = validate_csv(data).report["market_exposures"]
    return data, {"input_sha256": inputs, "csv_sha256": sha(data), "audit": report,
                  "start": info.start_date.isoformat(), "end": info.end_date.isoformat(),
                  "symbols": info.symbol_count - len(unavailable), "source": URL, "report": REPORT, "columns": COLUMNS,
                  "limitations": DISCLOSURE}


def _checked(path: Path, digest: str) -> list[dict]:
    data = path.read_bytes()
    if sha(data) != digest:
        raise ValueError(f"source checksum mismatch: {path.name}")
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def fixed_50_prices(source: Path) -> tuple[bytes, dict, set]:
    """Static January cohort. No selection on subsequent membership, turnover or returns."""
    directory = source / "hs300_prices_2024"
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    members = _checked(source / "hs300_members_2024/hs300_members_queries.csv",
                       manifest["request"]["member_csv_sha256"])
    roster = [row["code"] for row in members if row["query_date"] == "2024-01-02"]
    if len(roster) != 300 or len(set(roster)) != 300:
        raise ValueError("initial CSI 300 roster incomplete")
    selected = sorted(roster, key=lambda code: sha(code.encode()))[:50]
    calendar = _checked(directory / "trade_calendar.csv", manifest["calendar_sha256"])
    dates = {row["calendar_date"] for row in calendar
             if row["calendar_date"].startswith("2024-") and row["is_trading_day"] == "1"}
    if len(dates) != 242:
        raise ValueError("unexpected 2024 calendar")
    excluded, prices = set(), []
    for code in selected:
        if not re.fullmatch(r"(sh|sz)\.[0-9]{6}", code):
            raise ValueError("unexpected member code")
        symbol = code[3:] + "." + code[:2].upper()
        rows = _checked(directory / "symbols" / (code.replace(".", "_") + ".csv"), manifest["symbol_sha256"][code])
        seen = set()
        for row in rows:
            day = row["date"]
            if not day.startswith("2024-"):
                continue
            if day not in dates or day in seen or row["code"] != code or row["adjustflag"] != "1":
                raise ValueError(f"{symbol} {day}: invalid price key or basis")
            seen.add(day)
            if row["tradestatus"] not in ("0", "1") or row["isST"] not in ("0", "1"):
                raise ValueError(f"{symbol} {day}: unknown trading status")
            if row["tradestatus"] == "0" or row["isST"] == "1":
                excluded.add((symbol, day))
                continue
            prices.append((day, symbol, row["close"], row["turn"]))
        if seen != dates:
            raise ValueError(f"{code} missing source dates")
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(("trade_date", "symbol", "close", "turnover_rate"))
    writer.writerows(sorted(prices))
    return buf.getvalue().encode(), {
        "start_date": "2024-01-01", "end_date": "2024-12-31", "row_count": len(prices),
        "symbol_count": len(selected), "cohort": {
            "selection": "first 50 by ascending SHA256 of lowercase exchange.code from 2024-01-02 roster",
            "member_csv_sha256": manifest["request"]["member_csv_sha256"],
            "calendar_sha256": manifest["calendar_sha256"],
            "prices_sha256": {code: manifest["symbol_sha256"][code] for code in selected},
            "excluded_suspended_or_st": len(excluded),
            "limitations": "Fixed sample, not a dynamic index. Excluded days removed before factor calculation.",
        },
    }, excluded


def build(source: Path, directory: Path, *, download=False, verify=False, fixed50=False, unavailable=()) -> dict:
    excluded = set()
    if fixed50:
        prices, meta, excluded = fixed_50_prices(source)
    else:
        prices = (source / "baostock_2024h1_daily.csv").read_bytes()
        meta = json.loads((source / "baostock_2024h1_manifest.json").read_text(encoding="utf-8"))
        if meta["csv_sha256"] != sha(prices) or not meta["adjustflag"].startswith("1 "):
            raise ValueError("unexpected price digest or adjustment mode")
    parsed = validate_csv(prices)
    symbols = sorted({r["symbol"].strip() for r in csv.DictReader(io.StringIO(prices.decode("utf-8-sig")))})
    destination, manifest = directory / "daily.csv", directory / "manifest.json"
    if not verify and (destination.exists() or manifest.exists()):
        raise FileExistsError("snapshot exists, use --verify or choose a new folder")
    if download:
        (directory / "raw").mkdir(parents=True, exist_ok=False)
    raw, acquired = {}, {}
    for symbol in symbols:
        url = request_url(symbol, meta["start_date"], meta["end_date"])
        path = directory / "raw" / (symbol + ".json")
        if download:
            with urlopen(url, timeout=20) as response:
                body = response.read(4_000_001)
            if len(body) > 4_000_000:
                raise ValueError("oversized valuation response")
            if json.loads(body).get("code") != 9201:
                parse_valuations(body, symbol)
            with path.open("xb") as target:
                target.write(body)
            time.sleep(0.5)
        raw[symbol] = path.read_bytes()
        acquired[symbol] = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    data, record = combine(prices, raw, excluded=excluded, fixed50=fixed50, unavailable=unavailable)
    if fixed50:
        record["cohort"] = meta["cohort"]
    if parsed.row_count != meta["row_count"] or parsed.symbol_count != meta["symbol_count"]:
        raise ValueError("price manifest counts differ")
    record["query_interval"] = [meta["start_date"], meta["end_date"]]
    if verify:
        saved = json.loads(manifest.read_text(encoding="utf-8"))
        saved.pop("local_capture_mtimes_utc", None)
        if destination.read_bytes() != data or saved != record:
            raise ValueError("replay differs from stored snapshot")
    else:
        with destination.open("xb") as out:
            out.write(data)
        with manifest.open("x", encoding="utf-8") as out:
            json.dump({**record, "local_capture_mtimes_utc": acquired}, out, ensure_ascii=False, indent=2)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--source", type=Path, default=ROOT / "data/real")
    parser.add_argument("--fixed50", action="store_true", help="Use fixed 50-name 2024 start-of-year cohort")
    parser.add_argument("--allow-unavailable", action="append", default=[], metavar="SYMBOL",
                        help="Only omit an explicitly named fixed50 security with a saved provider code 9201")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--download", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    stats = build(args.source, args.directory, download=args.download, verify=args.verify, fixed50=args.fixed50,
                  unavailable=tuple(args.allow_unavailable))
    print(json.dumps({"csv_sha256": stats["csv_sha256"], **stats["audit"]}, ensure_ascii=False))
