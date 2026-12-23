import hashlib
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.domain import financial
from app.domain.factors import calculate_factor
from app.domain.historical_research import HistoricalBar, calculate_historical_observations
from app.services.cn_csv_adapter import adapt_cn_stock_csv
from app.services.sample_data import load_price_file

D = date.fromisoformat


class FinancialTests(unittest.TestCase):
    def test_announcement_lag_old_restatement_and_new_annual(self):
        events = [(D("2024-03-01"), D("2023-12-31"), (2, 10, 5, -7)),
                  (D("2024-04-23"), D("2024-03-31"), (.5, 12, 1, 0)),
                  (D("2024-04-25"), D("2023-12-31"), (3, 9, 2, 200))]
        dates = list(map(D, ["2024-03-01", "2024-03-04", "2024-04-23", "2024-04-24", "2024-04-26", "2025-10-01"]))
        a, b, c, d, e, f = dict(financial.asof(events, dict.fromkeys(dates, 60))).values()
        self.assertEqual(a, (None,) * 4)
        self.assertEqual(b, (30, 6, 5, -7))
        self.assertEqual(c, b)
        self.assertEqual(d, (30, 5, 1, 0))
        self.assertEqual(e, (20, 5, 1, 0))
        self.assertEqual(f, a)

    def test_no_negative_multiples_or_missing_fill(self):
        events = [(D("2025-03-05"), D("2024-12-31"), (-3, 0, -2.2, None))]
        self.assertEqual(next(financial.asof(events, {D("2025-03-06"): 12}))[1], (None, None, -2.2, None))

    def test_day_signal_uses_current_financials_and_next_market_return(self):
        a, b = D("2025-04-30"), D("2025-05-06")
        bars = {"X": {a: HistoricalBar(10, None, 1, "1", "0"), b: HistoricalBar(11, None, 1, "1", "0")}}
        for value, inverted, expected in [(10, False, 10), (10, True, -10), (None, False, None)]:
            obs, audit = calculate_historical_observations([a, b], {a: {"X"}}, bars, "pe",
                financial_values={"X": {a: (value, 1, 5, 3)}}, invert=inverted)
            if expected is None:
                self.assertFalse(obs)
                self.assertEqual(audit["totals"]["financial_unavailable"], 1)
            else:
                self.assertEqual(obs[0].factor, expected)
                self.assertAlmostEqual(obs[0].forward_return, .1)

    def test_financial_size_fit_is_independent_of_platform_log(self):
        from app.domain.research import PriceRow, Observation
        from app.domain.neutralization import prepare_signal
        day = D("2025-01-02")
        rows = [PriceRow(day, str(i), 1., total_mv=1.23e10 + i * 1e9) for i in range(5)]
        obs = [Observation(day, str(i), float(i ** 2), .01) for i in range(5)]
        with patch("app.domain.neutralization.log", side_effect=AssertionError("platform log")):
            output, (_, info) = prepare_signal(obs, rows, {"factor_set": "roe", "neutralization": "size"}, False)
        self.assertEqual(len(output), 5)
        self.assertAlmostEqual(info["daily"][0]["log_size_correlation"], 0., places=12)

    def test_invalid_announcement_or_changed_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            csv = path.parent / financial.FILE
            csv.parent.mkdir()
            csv.write_bytes((",".join(financial.FIELDS)+"\nX,2024-12-31,202404,1,2,3,4\n").encode())
            path.write_text(json.dumps({"file_sha256": {financial.FILE: hashlib.sha256(csv.read_bytes()).hexdigest()}}))
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "公告"):
                financial.disclosures(path, checksum, {"X"})
            csv.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "校验"):
                financial.disclosures(path, checksum, {"X"})

    def test_chinese_csv_fields_and_next_day_labels(self):
        raw = ("日期,代码,收盘,市盈率,市净率,净资产收益率,归母净利润同比增长率\n"
               "20250102,600000.SH,12,8,0.7,12,-20\n20250103,600000.SH,13,9,0.8,12,-20\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            path.write_bytes(adapt_cn_stock_csv(raw.encode()).content)
            data = load_price_file(path)
            for key, expected in zip(financial.FACTORS, (8, .7, 12, -20)):
                self.assertEqual(calculate_factor(key, data)[0].factor, expected)
