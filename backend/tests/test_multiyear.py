import hashlib
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import multiyear as m
from app.services.reports import _annual_section
from app.schemas import HistoricalResearchRequest


class MultiYearTests(unittest.TestCase):
    def test_chain_matches_ex_dividend_reference(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from tools.build_hs300_multiyear import chain_factor
        self.assertEqual(chain_factor(None, "", 1.), 1.)
        scale = chain_factor(32.28, "32.13", 1.)
        self.assertAlmostEqual(32.15 * scale / 32.28, 32.15 / 32.13)
        self.assertEqual(chain_factor(32.15, "32.15", scale), scale)
        with self.assertRaises(ValueError):
            chain_factor(32.28, "0", 1.)


    def test_period_limits_and_cutoff(self):
        self.assertEqual(m.period(None, None, None), (2020, 2025, 240))
        self.assertEqual(m.period(2024, 2024, None, True)[2], 239)
        self.assertEqual(m.period(2020, 2020, None, True)[2], 240)
        self.assertEqual(m.period(2022, 2023, "2023-01-01", True)[2], 240)
        for args in [(2021, 2020, None), (2020, 2026, None), (2023, 2024, "2023-01-01"),
                     (2022, 2024, "2024-07-01"), (2021, 2022, "2023-01-01")]:
            with self.assertRaises(ValueError):
                m.period(*args)
        with self.assertRaises(ValueError):
            HistoricalResearchRequest(dataset_version_id="x", start_year=2019)

    def test_scope_keeps_signal_history_and_next_market_day(self):
        a, b, c = date(2021, 12, 31), date(2022, 12, 30), date(2023, 1, 3)
        bars = {"X": {a: 10, b: 12, c: 13}, "Y": {a: 9}}
        closes = bars.copy()
        members, scoped, rows = m.select_period({a: {"Y"}, b: {"X"}, c: {"Y"}}, bars,
            [SimpleNamespace(trade_date=d) for d in (a, b, c)], closes, 2022, 2022)
        self.assertEqual(members, {b: {"X"}})
        self.assertEqual(scoped, {"X": bars["X"]})
        self.assertEqual(closes, scoped)
        self.assertEqual([r.trade_date for r in rows], [b])

    def test_annual_chain_and_missing_ic(self):
        values = [("2020-12-30", 100, 100), ("2020-12-31", 120, 100), ("2021-01-04", 108, 105)]
        result = dict(ic_series=[dict(date=d, ic=None, rank_ic=0.1) for d, _, _ in values],
                      execution=dict(daily=[dict(date=d, equity=v, index_close=i) for d, v, i in values]))
        m.annual_breakdown(result)
        a, b = result["annual_breakdown"]
        self.assertIsNone(a["ic"])
        self.assertAlmostEqual(a["account_return"], .2)
        self.assertAlmostEqual(b["excess"], -.15)
        self.assertIn("-10.00%", _annual_section(result))
        del result["execution"]
        m.annual_breakdown(result)
        self.assertNotIn("account_return", result["annual_breakdown"][0])

    @patch.object(m, "YEARS", {2022: 1})
    def test_missing_cap_only_allowed_on_suspension_and_no_future_industry(self):
        d = date(2022, 1, 4)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manifest.json"
            key = "fundamentals/X.csv"
            (path.parent / key).parent.mkdir()
            def read(stamp, status):
                raw = ("date,code,raw_close,snapshot_date,industry,name,total_mv\n"
                       f"{d},X,10,{stamp},A,Group,\n").encode()
                (path.parent / key).write_bytes(raw)
                return m.load_fundamentals(path, {key: hashlib.sha256(raw).hexdigest()}, {d: {"X"}},
                                           None, None, {"X": {d: SimpleNamespace(tradestatus=status)}})
            self.assertEqual(read(d, "0")[1]["excluded_by_symbol"], {"X": 1})
            with self.assertRaises(ValueError):
                read(d, "1")
            with self.assertRaises(ValueError):
                read("2022-01-05", "0")
