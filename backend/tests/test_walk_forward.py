import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.factors import calculate_factor
from app.domain.research import PriceRow, calendar_positions
from app.domain.weight_optimizer import fit_icir, options, project, training_turnover
from app.domain.walk_forward import fit_weights, walk_forward


class RollingTests(unittest.TestCase):
    def test_quadratic_constraints_and_signed_budget(self):
        target = {"a": .8, "b": -.15, "c": .05}
        penalty = dict.fromkeys(target, 0.)
        config = options({"max_weight": .5}, 3)
        weights = project(target, penalty, None, config)
        for k, value in zip(target, [.5, -.3, .2]):
            self.assertAlmostEqual(weights[k], value)
        config["max_weight"] = 1.
        correlated = project(target, {**penalty, "a": .9}, None, config)
        self.assertLess(correlated["a"], target["a"])
        prev = {"a": -.6, "b": -.3, "c": .1}
        stable = project(target, penalty, prev, {**config, "turnover_penalty": 5})
        self.assertLess(stable["a"], 0)
        self.assertAlmostEqual(sum(map(abs, stable.values())), 1.)
        self.assertLess(sum(abs(stable[k] - prev[k]) for k in prev),
                        sum(abs(target[k] - prev[k]) for k in prev))
        with self.assertRaisesRegex(ValueError, "上限"):
            options({"max_weight": .32}, 3)
        with self.assertRaisesRegex(ValueError, "不足"):
            project({"a": 0., "b": 1.}, penalty, None, options({}, 2))

    def test_training_holdings_do_not_bridge_gaps_or_include_first_entry(self):
        holdings = {1: {"a": ({"A", "B"}, {"Y"})},
                    2: {"a": ({"A", "C"}, {"X"})},
                    4: {"a": ({"A", "C"}, {"X"})}}
        self.assertEqual(training_turnover([1, 2, 3, 4], holdings, ["a"]),
                         {"holding_turnover": {"a": 3.}, "holding_transitions": 1})
        with self.assertRaisesRegex(ValueError, "相邻"):
            training_turnover([2, 3, 4], holdings, ["a"])
        target = {"a": .5, "b": -.5}
        actual = project(target, {"a":0., "b":0.}, None, options({"max_weight":1, "holding_penalty":1}, 2),
                         {"a":3., "b":0.})
        self.assertAlmostEqual(actual["a"], .2)
        self.assertAlmostEqual(actual["b"], -.8)

    def test_icir_zero_dispersion_and_hand_calculation(self):
        valid = [{"a": .1, "b": -.3, "c": .2}, {"a": .3, "b": .1, "c": .2}]
        fit = {"weights": {}, "mean_ic": {"a": .2, "b": -.1, "c": .2}}
        fit_icir(fit, valid, list(valid[0]), None, None, {})
        self.assertAlmostEqual(fit["icir"]["a"], 2.)
        self.assertAlmostEqual(fit["weights"]["a"], .8)
        self.assertAlmostEqual(fit["weights"]["b"], -.2)
        self.assertIsNone(fit["icir"]["c"])
        self.assertEqual(fit["weights"]["c"], 0.)
        with self.assertRaisesRegex(ValueError, "ICIR"):
            fit_icir(fit, valid[:1], list(valid[0]), None, None, {})

    def test_optimized_weights_ignore_future_shock(self):
        initial = self.run_case(method="optimized")[3]["folds"][0]
        shocked = self.run_case(method="optimized", shock=True)[3]["folds"][0]
        for key in ("weights", "icir", "correlations", "redundancy", "holding_turnover"):
            self.assertEqual(initial[key], shocked[key])

    def test_signed_normalization_and_joint_threshold(self):
        days = list(range(20))
        history = {d: {"a": -0.3, "b": 0.1 if d < 16 else None} for d in days}
        fit = fit_weights(days, history, ["a", "b"])
        self.assertEqual(fit["valid_days"], 16)
        self.assertAlmostEqual(fit["weights"]["a"], -0.75)
        self.assertAlmostEqual(fit["weights"]["b"], 0.25)
        history[0]["a"] = None
        with self.assertRaisesRegex(ValueError, "80%"):
            fit_weights(days, history, ["a", "b"])
        with self.assertRaisesRegex(ValueError, "接近零"):
            fit_weights(days, {d: {"a": 0., "b": 0.} for d in days}, ["a", "b"])

    def run_case(self, *, drop=False, shock=False, cutoff=None, mode="none", method="rolling_ic"):
        start = date(2024, 1, 1)
        rows = [PriceRow(start + timedelta(days=d), str(s),
                         (10 + s + (d + 1) * (s + 1) ** 2 / 100) * (3 if shock and d >= 21 and s == 0 else 1),
                         total_mv=10 + s ** 2, pe=(s + 1) % 4)
                for d in range(37) for s in range(8) if not (drop and d == 22 and s == 7)]
        pos = calendar_positions(rows)
        components = {k: calculate_factor(k, rows, market_positions=pos, include_unlabeled=True)
                      for k in ("market_cap", "pe")}
        return walk_forward(components, rows, pos, {"weighting": method, "holding_penalty": 1., "max_weight": .8, "groups": 2, "training_window": 20, "rebalance_interval": 6,
                            "transaction_cost_bps": 10, "validation_start_date": cutoff, "neutralization": mode})

    def test_future_label_and_missing_next_row_cannot_change_signal(self):
        for mode in ("none", "size"):
            scores, _, _, plan, _ = self.run_case(mode=mode)
            dropped, _, _, missing, _ = self.run_case(drop=True, mode=mode)
            self.assertEqual(missing["excluded_labels"], 1)
            day = date(2024, 1, 22)
            self.assertEqual([x for x in scores if x.trade_date == day and x.symbol != "7"],
                             [x for x in dropped if x.trade_date == day])
            changed = self.run_case(shock=True, mode=mode)[3]
            self.assertEqual(changed["folds"][0]["weights"], plan["folds"][0]["weights"])
            self.assertNotEqual(changed["folds"][1]["weights"], plan["folds"][1]["weights"])

    def test_embargo_partial_tail_and_cutoff(self):
        scores, _, _, plan, _ = self.run_case()
        self.assertEqual([f["test_days"] for f in plan["folds"]], [6, 6, 3])
        for i, fold in enumerate(plan["folds"]):
            begin = date.fromisoformat(fold["test_start"])
            self.assertEqual(str(begin - timedelta(days=2)), fold["train_end"])
            self.assertEqual(str(begin - timedelta(days=1)), fold["embargo"])
            self.assertEqual(str(begin - timedelta(days=21)), fold["train_start"])
            if i:
                self.assertEqual(fold["embargo"], plan["folds"][i - 1]["test_end"])
        self.assertEqual(len(scores), 15 * 8)
        self.assertEqual(self.run_case(cutoff="2024-02-01")[3]["folds"][0]["test_days"], 5)
        for cutoff in ("2024-01-21", "2024-02-06"):
            with self.assertRaisesRegex(ValueError, "历史不足"):
                self.run_case(cutoff=cutoff)
