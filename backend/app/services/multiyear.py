"""2020–2025 CSI 300 snapshot. Keep the legacy 2024 contract intact."""
import csv
import hashlib
import io
import math
from collections import Counter, defaultdict
from datetime import date
from statistics import fmean

from app.domain.research import PriceRow

KEY = "hs300_2020_2025"
MODE = "historical_hs300"
YEARS = {2020: 243, 2021: 243, 2022: 242, 2023: 242, 2024: 242, 2025: 243}
NOTICE = ("2024 年使用 BaoStock 逐日成分，其余年份按 Qlib 历史快照区间，月末更新可能滞后于实际调仓。"
          "2025 年两次合并按终止上市日换股。采用最近可见的证监会行业月度快照和 Tushare 总市值，"
          "行情按前一收盘价与当日前收参考价之比逐日衔接，停牌缺失市值不插补。历史数据可能修订，合并换股不模拟持仓转换。")


def period(start, end, cutoff, execution=False):
    start = 2020 if start is None else start
    end = 2025 if end is None else end
    if type(start) is not int or type(end) is not int or not 2020 <= start <= end <= 2025:
        raise ValueError("研究年份须在 2020—2025 以内且起止有序")
    if cutoff:
        if cutoff not in [f"{y}-01-01" for y in range(start + 1, end + 1)]:
            raise ValueError("验证起点应为研究首年之后、结束年以内的年初")
        limit = sum(YEARS[y] for y in range(start, int(cutoff[:4]))) - 1
    else:
        limit = sum(YEARS[y] for y in range(start, end + 1)) - 2 - int(execution)
    return start, end, min(limit, 240)


def select_period(members, bars, rows, closes, start, end):
    scoped = {d: codes for d, codes in members.items() if start <= d.year <= end}
    union = set.union(*scoped.values())
    if closes is not None:
        for code in list(closes):
            if code not in union:
                del closes[code]
    return scoped, {c: bars[c] for c in sorted(union)}, [r for r in rows if r.trade_date in scoped]


def load_fundamentals(path, hashes, members, closes, names, bars):
    rows, gaps, daily = [], Counter(), Counter()
    industries = {}
    symbols = set.union(*members.values())
    if Counter(d.year for d in members) != YEARS:
        raise ValueError("跨年交易日数量异常")
    if {k for k in hashes if k.startswith("fundamentals/")} != {f"fundamentals/{s}.csv" for s in symbols}:
        raise ValueError("跨年估值文件与成分不一致")
    for code in sorted(symbols):
        key = f"fundamentals/{code}.csv"
        raw = (path.parent / key).read_bytes()
        if hashlib.sha256(raw).hexdigest() != hashes[key]:
            raise ValueError("跨年估值文件校验失败")
        seen = set()
        prices = {}
        for row in csv.DictReader(io.StringIO(raw.decode())):
            d = date.fromisoformat(row["date"])
            if d in seen or d not in members or row["code"] != code:
                raise ValueError(f"{code} {d} 估值键错误")
            seen.add(d)
            if row["raw_close"]:
                price = float(row["raw_close"])
                if not math.isfinite(price) or price <= 0:
                    raise ValueError("未复权价格错误")
                prices[d] = price
            if code not in members[d]:
                continue
            group, name = row["industry"], row["name"]
            if (not group or not name or date.fromisoformat(row["snapshot_date"]) > d
                    or industries.setdefault(group, name) != name):
                raise ValueError(f"{code} {d} 行业快照错误")
            if not row["total_mv"]:
                if bars[code][d].tradestatus != "0":
                    raise ValueError(f"{code} {d} 非停牌日缺失市值")
                gaps[code] += 1
                daily[str(d)] += 1
                continue
            mv = float(row["total_mv"])
            if not math.isfinite(mv) or mv <= 0 or d not in prices:
                raise ValueError(f"{code} {d} 价格或市值错误")
            rows.append(PriceRow(d, code, prices[d], total_mv=mv, industry=group))
        if closes is not None:
            closes[code] = prices
    if names is not None:
        names.update(industries)
    total = sum(map(len, members.values()))
    if len(rows) + sum(gaps.values()) != total:
        raise ValueError("历史成分日估值不完整")
    return rows, dict(schema="qlib_baostock_v2", classification="CSRC", currency="CNY",
                      member_rows=total, matched_rows=len(rows), industry_count=len(industries),
                      excluded_by_symbol=dict(gaps), excluded_by_date=dict(daily), notice=NOTICE)


def annual_breakdown(result):
    points, accounts = defaultdict(list), defaultdict(list)
    for item in result["ic_series"]:
        points[item["date"][:4]].append(item)
    for item in result.get("execution", {}).get("daily", []):
        accounts[item["date"][:4]].append(item)
    output = []
    previous = None
    for year in sorted(points.keys() | accounts.keys()):
        row = dict(year=year, days=len(points[year]))
        for metric in ("ic", "rank_ic"):
            values = [p[metric] for p in points[year] if p[metric] is not None]
            row[metric] = fmean(values) if values else None
            row["valid_" + metric] = len(values)
        if accounts[year]:
            begin, last = previous or accounts[year][0], accounts[year][-1]
            row["account_return"] = last["equity"] / begin["equity"] - 1
            if "index_close" in last:
                row["index_return"] = last["index_close"] / begin["index_close"] - 1
                row["excess"] = row["account_return"] - row["index_return"]
            previous = last
        output.append(row)
    result["annual_breakdown"] = output
    result["historical_notice"] = NOTICE
