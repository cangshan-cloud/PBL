"""Long-only, next-open daily-bar simulation. Monetary ledger in integer fen."""
from collections import Counter, defaultdict
from math import floor, isfinite

from app.domain.enhancement import Enhancement

NOTICE = (
    "收盘选股，下一交易日开盘先卖后买，当日买入不可卖。按信号日成分等额分配，未成交买单当日撤销，"
    "退出受阻逐日重试。停牌沿用上次估值。以同日后复权与未复权收盘价之比还原开盘价，"
    "复权系数变化按红利再投资近似，零股小数折现。按前次有效成交量的 1% 限制订单，"
    "主板和创业板按 100 股整手买入，科创板至少 200 股。模拟主板 10%、主板 ST 5%、科创板及创业板 20% 涨跌幅，特殊交易日未单独建模。"
    "滑点作为额外成本，非零佣金每笔最低 5 元。期末按收盘估值，不强制平仓。日线无法验证盘口与排队成交。"
)


def _fen(value):
    return floor(value * 100 + 0.50000001)


def _charges(amount, sell, config):
    def fee(key):
        return (amount * config[key] + 5000) // 10000
    commission = max(500, fee("commission_bps")) if config["commission_bps"] else 0
    return commission, fee("stamp_bps") if sell else 0, fee("slippage_bps")


def _lot(code, quantity):
    if code.startswith("sh.688"):
        return quantity if quantity >= 200 else 0
    return quantity // 100 * 100


def _quote(bar, raw):
    if not bar or bar.tradestatus != "1" or not bar.volume or bar.volume <= 0:
        return None
    if not all(v and isfinite(v) and v > 0 for v in (bar.close, bar.open, raw)):
        raise ValueError("交易日缺少有效开盘或未复权收盘价")
    scale = bar.close / raw
    opening = bar.open / scale
    if abs(_fen(opening) / 100 - opening) > 1e-5 or abs(_fen(raw) / 100 - raw) > 1e-5:
        raise ValueError("无法按分还原开盘价或收盘价，请核对复权口径")
    return _fen(opening), _fen(raw), scale


def simulate(signals, days, bars, closes, config, *, rows=None, benchmark=None, industry_names=None):
    """No forward returns are consulted. A signal on the last day has no execution."""
    if config.get("enhancement") and (not rows or not benchmark):
        raise ValueError("指数增强需要基准点位与行业数据")
    risk = Enhancement(config["enhancement"], rows, benchmark) if config.get("enhancement") else None
    by_day = defaultdict(list)
    for x in signals:
        if x.symbol in closes:
            by_day[x.trade_date].append(x)
    if not by_day:
        raise ValueError("缺少可交易信号")
    start = min(by_day)
    days = [d for d in days if d >= start]
    if len(days) < 2:
        raise ValueError("交易模拟至少需要两个市场日，请提前样本外起点")
    initial = cash = peak = equity = config["capital"] * 100
    holdings, marks, scales, volumes = {}, {}, {}, {}
    daily, orders, gaps = [], [], Counter()
    target = []
    origin = None
    costs = Counter()
    for index, day in enumerate(days):
        prices = {}
        adjustment_cash = 0
        for code in sorted(closes):
            bar = bars[code].get(day)
            quote = _quote(bar, closes[code].get(day))
            if quote:
                prices[code] = quote
        # Translate economic holdings at the ex-date before the opening auction.
        for code in sorted(holdings):
            if code not in prices:
                continue
            _, _, scale = prices[code]
            ratio = scale / scales[code]
            if abs(ratio - 1) > 1e-8:
                exact = holdings[code] * ratio
                shares = floor(exact + 1e-8)
                adjustment_cash += round((exact - shares) * marks[code] / ratio)
                holdings[code] = shares
                costs["adjustments"] += 1

        cash += adjustment_cash
        previous = days[index - 1] if index else None
        rebalance = bool(previous and (index - 1) % config["interval"] == 0 and by_day[previous])
        if rebalance:
            ranked = sorted(by_day[previous], key=lambda x: (-x.factor, x.symbol))
            if risk:
                weights = risk.plan(previous, [x.symbol for x in ranked], config["top_n"])
                target = list(weights)
            else:
                target = [x.symbol for x in ranked[:config["top_n"]]]
            origin = previous
        budget = equity // len(target) if target else 0
        pending = []
        for code in sorted(set(holdings) | set(target)):
            held = holdings.get(code, 0)
            if code in target and not rebalance:
                continue
            if code in target and code not in marks:
                raise ValueError(f"{previous} {code} 信号日无定价")
            reference = marks[code]
            if code in prices:
                reference = max(1, floor(reference * scales[code] / prices[code][2] + 0.50000001))
            allocation = int(equity * weights[code] + 1e-6) if risk and code in target else budget
            desired = _lot(code, allocation // reference) if code in target else 0
            if desired == held and (held or code not in target):
                continue
            sell = desired < held
            pending.append((not sell, target.index(code) if code in target else -1, code,
                            abs(desired - held), reference))

        for buy, _, code, requested, reference in sorted(pending):
            bar = bars[code].get(day)
            opening = prices[code][0] if code in prices else None
            wide = code.startswith(("sh.688", "sz.30"))
            band = 20 if wide else (5 if bar and bar.is_st == "1" else 10)
            upper = (reference * (100 + band) + 50) // 100
            lower = (reference * (100 - band) + 50) // 100
            reason = ""
            if not opening:
                reason = "停牌或无成交"
            elif buy and bar.is_st != "0":
                reason = "风险警示禁买"
            elif buy and opening >= upper:
                reason = "开盘涨停"
            elif not buy and opening <= lower:
                reason = "开盘跌停"
            cap = int(volumes[code] / 100)
            qty = 0 if reason else min(requested, cap)
            if not reason:
                if qty < requested:
                    reason = "成交量限制"
                if buy or qty < holdings[code]:
                    qty = _lot(code, qty)
                    if not qty and not reason:
                        reason = "不足申报单位"
                if buy and qty:
                    if risk:
                        buffer = sum(_charges(qty * opening, False, config))
                        room, constraint = risk.room(code, previous, cash, holdings, prices, marks, buffer)
                        if room < qty * opening:
                            qty, reason = _lot(code, room // opening), constraint
                    affordable = min(qty, cash // opening)
                    while affordable:
                        gross = affordable * opening
                        deficit = gross + sum(_charges(gross, False, config)) - cash
                        if deficit <= 0:
                            break
                        affordable = max(0, affordable - (deficit + opening - 1) // opening)
                    if affordable < qty:
                        qty, reason = _lot(code, affordable), "可用资金不足"
            amount = (opening or 0) * qty
            fees = _charges(amount, not buy, config) if qty else (0, 0, 0)
            if not buy and amount and amount < sum(fees) - cash:
                qty, amount, fees, reason = 0, 0, (0, 0, 0), "可用资金不足"
            if qty:
                cash += (-amount if buy else amount) - sum(fees)
                holdings[code] = holdings.get(code, 0) + (qty if buy else -qty)
                if not holdings[code]:
                    del holdings[code]
                costs.update(commission=fees[0], stamp=fees[1], slippage=fees[2])
            if reason:
                gaps[reason] += 1
            orders.append(dict(signal_date=str(origin), date=str(day), symbol=code, side="买入" if buy else "卖出",
                               requested=requested, filled=qty, open=opening / 100 if opening else None,
                               amount=amount / 100, commission=fees[0] / 100, stamp=fees[1] / 100,
                               slippage=fees[2] / 100, reason=reason))
        for code, (_, price, scale) in prices.items():
            marks[code], scales[code], volumes[code] = price, scale, bars[code][day].volume
        assets = sum(q * marks[s] for s, q in holdings.items())
        equity = cash + assets
        peak = max(peak, equity)
        daily.append(dict(date=str(day), equity=equity / 100, cash=cash / 100, market_value=assets / 100,
                          adjustment_cash=adjustment_cash / 100, positions=len(holdings), drawdown=equity / peak - 1, rebalance=rebalance))
        if risk:
            risk.mark(day, daily[-1], holdings, marks, equity)
    notice = NOTICE.replace("按信号日成分等额分配", "按信号日行业约束分配") if risk else NOTICE
    extra = {}
    if risk:
        baseline = simulate(signals, days, bars, closes, {k: v for k, v in config.items() if k != "enhancement"})
        for row, base in zip(daily, baseline["daily"], strict=True):
            row["unconstrained_nav"] = base["equity"] / config["capital"]
        for row in daily:
            code = row["worst_industry"]
            row["industry_name"] = (industry_names or {}).get(code, code)
        extra["enhancement"] = dict(**risk.finish(daily), unconstrained_return=baseline["total_return"],
                                    unconstrained_drawdown=baseline["max_drawdown"])
    return dict(model="next_open_v1", config=config, notice=notice, daily=daily, orders=orders, **extra,
                total_return=equity / initial - 1, max_drawdown=min(x["drawdown"] for x in daily),
                filled_orders=sum(o["filled"] > 0 for o in orders), constraints=dict(gaps),
                adjustments=costs["adjustments"], **{k: costs[k] / 100 for k in ("commission", "stamp", "slippage")},
                holdings=[dict(symbol=k, shares=v, close=marks[k] / 100) for k, v in sorted(holdings.items())])
