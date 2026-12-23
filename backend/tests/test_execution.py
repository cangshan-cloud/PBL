import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.execution import simulate
from app.domain.historical_research import HistoricalBar
from app.domain.research import Observation
from app.schemas import ExecutionConfig


def bar(opening=10, close=10, scale=1, volume=1000000, st="0"):
    return HistoricalBar(close*scale, 1, volume, "1" if volume else "0", st, opening*scale)


A, B = "sh.600000", "sz.000001"


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.days = [date(2024, 1, 2) + timedelta(days=i) for i in range(5)]
        self.bars = {s: dict.fromkeys(self.days, bar()) for s in (A, B)}
        self.closes = {s: dict.fromkeys(self.days, 10) for s in (A, B)}
        self.signals = [Observation(d, s, float(s == (A if i == 0 else B)), float("nan"))
                        for i, d in enumerate(self.days) for s in (A, B)]

    def run_sim(self, **changes):
        cfg = dict(capital=10000, top_n=1, interval=1, commission_bps=0, stamp_bps=0, slippage_bps=0)
        return simulate(self.signals, self.days, self.bars, self.closes,
                        ExecutionConfig(**{**cfg, **changes}).model_dump())

    def test_next_open_t_plus_one_and_sell_before_buy(self):
        self.bars[A][self.days[1]] = bar(9.5)
        r = self.run_sim()
        buy, sell, rotate = r["orders"][:3]
        self.assertEqual((buy["open"], buy["filled"], buy["date"]), (9.5, 1000, str(self.days[1])))
        self.assertEqual((sell["symbol"], sell["date"], sell["side"]), (A, str(self.days[2]), "卖出"))
        self.assertEqual((rotate["symbol"], rotate["filled"]), (B, 1000))
        self.assertEqual(r["daily"][-1]["equity"], 10500)

    def test_blocked_exit_is_carried_and_retried_between_rebalances(self):
        self.bars[A][self.days[3]] = bar(9)
        r = self.run_sim(interval=2)
        self.assertEqual(r["constraints"]["开盘跌停"], 1)
        self.assertEqual(r["daily"][3]["market_value"], 10000)
        self.assertEqual(r["orders"][-1]["date"], str(self.days[4]))
        self.assertEqual(r["orders"][-1]["signal_date"], str(self.days[2]))
        self.assertEqual(r["daily"][-1]["cash"], 10000)

    def test_no_replacement_on_missing_label_suspension_limit_or_st(self):
        for quote, reason in [(bar(volume=0), "停牌或无成交"), (bar(11), "开盘涨停"), (bar(st="1"), "风险警示禁买")]:
            self.bars[A][self.days[1]] = quote
            r = self.run_sim(interval=5)
            self.assertEqual(r["orders"][0]["reason"], reason)
            self.assertEqual(r["filled_orders"], 0)

    def test_fee_floor_slippage_tax_and_cash(self):
        r = self.run_sim(commission_bps=3, stamp_bps=5, slippage_bps=5)
        buy, sell = r["orders"][:2]
        self.assertEqual((buy["filled"], buy["commission"], buy["stamp"], buy["slippage"]), (900, 5, 0, 4.5))
        self.assertEqual(sell["stamp"], 4.5)
        self.assertTrue(all(x["cash"] >= 0 for x in r["daily"]))
        self.assertEqual(r["daily"][1]["cash"], 990.5)

    def test_prior_volume_and_split_reinvestment(self):
        self.bars[A][self.days[0]] = bar(volume=21000)
        self.bars[A][self.days[1]] = bar(volume=500)
        r = self.run_sim(interval=5)
        self.assertEqual(r["orders"][0]["filled"], 200)
        for day in self.days[2:]:
            self.bars[A][day] = bar(5, 5, scale=2)
            self.closes[A][day] = 5
        result = self.run_sim(interval=5)
        self.assertEqual(result["holdings"][0]["shares"], 400)
        self.assertEqual(result["total_return"], 0)
        self.assertEqual(result["adjustments"], 1)

    def test_requires_an_execution_day_and_verified_price(self):
        self.closes[A].pop(self.days[1])
        with self.assertRaisesRegex(ValueError, "收盘价"):
            self.run_sim()
        self.signals = self.signals[-2:]
        with self.assertRaisesRegex(ValueError, "两个市场日"):
            self.run_sim()

    def test_cash_audit_rejects_changed_ledger(self):
        from tools.verify_research_result_consistency import verify_execution
        r = self.run_sim(commission_bps=3, stamp_bps=5, slippage_bps=5)
        dates = list(map(str, self.days))
        verify_execution(r, r["config"], dates)
        r["daily"][1]["cash"] += 0.01
        with self.assertRaisesRegex(ValueError, "cash"):
            verify_execution(r, r["config"], dates)
