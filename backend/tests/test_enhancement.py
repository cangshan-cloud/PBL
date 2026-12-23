import hashlib
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.enhancement import Enhancement, allocate
from app.domain.execution import simulate
from app.domain.historical_research import HistoricalBar
from app.domain.research import Observation, PriceRow
from app.schemas import ExecutionConfig
from app.services.benchmark import INDEX, WEIGHTS, load_benchmark

A, B, C = "sh.600000", "sz.000001", "sz.000002"
DAYS = [date(2024, 1, 2) + timedelta(days=i) for i in range(3)]


class EnhancementTests(unittest.TestCase):
    def test_allocation_reserves_lower_bands_and_keeps_cash(self):
        sectors = {A: "X", B: "X", C: "Y"}
        ref = {"X": .65, "Y": .35}
        w = allocate([A, B, C], sectors, ref, 2, .6, .1)
        self.assertEqual(set(w), {A, C})
        self.assertTrue(.55 <= w[A] <= .6 and .25 <= w[C] <= .45)
        self.assertAlmostEqual(sum(w.values()), 1)
        w = allocate([A, B, C], sectors, ref, 3, .2, .5)
        self.assertAlmostEqual(sum(w.values()), .6)
        with self.assertRaisesRegex(ValueError, "至少需"):
            allocate([A, B, C], sectors, ref, 1, .6, .1)
        with self.assertRaisesRegex(ValueError, "候选不足"):
            allocate([A, B], sectors, ref, 2, .6, .1)

    def test_suspended_holding_consumes_sector_capacity(self):
        rows = [PriceRow(DAYS[0], s, 10, total_mv=1, industry=g)
                for s, g in [(A, "X"), (B, "X"), (C, "Y")]]
        weights = {DAYS[0]: {A: .2, B: .1, C: .7}}
        risk = Enhancement(dict(stock_cap_pct=50, industry_band_pct=10), rows, ({DAYS[0]: 100}, weights, {}))
        risk.mark(DAYS[0], {}, {}, {}, 10000)
        self.assertEqual(risk.room(B, DAYS[0], 6000, {A: 4}, {}, {A: 1000}, 0), (0, "行业上限"))

    def test_prices_never_drive_selection_and_reconciliation_detects_tampering(self):
        from tools.verify_research_result_consistency import verify_execution
        signals = [Observation(d, s, float(s == A), float("nan")) for d in DAYS for s in (A, B)]
        rows = [PriceRow(d, s, 10, industry=s, total_mv=100) for d in DAYS for s in (A, B)]
        bars = {s: dict.fromkeys(DAYS, HistoricalBar(10, 1, 1000000, "1", "0", 10)) for s in (A, B)}
        closes = {s: dict.fromkeys(DAYS, 10) for s in (A, B)}
        cfg = ExecutionConfig(top_n=2, capital=10000, commission_bps=0, slippage_bps=0,
                              enhancement=dict(stock_cap_pct=50, industry_band_pct=5)).model_dump()

        def run(prices):
            return simulate(signals, DAYS, bars, closes, cfg, rows=rows,
                            benchmark=(dict(zip(DAYS, prices)), {}, {}))

        sim = run([100, 110, 99])
        self.assertEqual(sim["orders"], run([100, 50, 200])["orders"])
        self.assertAlmostEqual(sim["enhancement"]["excess_return"], .01)
        self.assertAlmostEqual(sim["enhancement"]["tracking_error"], (.02 * 252) ** .5)
        self.assertAlmostEqual(sim["enhancement"]["information_ratio"], 0.)
        verify_execution(sim, cfg, list(map(str, DAYS)))
        sim["enhancement"]["tracking_error"] += .01
        with self.assertRaisesRegex(ValueError, "tracking_error"):
            verify_execution(sim, cfg, list(map(str, DAYS)))

    def test_snapshot_membership_alignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "benchmark").mkdir()
            members = {DAYS[0]: {A, B}}
            bars = [[str(DAYS[0]), "100", "101"]]
            def check(series, weights):
                prices = {"code": 0, "data": {"sh000300": {"day": series}}}
                (root / INDEX).write_bytes(json.dumps(prices).encode())
                (root / WEIGHTS).write_bytes(("date,code,weight\n" + weights).encode())
                hashes = {k: hashlib.sha256((root / k).read_bytes()).hexdigest() for k in (INDEX, WEIGHTS)}
                path = root / "manifest.json"
                path.write_bytes(json.dumps({"file_sha256": hashes}).encode())
                return load_benchmark(path, hashlib.sha256(path.read_bytes()).hexdigest(), members)
            weights = f"{DAYS[0]},{A},0.4\n{DAYS[0]},{B},0.6\n"
            self.assertEqual(check(bars, weights)[1][DAYS[0]][B], .6)
            for series, data in [(bars * 2, weights), ([], weights), (bars, weights * 2),
                                 (bars, weights.replace(B, C)), (bars, weights.replace("0.6", "0.1"))]:
                with self.assertRaises(ValueError):
                    check(series, data)
