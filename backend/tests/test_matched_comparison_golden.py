"""Hand-derived oracle for the matched stock-date IC comparison."""

import math
import sys
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.research import Observation, evaluate
from app.domain.time_split import evaluate_time_split
from app.models import RunStatus
from app.services.comparisons import _matched_ic_summary, compare_runs, comparison_csv, comparison_html
from app.services.observation_artifact import create_observation_artifact


class MatchedComparisonGoldenTests(unittest.TestCase):
    def test_matched_ic_uses_only_dates_valid_for_every_run_after_stock_intersection(self):
        days = [date(2025, 1, day) for day in (2, 3, 6, 7, 8)]
        cutoff = days[3].isoformat()
        params = {"groups": 2, "winsorize": False, "standardize": False, "mad_scale": 3.0}
        dataset = SimpleNamespace(dataset_key="sample", quality_report={}, checksum="a" * 64, version="1")
        runs = []
        with TemporaryDirectory() as directory:
            for run_id, tail in (("left", (1, 0)), ("right", (0, -1))):
                # Each run has an extra stock, so every original IC is defined.
                # Only A and B survive the join. Their first three ICs are +1, -1, +1.
                # During validation the two runs are constant on opposite dates.
                observations = []
                for day, value in zip(days, (1, -1, 1, *tail)):
                    observations.extend((Observation(day, "A", 0, 0),
                                         Observation(day, "B", value, .01),
                                         Observation(day, run_id, 2, .02)))
                metrics = evaluate(observations, **params)
                metrics["time_split"] = evaluate_time_split(observations, cutoff, **params)
                experiment = SimpleNamespace(name=run_id, dataset_version_id="sample", dataset_version=dataset,
                                             code_version="test", parameters={**params, "validation_start_date": cutoff})
                runs.append(SimpleNamespace(
                    id=run_id, experiment=experiment, status=RunStatus.SUCCESS, finished_at=None,
                    artifacts=[SimpleNamespace(artifact_type="metrics", content=metrics),
                               create_observation_artifact(run_id, observations, Path(directory))],
                ))
            result = compare_runs(runs)

        self.assertEqual(result["common_ic_date_count"], 5)
        self.assertEqual(result["common_validation_ic_date_count"], 2)
        matched = result["matched_sample"]
        self.assertTrue(matched["available"])
        self.assertEqual(matched["observation_count"], 10)
        self.assertEqual(matched["date_count"], 5)
        self.assertEqual(matched["min_valid_ic_dates"], 3)
        self.assertTrue(matched["ic_date_sets_differ"])
        for item in matched["items"]:
            self.assertEqual(item["valid_ic_dates"], 3)
            self.assertAlmostEqual(item["retention_ratio"], 2 / 3)
            self.assertAlmostEqual(item["ic_mean"], 1 / 3)
            self.assertAlmostEqual(item["rank_ic_mean"], 1 / 3)
            self.assertAlmostEqual(item["ic_positive_ratio"], 2 / 3)
            self.assertAlmostEqual(item["icir"], 1 / math.sqrt(8))
        validation = result["matched_validation_sample"]
        self.assertFalse(validation["available"])
        self.assertEqual(validation["min_valid_ic_dates"], 0)
        self.assertTrue(all(item["ic_mean"] is None for item in validation["items"]))
        self.assertFalse(result["comparable"])
        self.assertIn("共同有效 IC", validation["reason"])
        csv_text, html_text = comparison_csv(result).decode("utf-8-sig"), comparison_html(result)
        for exported in (csv_text, html_text):
            self.assertIn(validation["reason"], exported)
            self.assertIn("摘要仅统计共同有效日期", exported)
        self.assertIn("共同有效IC日,3", csv_text)
        self.assertIn("共同有效 IC 日 3 天", html_text)

    def test_three_date_intersection_matches_hand_derived_ic(self):
        dates = (date(2025, 1, 2), date(2025, 1, 3), date(2025, 1, 6))
        symbols = ("A", "B", "C")
        returns = (0.00, 0.01, 0.02)
        factors = (
            ((0, 1, 2), (2, 1, 0), (1, 0, 2)),
            ((2, 1, 0), (0, 1, 2), (1, 2, 0)),
        )
        maps = []
        for run_factors in factors:
            points = {}
            for day, daily_factors in zip(dates, run_factors):
                for symbol, factor, forward_return in zip(symbols, daily_factors, returns):
                    points[(day, symbol)] = Observation(day, symbol, factor, forward_return)
            maps.append(points)
        # This extreme observation exists only in run 1 and must not affect the intersection.
        maps[0][(dates[0], "X")] = Observation(dates[0], "X", 99.0, 0.99)
        keys = set(maps[0]) & set(maps[1])
        params = {"groups": 2, "winsorize": False, "standardize": False,
                  "mad_scale": 3.0, "transaction_cost_bps": 0.0}
        runs = [SimpleNamespace(experiment=SimpleNamespace(parameters=params)) for _ in range(2)]
        items = [{"run_id": "run-a"}, {"run_id": "run-b"}]

        result = _matched_ic_summary(runs, items, maps, keys, [10, 9])

        self.assertTrue(result["available"])
        self.assertEqual(result["observation_count"], 9)
        self.assertEqual(result["date_count"], 3)
        self.assertEqual(result["label_mismatch_count"], 0)
        self.assertEqual(result["min_valid_ic_dates"], 3)
        self.assertEqual(result["evidence"]["level"], "insufficient")
        self.assertAlmostEqual(result["min_retention_ratio"], 0.9)
        self.assertEqual([item["source_observation_count"] for item in result["items"]], [10, 9])
        self.assertEqual([item["retention_ratio"] for item in result["items"]], [0.9, 1.0])
        for actual, sign, positive_ratio in zip(result["items"], (1, -1), (2 / 3, 1 / 3)):
            self.assertEqual(actual["valid_ic_dates"], 3)
            self.assertAlmostEqual(actual["ic_mean"], sign / 6)
            self.assertAlmostEqual(actual["rank_ic_mean"], sign / 6)
            self.assertAlmostEqual(actual["icir"], sign / math.sqrt(26))
            self.assertAlmostEqual(actual["ic_positive_ratio"], positive_ratio)


if __name__ == "__main__":
    unittest.main()
