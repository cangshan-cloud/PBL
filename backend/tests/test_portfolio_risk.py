import sys
import unittest
from datetime import date
from math import sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.domain.portfolio_risk import portfolio_risk
from app.domain.research import Observation, evaluate


def sample(values):
    return portfolio_risk([{"date": str(i), "net_return": v} for i, v in enumerate(values)],
                          values, [0.] * len(values))


class PortfolioRiskTests(unittest.TestCase):
    def test_initial_peak_and_first_recovery(self):
        risk = sample([-.2, .25, .1, -.05, .1])
        net = risk["net"]
        self.assertAlmostEqual(net["max_drawdown"], -.2)
        self.assertEqual((net["peak"], net["trough"], net["recovery"]), (None, "0", "1"))
        self.assertEqual(net["underwater_days"], 2)
        self.assertAlmostEqual(risk["daily"][3]["net_drawdown"], -.05)

    def test_later_deeper_trough_resets_recovery(self):
        net = sample([.1, -.1, .2, -.2, -.1])["net"]
        self.assertEqual((net["peak"], net["trough"], net["recovery"]), ("2", "4", None))
        self.assertAlmostEqual(net["max_drawdown"], -.28)

    def test_sample_variance_and_tracking_error(self):
        risk = sample([.01, .03])
        self.assertAlmostEqual(risk["tracking_error"], sqrt(.0002 * 252))
        self.assertAlmostEqual(risk["net"]["annual_volatility"], sqrt(.0002 * 252))
        self.assertAlmostEqual(risk["net"]["sharpe"], sqrt(504))
        self.assertAlmostEqual(risk["information_ratio"], sqrt(504))
        self.assertAlmostEqual(risk["excess_return"], .0403)
        self.assertEqual(risk["net"]["max_drawdown"], 0)
        self.assertIsNone(risk["net"]["trough"])

    def test_unavailable_and_wiped_out_paths(self):
        self.assertEqual(sample([])["status"], "no_group_days")
        self.assertIsNone(sample([.1])["net"]["annual_volatility"])
        flat = sample([.01, .01])
        self.assertEqual(flat["net"]["annual_volatility"], 0)
        self.assertIsNone(flat["net"]["sharpe"])
        self.assertIsNone(flat["information_ratio"])
        invalid = sample([-.1, -1, .2])
        self.assertEqual(invalid["net"]["status"], "invalid_nav")
        self.assertTrue(all(p["net_drawdown"] is None for p in invalid["daily"]))
        self.assertIsNone(invalid["excess_return"])

    def test_unequal_bucket_sizes_gaps_and_costs(self):
        observations = [Observation(date(2024, 1, d), str(i), i if d != 3 else 1, r)
                        for d in (2, 3, 4) for i, r in enumerate((.01, .02, .09))]
        result = evaluate(observations, 2, transaction_cost_bps=20)
        risk = result["portfolio_risk"]
        self.assertEqual([p["date"] for p in risk["daily"]], ["2024-01-02", "2024-01-04"])
        self.assertAlmostEqual(risk["daily"][0]["benchmark_return"], .04)
        self.assertAlmostEqual(risk["daily"][0]["net_return"], .09 - .015 - .004)
        self.assertAlmostEqual(risk["net"]["total_return"], result["long_short_net_total_return"])
        self.assertAlmostEqual(risk["excess_return"], 1.09 ** 2 - 1.04 ** 2)
