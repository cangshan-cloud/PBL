"""Exact-date valuation joins for the sealed dynamic universe."""
import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path

from app.domain.research import PriceRow
from app.services.exposure_data import ExposureCheck, FIELDS, SCHEMA, parse_valuations

NOTICE = ("东方财富历史估值板块的当时可见性与后续修订未经确认。"
          "总市值按当日未复权收盘价与总股本核对。缺失证券不补值，不改变原始成分名单。")


def load_exposures(path: Path, checksum: str, members, *, closes=None, industry_names=None, bars=None):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError("历史包清单摘要不匹配")
    manifest = json.loads(raw)
    hashes = manifest["file_sha256"]
    if manifest.get("schema_version") == 2:
        from app.services.multiyear import load_fundamentals
        return load_fundamentals(path, hashes, members, closes, industry_names, bars)
    codes = sorted(set.union(*members.values()))
    symbols = {code: code[3:] + "." + code[:2].upper() for code in codes}
    files = {key for key in hashes if key.startswith("exposures/")}
    if files != {f"exposures/{s}.json" for s in symbols.values()}:
        raise ValueError("历史成分与估值文件列表不一致")
    check = ExposureCheck(set(FIELDS))
    rows, missing, daily = [], {}, Counter()
    for code, symbol in symbols.items():
        key = f"exposures/{symbol}.json"
        data = (path.parent / key).read_bytes()
        if hashlib.sha256(data).hexdigest() != hashes[key]:
            raise ValueError(f"{symbol} 估值文件摘要不匹配")
        payload = json.loads(data)
        dates = sorted(d for d in members if code in members[d])
        if (payload.get("code") == 9201 and payload.get("success") is False
                and payload.get("result") is None):
            missing[code] = len(dates)
            daily.update(map(str, dates))
            continue
        values = parse_valuations(data, symbol)
        if closes is not None:
            # Prices remain necessary after a constituent exits the index.
            closes[code] = {date.fromisoformat(d): float(v["mv_close"]) for d, v in values.items()}
        for day in dates:
            value = values.get(str(day))
            if not value:
                raise ValueError(f"{symbol} {day} 缺少当日估值")
            check.add(dict(value, exposure_schema=SCHEMA, exposure_source_sha256=checksum), symbol, day)
            rows.append(PriceRow(day, code, float(value["mv_close"]), industry=value["industry_code"],
                                 total_mv=float(value["total_mv"])))
    if len(check.by_day) != len(members):
        raise ValueError("存在无有效估值的成分日")
    if industry_names is not None:
        industry_names.update(check.industries)
    return rows, {**check.summary(), "classification": "Eastmoney BOARD_CODE",
                  "member_rows": sum(map(len, members.values())), "excluded_by_symbol": missing,
                  "excluded_by_date": dict(sorted(daily.items())), "notice": NOTICE}
