import math
import sys
import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from statistics import pstdev

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.domain.neutralization import neutralize, paired_summary
from app.domain.research import Observation, PriceRow
from app.services.cn_csv_adapter import adapt_cn_stock_csv
from app.services.reports import _research_brief


class ExposureTests(unittest.TestCase):
    def setUp(self):
        day = date(2025, 1, 6)
        self.rows = [PriceRow(day, str(i), 10, total_mv=math.exp(i % 3), industry="AB"[i // 3])
                     for i in range(6)]
        self.obs = [Observation(day, str(i), value, i / 100) for i, value in enumerate((11, 10, 15, 21, 20, 25))]

    def test_joint_ols_by_hand_and_unit_invariance(self):
        # Signal is 10 or 20 plus 2 * log(cap) plus [1,-2,1] within both industries.
        for units in (1, 10000):
            rows = [replace(r, total_mv=r.total_mv * units) for r in self.rows]
            result, info = neutralize(self.obs, rows, "industry_size", standardize=False)
            for item, original, expected in zip(result, self.obs, [1, -2, 1] * 2):
                self.assertAlmostEqual(item.factor, expected)
                self.assertEqual(item.forward_return, original.forward_return)
            self.assertEqual(info["daily"][0]["residual_df"], 3)
            self.assertLess(abs(info["daily"][0]["log_size_correlation"]), 1e-12)

    def test_industry_changes_and_size_only(self):
        tomorrow = self.rows[0].trade_date + timedelta(days=1)
        rows = self.rows + [replace(r, trade_date=tomorrow, industry="A") for r in self.rows]
        signals = self.obs + [replace(o, trade_date=tomorrow) for o in self.obs]
        result, info = neutralize(signals, rows, "industry", standardize=False)
        self.assertEqual([r["industry_count"] for r in info["daily"]], [2, 1])
        self.assertAlmostEqual(result[0].factor, -1)
        self.assertAlmostEqual(result[6].factor, -6)
        size, info = neutralize(self.obs, self.rows, "size", standardize=True)
        self.assertAlmostEqual(pstdev([p.factor for p in size]), 1)
        self.assertAlmostEqual(info["daily"][0]["log_size_correlation"], 0)

    def test_missing_singular_and_exhausted_samples(self):
        for rows in ([replace(r, industry=None) for r in self.rows],
                     [replace(r, total_mv=0) for r in self.rows],
                     [replace(r, industry=r.symbol) for r in self.rows],
                     [replace(r, total_mv=1) for r in self.rows], self.rows[1:]):
            with self.assertRaises(ValueError):
                neutralize(self.obs, rows, "industry_size", standardize=True)
        exact = [replace(o, factor=float(i % 3 + 10)) for i, o in enumerate(self.obs)]
        result, info = neutralize(exact, self.rows, "industry_size", standardize=True)
        self.assertTrue(info["daily"][0]["zero_residual"])
        self.assertEqual([r.factor for r in result], [0] * 6)

    def test_paired_dates_and_missing_month(self):
        a = {"ic_series": [{"date": "2025-01-02", "ic": .1, "rank_ic": None},
                           {"date": "2025-02-02", "ic": None, "rank_ic": None}]}
        self.assertEqual(paired_summary(a, a)["paired_days"], 0)
        self.assertIn("<td>2025-02</td><td>0 / 1</td><td>—</td>", _research_brief(a))

    def test_industry_alias_and_text(self):
        csv = "日期,股票代码,收盘价,所属行业,总市值\n20250106,000001.SZ,10,行业甲,250\n"
        self.assertIn("行业甲", adapt_cn_stock_csv(csv.encode()).content.decode())
