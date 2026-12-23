"""Signal-day allocation, opening buy controls and close-of-day active risk."""
from collections import Counter, defaultdict
from math import ceil, fsum, sqrt
from statistics import fmean, stdev

NOTICE = ("收盘信号按行业下限预留名额，再按得分填充，行业内等权。对有最低配置要求的行业尽量预留一半下行偏离空间。个股或行业上限不足时保留现金。"
          "开盘按可用额度限制新增买入，停牌、整手、价格变化和调出可能造成实际偏离。"
          "收盘以账户总权益为分母，首日建仓前不计越界。调出持仓沿用最近行业。"
          "沪深300为价格指数，账户含红利再投资近似。超额为累计收益之差，跟踪误差按日主动收益样本标准差年化。")


def allocate(ranked, sectors, reference, count, cap, band):
    """Cover minimum sector weights first. Never relax an infeasible mandate."""
    buckets = defaultdict(list)
    for code in ranked:
        buckets[sectors[code]].append(code)
    required = {g: max(0., w - band) for g, w in reference.items()}
    selected = Counter()
    chosen = set()
    for g, lower in required.items():
        n = max(0, ceil(lower / cap - 1e-12))
        if n > len(buckets[g]):
            raise ValueError(f"行业 {g} 的可交易候选不足，请放宽行业偏离或个股上限")
        chosen.update(buckets[g][:n])
        selected[g] = n
    if len(chosen) > count:
        raise ValueError(f"满足行业下限至少需 {len(chosen)} 只，请增加目标持股数或放宽约束")
    # Reserve half the lower-side tolerance for rounding and drift in large
    # industries. Do not consume a slot needed by another mandatory industry.
    for g in sorted(required, key=lambda k: (-required[k], k)):
        if not required[g]:
            continue
        preferred = reference[g] - band / 2
        while (selected[g] * cap < preferred and len(chosen) < count
               and selected[g] < len(buckets[g])):
            chosen.add(buckets[g][selected[g]])
            selected[g] += 1
        required[g] = min(preferred, selected[g] * cap)
    for s in ranked:
        if len(chosen) >= count:
            break
        g = sectors[s]
        if s not in chosen and selected[g] * cap < reference.get(g, 0) + band - 1e-12:
            chosen.add(s)
            selected[g] += 1
    sizes = {g: n for g, n in selected.items() if n}
    upper = {g: min(n * cap, reference.get(g, 0) + band) for g, n in sizes.items()}
    # Tighten upper bounds only when the same capital can still be deployed.
    buffered = {g: max(required.get(g, 0), min(n * cap * .95, reference.get(g, 0) + .9 * band))
                for g, n in sizes.items()}
    if fsum(buffered.values()) >= 1:
        upper = buffered
    # Equal per-name water level, clipped at each industry's feasible interval.
    low, high = 0., cap
    for _ in range(48):
        level = (low + high) / 2
        total = fsum(min(upper[g], max(required.get(g, 0), level*n)) for g, n in sizes.items())
        if total <= 1:
            low = level
        else:
            high = level
    weights = {g: min(upper[g], max(required.get(g, 0), low*n)) / n for g, n in sizes.items()}
    return {s: weights[sectors[s]] for s in ranked if s in chosen}


class Enhancement:
    def __init__(self, config, rows, benchmark):
        self.cap = config["stock_cap_pct"] / 100
        self.band = config["industry_band_pct"] / 100
        self.prices, weights, self.info = benchmark
        self.classifications = defaultdict(dict)
        self.refs = defaultdict(Counter)
        self.sectors = {}
        self.targets = []
        for row in rows:
            self.classifications[row.trade_date][row.symbol] = row.industry
            if not weights:
                self.refs[row.trade_date][row.industry] += row.total_mv
        if weights:
            for day, group in weights.items():
                for code, w in group.items():
                    self.refs[day][self.classifications[day].get(code, "未分类")] += w
        for day, sectors in self.refs.items():
            total = fsum(sectors.values())
            self.refs[day] = {g: w / total for g, w in sectors.items()}

    def plan(self, day, ranked, count):
        result = allocate(ranked, self.sectors, self.refs[day], count, self.cap, self.band)
        self.targets.append(dict(date=str(day), weights=result, cash=max(0, 1 - fsum(result.values()))))
        return result

    def room(self, code, day, cash, holdings, prices, marks, fee_buffer):
        # Mark blocked holdings as well, so a failed sale cannot release capacity.
        values = {s: q * (prices[s][0] if s in prices else marks[s]) for s, q in holdings.items()}
        nav = cash + sum(values.values()) - fee_buffer
        sector = self.sectors[code]
        used = sum(v for s, v in values.items() if self.sectors[s] == sector)
        stock_room = int(nav * self.cap) - values.get(code, 0)
        sector_room = int(nav * (self.refs[day].get(sector, 0) + self.band)) - used
        return max(0, min(stock_room, sector_room)), "个股上限" if stock_room <= sector_room else "行业上限"

    def mark(self, day, point, holdings, marks, equity):
        self.sectors.update(self.classifications[day])
        actual = Counter()
        weights = {s: q * marks[s] / equity for s, q in holdings.items()}
        for code, w in weights.items():
            actual[self.sectors[code]] += w
        ref = self.refs[day]
        worst = max(sorted(ref.keys() | actual.keys()), key=lambda g: abs(actual[g] - ref.get(g, 0)))
        gap = actual[worst] - ref.get(worst, 0)
        point.update(index_close=self.prices[day], max_stock_weight=max(weights.values(), default=0),
                     largest_holding=max(weights, key=weights.get, default=None),
                     worst_industry=worst, industry_weight=actual[worst],
                     industry_reference=ref.get(worst, 0), industry_gap=gap)

    def finish(self, daily):
        active = []
        first = daily[0]
        for i, row in enumerate(daily):
            nav = row["index_close"] / first["index_close"]
            diff = row["equity"] / first["equity"] - nav
            if i:
                prev = daily[i-1]
                active.append(row["equity"] / prev["equity"] - row["index_close"] / prev["index_close"])
            row.update(index_nav=nav, excess_return=diff, active_return=active[-1] if i else None)
        sd = stdev(active) if len(active) > 1 else None
        return dict(**self.info, notice=NOTICE, targets=self.targets,
                    index_return=daily[-1]["index_nav"] - 1, excess_return=daily[-1]["excess_return"],
                    tracking_error=sd * sqrt(252) if sd is not None else None,
                    information_ratio=fmean(active) / sd * sqrt(252) if sd and sd > 1e-14 else None,
                    stock_breach_days=sum(r["max_stock_weight"] > self.cap + 1e-12 for r in daily[1:]),
                    industry_breach_days=sum(abs(r["industry_gap"]) > self.band + 1e-12 for r in daily[1:]))
