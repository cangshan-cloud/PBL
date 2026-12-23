"""Point-in-time financial disclosures. Periods are YYYYQQ, not announcement dates."""
import csv
import hashlib
import io
import json
import math
from collections import defaultdict
from datetime import date
from calendar import monthrange

FILE = "financial/disclosures.csv"
FIELDS = ("symbol", "announcement", "period", "eps", "bps", "roe", "netprofit_yoy")
FACTORS = ("pe", "pb", "roe", "netprofit_yoy")
LABELS = dict(pe="静态 PE", pb="PB", roe="累计 ROE", netprofit_yoy="归母净利润同比", fundamental="基本面四因子")
NOTICE = ("公告次日起才可用。静态 PE 为未复权收盘价除以最近已披露年报基本 EPS，PB 除以最新每股净资产，"
          "分母非正或缺失时排除。ROE 和归母净利润同比采用最新报告期年初至今数据，单位为 %。"
          "年报和最近报告分别最多距期末 550、210 天。财报可能追溯修订，每股数据未另作股本变动调整。")


def period_end(period):
    year, quarter = divmod(period, 100)
    if not 1 <= quarter <= 4:
        raise ValueError("无效财报季度")
    month = quarter * 3
    return date(year, month, monthrange(year, month)[1])


def disclosures(path, checksum, symbols):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError("财务数据清单已变化")
    expected = json.loads(raw)["file_sha256"].get(FILE)
    if not expected:
        raise ValueError("请选择含公告日财报的历史包")
    content = (path.parent / FILE).read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError("财务披露文件校验失败")
    rows = csv.reader(io.StringIO(content.decode()))
    if tuple(next(rows, [])) != FIELDS:
        raise ValueError("财报字段不符")
    events = defaultdict(list)
    for symbol, stamp, period, eps, bps, roe, growth in rows:
        announced, end = date.fromisoformat(stamp), period_end(int(period))
        values = tuple(float(x) if x else None for x in (eps, bps, roe, growth))
        history = events[symbol]
        if (symbol not in symbols or announced <= end or any(v is not None and not math.isfinite(v) for v in values)
                or (history and history[-1][:2] >= (announced, end))):
            raise ValueError("财报公告日期、排序或数值错误")
        history.append((announced, end, values))
    if set(events) != symbols:
        raise ValueError("财报证券与历史包不一致")
    return events


def asof(history, prices):
    """Late revisions replace the same period only, never a newer report."""
    annual = latest = None
    pos = 0
    for day in sorted(prices):
        while pos < len(history) and history[pos][0] < day:
            event = history[pos]
            pos += 1
            if not latest or event[1] >= latest[1]:
                latest = event
            if event[1].month == 12 and (not annual or event[1] >= annual[1]):
                annual = event
        eps = annual[2][0] if annual and (day - annual[1]).days <= 550 else None
        bps, roe, growth = latest[2][1:] if latest and (day - latest[1]).days <= 210 else (None,) * 3
        price = prices[day]
        yield day, (price / eps if eps and eps > 0 else None,
                    price / bps if bps and bps > 0 else None, roe, growth)


def signals(path, checksum, full_members, members, closes):
    events = disclosures(path, checksum, set.union(*full_members.values()))
    return {code: {day: values for day, values in asof(events[code], prices)
                   if day in members and code in members[day]} for code, prices in closes.items()}


def describe(result, choice):
    if choice in LABELS:
        result["financial_notice"] = LABELS[choice] + "。" + NOTICE + (
            "等权组合取负 PE、负 PB、正向 ROE 和正向盈利增长，滚动权重在该方向基础上训练。"
            if choice == "fundamental" else "单因子保留原始方向，高分组对应高数值。")
