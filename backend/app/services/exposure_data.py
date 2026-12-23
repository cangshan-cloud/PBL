"""Validate the auditable columns of the local A-share exposure import format."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

SCHEMA = "baostock_eastmoney_v1"
FIELDS = ("industry", "industry_code", "total_mv", "mv_close", "mv_shares", "mv_date", "mv_symbol",
          "exposure_schema", "exposure_source_sha256")
DISCLOSURE = (
    "文件声明采用 BaoStock 后复权行情和东方财富逐日估值。总市值单位为人民币元，按同日未复权收盘价与总股本核对。"
    "行业来自历史估值记录的板块字段，无法确认当时可见性及后续修订。固定样本有选股偏差，不能代表全市场。"
)


def _number(raw: str, field: str) -> Decimal:
    if not re.fullmatch(r"[0-9]{1,20}(?:\.[0-9]{1,10})?", raw):
        raise ValueError(f"{field} 必须是有限正数")
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError(f"{field} 格式不正确") from exc
    if value <= 0:
        raise ValueError(f"{field} 必须为正")
    return value


class ExposureCheck:
    """Check every exact key and reconcile the declared market cap independently of adjusted close."""

    def __init__(self, columns: set[str]):
        missing = sorted(set(FIELDS) - columns)
        if missing:
            raise ValueError("行业市值文件缺少 " + ", ".join(missing))
        if "adj_factor" in columns:
            raise ValueError("该格式已使用后复权行情，不能再提供 adj_factor")
        self.source = None
        self.cohort = None
        if ("exposure_cohort" in columns) != ("unavailable_symbols" in columns):
            raise ValueError("行业市值样本须同时声明初始范围和缺失证券")
        self.industries = {}
        self.symbols = defaultdict(set)
        self.by_day = defaultdict(Counter)
        self.max_difference = Decimal(0)

    def add(self, row: dict[str, str], symbol: str, day: date) -> None:
        if row["exposure_schema"] != SCHEMA:
            raise ValueError("不支持的行业市值来源格式")
        if (not re.fullmatch(r"[0-9]{6}\.(SH|SZ)", symbol)
                or row["mv_symbol"] != symbol or row["mv_date"] != day.isoformat()):
            raise ValueError("市值记录与行情证券、日期不匹配")
        if "exposure_cohort" in row:
            cohort = (row["exposure_cohort"], row["unavailable_symbols"])
            omitted = cohort[1].split("|") if cohort[1] else []
            if (cohort[0] != "hs300_20240102_fixed50" or self.cohort not in (None, cohort)
                    or len(omitted) >= 50 or len(set(omitted)) != len(omitted) or symbol in omitted
                    or not all(re.fullmatch(r"[0-9]{6}\.(SH|SZ)", s) for s in omitted)):
                raise ValueError("初始范围或缺失证券声明有误")
            self.cohort = cohort
        digest = row["exposure_source_sha256"]
        if not re.fullmatch("[0-9a-f]{64}", digest) or self.source not in (None, digest):
            raise ValueError("行业市值来源摘要无效或不一致")
        name, code = row["industry"].strip(), row["industry_code"]
        if (not re.fullmatch("[0-9]{6}", code) or name.casefold() in {"", "-", "未知", "none", "null", "na", "nan", "n/a"}
                or len(name) > 48 or self.industries.get(code, name) != name):
            raise ValueError("行业名称缺失或行业代码对应多个名称")
        shares = _number(row["mv_shares"], "mv_shares")
        if shares != shares.to_integral_value():
            raise ValueError("总股本必须是整数股")
        product = _number(row["mv_close"], "mv_close") * shares
        difference = abs(product - _number(row["total_mv"], "total_mv"))
        if difference > Decimal("0.01"):
            raise ValueError("总市值与未复权收盘价乘总股本相差超过 0.01 元")
        self.source = digest
        self.industries[code] = name
        self.symbols[symbol].add(code)
        self.by_day[day][name] += 1
        self.max_difference = max(self.max_difference, difference)

    def summary(self) -> dict:
        cohort = {}
        if self.cohort:
            omitted = self.cohort[1].split("|") if self.cohort[1] else []
            if len(self.symbols) + len(omitted) != 50:
                raise ValueError("可用证券与缺失证券合计应为 50 只")
            cohort = {"cohort": self.cohort[0], "selected_count": 50, "available_count": len(self.symbols),
                      "unavailable_symbols": omitted}
        return {
            **cohort,
            "schema": SCHEMA, "source_sha256": self.source, "currency": "CNY",
            "classification": "Eastmoney BOARD_NAME", "industry_point_in_time_verified": False,
            "price_basis": "baostock_adjustflag_1", "matched_rows": sum(c.total() for c in self.by_day.values()),
            "trading_days": len(self.by_day), "industry_count": len(self.industries),
            "changed_symbols": sum(len(values) > 1 for values in self.symbols.values()),
            "min_joint_residual_df": min(c.total() - len(c) - 1 for c in self.by_day.values()),
            "max_cap_difference_cny": float(self.max_difference),
        }


COLUMNS = "SECUCODE,SECURITY_CODE,TRADE_DATE,BOARD_NAME,BOARD_CODE,TOTAL_MARKET_CAP,TOTAL_SHARES,CLOSE_PRICE"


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
