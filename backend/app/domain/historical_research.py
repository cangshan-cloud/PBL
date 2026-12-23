"""Strict calendar-aligned observations for the sealed CSI 300 bundle."""

from __future__ import annotations

import csv
import hashlib
import io
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import fmean, pstdev

from app.domain import financial
from app.domain.research import Observation
from app.services.historical_bundle import verify_historical_bundle


FACTOR_WINDOWS = {"momentum_20d": 20, "reversal_5d": 5, "volatility_20d": 20, "turnover_20d": 20}
CALENDAR_FIELDS = ("calendar_date", "is_trading_day")
ROSTER_FIELDS = ("query_date", "code", "update_date")
PRICE_FIELDS = (
    "date", "code", "open", "high", "low", "close", "volume", "turn",
    "tradestatus", "isST", "adjustflag",
)


@dataclass(frozen=True, slots=True)
class HistoricalBar:
    close: float | None
    turnover: float | None
    volume: float | None
    tradestatus: str
    is_st: str
    open: float | None = None


def _bar(raw: dict[str, str]) -> HistoricalBar:
    if raw["adjustflag"] != "1":
        raise ValueError("historical price adjustment flag mismatch")

    def number(field: str) -> float | None:
        if not raw[field]:
            return None
        value = float(raw[field])
        if not math.isfinite(value):
            raise ValueError(f"non-finite historical price field: {field}")
        return value

    return HistoricalBar(number("close"), number("turn"), number("volume"), raw["tradestatus"], raw["isST"], number("open"))


def _trading_days(rows: list[dict[str, str]]) -> list[date]:
    days: list[date] = []
    previous: date | None = None
    for row in rows:
        day = date.fromisoformat(row["calendar_date"])
        if row["is_trading_day"] not in {"0", "1"} or (previous is not None and day <= previous):
            raise ValueError("invalid historical trading calendar")
        if row["is_trading_day"] == "1":
            days.append(day)
        previous = day
    if not days:
        raise ValueError("invalid historical trading calendar")
    return days


def _roster_codes(rows: list[dict[str, str]], day: date) -> set[str]:
    if len(rows) != 300:
        raise ValueError(f"invalid historical roster: {day}")
    codes: set[str] = set()
    for row in rows:
        code = row["code"]
        try:
            updated = date.fromisoformat(row["update_date"])
        except ValueError as exc:
            raise ValueError(f"invalid historical roster update date: {day} {code}") from exc
        if (row["query_date"] != day.isoformat() or
                re.fullmatch(r"(?:sh|sz)\.[0-9]{6}", code) is None or updated > day):
            raise ValueError(f"invalid historical roster: {day} {code}")
        if code in codes:
            raise ValueError(f"duplicate historical members: {day}")
        codes.add(code)
    return codes


def _verified_csv_rows(root: Path, relative: str, hashes: dict[str, str], fields: tuple[str, ...]) -> list[dict[str, str]]:
    path = root / relative
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != hashes.get(relative):
        raise ValueError(f"historical bundle file checksum mismatch: {relative}")
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    if tuple(reader.fieldnames or ()) != fields:
        raise ValueError(f"historical bundle CSV schema mismatch: {relative}")
    rows = list(reader)
    if any(set(row) != set(fields) or any(value is None for value in row.values()) for row in rows):
        raise ValueError(f"historical bundle CSV row width mismatch: {relative}")
    return rows


def _validate_loaded_counts(manifest: dict, members: dict[date, set[str]], bars: dict[str, dict[date, HistoricalBar]]) -> None:
    actual = {
        "member_trading_days": len(members),
        "member_rows": sum(map(len, members.values())),
        "price_symbols": len(bars),
        "price_rows": sum(map(len, bars.values())),
    }
    for field, count in actual.items():
        if manifest[field] != count:
            raise ValueError(f"historical bundle summary mismatch: {field}")


def load_historical_bundle(manifest_path: Path, expected_checksum: str | None = None) -> tuple[list[date], dict[date, set[str]], dict[str, dict[date, HistoricalBar]]]:
    """Revalidate all files before loading; reject unknown member-day state."""
    verified = verify_historical_bundle(manifest_path, expected_checksum)
    root = manifest_path.parent
    hashes = verified["manifest"]["file_sha256"]
    calendar = _trading_days(_verified_csv_rows(root, "prices_source/trade_calendar.csv", hashes, CALENDAR_FIELDS))
    members: dict[date, set[str]] = {}
    manifest = verified["manifest"]
    first, last = date.fromisoformat(manifest["research_start"]), date.fromisoformat(manifest["research_end"])
    for day in (item for item in calendar if first <= item <= last):
        rows = _verified_csv_rows(root, f"members_source/daily_rosters/{day.isoformat()}.csv", hashes, ROSTER_FIELDS)
        members[day] = _roster_codes(rows, day)
    bars: dict[str, dict[date, HistoricalBar]] = {}
    for path in sorted((root / "prices_source" / "symbols").glob("*.csv")):
        symbol_bars: dict[date, HistoricalBar] = {}
        relative = path.relative_to(root).as_posix()
        for row in _verified_csv_rows(root, relative, hashes, PRICE_FIELDS):
            code = row["code"]
            day = date.fromisoformat(row["date"])
            if code.replace(".", "_") != path.stem or day in symbol_bars:
                raise ValueError(f"invalid historical price row: {path.name} {day}")
            symbol_bars[day] = _bar(row)
        bars[path.stem.replace("_", ".")] = symbol_bars
    for day, codes in members.items():
        for code in codes:
            bar = bars.get(code, {}).get(day)
            if bar is None or bar.tradestatus not in {"0", "1"} or bar.is_st not in {"0", "1"}:
                raise ValueError(f"unknown historical member state: {day} {code}")
    _validate_loaded_counts(verified["manifest"], members, bars)
    return calendar, members, bars


CUSTOM_WINDOWS = {**FACTOR_WINDOWS, **dict.fromkeys(financial.FACTORS, 0)}
CUSTOM_NAMES = {"momentum_20d": "20日动量", "reversal_5d": "5日反转", "volatility_20d": "20日波动率",
                "turnover_20d": "20日换手率", **financial.LABELS}


def custom_selection(factors, inverted=None):
    """Canonical order makes weight vectors and correlation pairs reproducible."""
    if (not isinstance(factors, list) or not 1 <= len(factors) <= 8
            or any(not isinstance(k, str) or k not in CUSTOM_WINDOWS for k in factors)
            or len(set(factors)) != len(factors)):
        raise ValueError("请选择 1～8 个不同的历史因子")
    if inverted is None:
        inverted = [k for k in factors if k in ("pe", "pb") and len(factors) > 1]
    if (not isinstance(inverted, list) or any(k not in factors for k in inverted)
            or len(set(inverted)) != len(inverted)):
        raise ValueError("反向因子必须在所选因子内且不重复")
    windows = {key: n for key, n in CUSTOM_WINDOWS.items() if key in factors}
    return windows, [key for key in windows if key in inverted]


def describe_selection(result, params):
    choice = params.get("factor_set", "price")
    if choice != "custom":
        financial.describe(result, choice)
        return
    labels = [("反向" if k in params["inverted_factors"] else "正向") + CUSTOM_NAMES[k] for k in params["factors"]]
    result["selection_notice"] = "、".join(labels) + "。先按方向处理，再按日去极值和标准化，取共同有效样本。"
    if params.get("weighting", "equal") != "equal":
        result["selection_notice"] += "滚动权重作用于处理后的信号，负权重会再次反转方向。"
    if set(params["factors"]).intersection(financial.FACTORS):
        result["financial_notice"] = financial.NOTICE


def factor_windows(choice):
    if choice == "price":
        return FACTOR_WINDOWS
    if choice == "fundamental":
        return dict.fromkeys(financial.FACTORS, 0)
    if choice in financial.FACTORS:
        return {choice: 0}
    raise ValueError("未知历史因子方案")


def calculate_historical_observations(
    calendar: list[date], members: dict[date, set[str]], bars: dict[str, dict[date, HistoricalBar]],
    factor: str, *, include_unlabeled: bool = False, financial_values=None, invert=False,
) -> tuple[list[Observation], dict[str, object]]:
    """Signal eligibility uses t only; label always uses the next market day."""
    is_financial = factor in financial.FACTORS
    if is_financial and financial_values is None:
        raise ValueError("缺少公告日财报")
    if not is_financial and factor not in FACTOR_WINDOWS:
        raise ValueError("unsupported historical factor")
    window = FACTOR_WINDOWS.get(factor, 0)
    if not calendar or calendar != sorted(set(calendar)) or not set(members).issubset(set(calendar)):
        raise ValueError("invalid historical calendar or rosters")
    observations: list[Observation] = []
    totals: Counter[str] = Counter()
    daily: list[dict[str, object]] = []
    unlabeled_signals: list[dict[str, object]] = []
    for index, day in enumerate(calendar):
        if day not in members:
            continue  # Warmup and post-year days supply inputs/labels, never signal samples.
        counts: Counter[str] = Counter()
        counts["candidate_count"] = len(members[day])
        counts["nonmember_count"] = len(set(bars) - members[day])
        next_day = calendar[index + 1] if index + 1 < len(calendar) else None
        for symbol in sorted(members[day]):
            current = bars.get(symbol, {}).get(day)
            if current is None or current.tradestatus not in {"0", "1"} or current.is_st not in {"0", "1"}:
                raise ValueError(f"unknown historical member state: {day} {symbol}")
            if current.tradestatus != "1":
                counts["signal_suspended"] += 1
                continue
            if current.is_st != "0":
                counts["signal_st"] += 1
                continue
            if current.volume is None or current.volume <= 0 or current.close is None or current.close <= 0:
                counts["signal_no_valid_trade"] += 1
                continue
            counts["eligible_signal"] += 1
            # Include t-N for price ratios; volatility uses the N consecutive returns.
            start = index - window if factor != "turnover_20d" else index - window + 1
            if start < 0:
                counts["insufficient_calendar_history"] += 1
                continue
            window_bars = [bars.get(symbol, {}).get(calendar[pos]) for pos in range(start, index + 1)]
            if any(item is None or item.tradestatus != "1" or item.close is None or item.close <= 0
                   or item.volume is None or item.volume <= 0 for item in window_bars):
                counts["invalid_contiguous_window"] += 1
                continue
            if factor == "turnover_20d" and any(item.turnover is None or item.turnover < 0 for item in window_bars):
                counts["invalid_contiguous_window"] += 1
                continue
            closes = [item.close for item in window_bars]
            if is_financial:
                fields = financial_values[symbol].get(day)
                value = fields[financial.FACTORS.index(factor)] if fields else None
                if value is None:
                    counts["financial_unavailable"] += 1
                    continue
            elif factor == "momentum_20d":
                value = closes[-1] / closes[0] - 1
            elif factor == "reversal_5d":
                value = -(closes[-1] / closes[0] - 1)
            elif factor == "volatility_20d":
                value = pstdev(closes[pos] / closes[pos - 1] - 1 for pos in range(1, len(closes)))
            else:
                value = fmean(item.turnover for item in window_bars)
            if invert:
                value = -value
            counts["factor_signal"] += 1
            label_reason = None
            if next_day is None:
                label_reason = "label_out_of_calendar"
            else:
                following = bars.get(symbol, {}).get(next_day)
                if following is None:
                    label_reason = "label_missing_row"
                elif following.tradestatus not in {"0", "1"} or following.is_st not in {"0", "1"}:
                    raise ValueError(f"unknown next-day state: {next_day} {symbol}")
                elif following.tradestatus != "1":
                    label_reason = "label_suspended"
                elif following.is_st != "0":
                    label_reason = "label_st"
                elif following.volume is None or following.volume <= 0 or following.close is None or following.close <= 0:
                    label_reason = "label_no_valid_trade"
            if label_reason:
                if include_unlabeled:
                    observations.append(Observation(day, symbol, value, math.nan))
                counts[label_reason] += 1
                unlabeled_signals.append({"date": day.isoformat(), "symbol": symbol,
                                          "factor": value, "next_market_date": next_day.isoformat() if next_day else None,
                                          "reason": label_reason})
                continue
            observations.append(Observation(day, symbol, value, following.close / current.close - 1))
            counts["valid_return"] += 1
        totals.update(counts)
        daily.append({"date": day.isoformat(), **counts})
    return observations, {"factor": factor, "totals": dict(totals), "daily": daily,
                          "unlabeled_signals": unlabeled_signals}
