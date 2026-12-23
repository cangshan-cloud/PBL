import hashlib
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.research import Observation, PriceRow
from app.domain.walk_forward import historical_scores
from app.services.historical_exposures import load_exposures


class HistoricalExposuresTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "exposures").mkdir()
        self.day = date(2024, 6, 17)
        self.members = {self.day: {"sh.600000", "sz.000001"}}
        self.quote = dict(SECUCODE="600000.SH", SECURITY_CODE="600000", TRADE_DATE="2024-06-17 00:00:00",
                          BOARD_NAME="银行", BOARD_CODE="123456", TOTAL_MARKET_CAP=100,
                          TOTAL_SHARES=10, CLOSE_PRICE=10)
        self.empty = dict(code=9201, result=None, success=False)

    def seal(self):
        files = {}
        for symbol, payload in [("600000.SH", dict(success=True, result=dict(data=[self.quote], count=1, pages=1))),
                                ("000001.SZ", self.empty)]:
            name = f"exposures/{symbol}.json"
            data = json.dumps(payload).encode()
            (self.root / name).write_bytes(data)
            files[name] = hashlib.sha256(data).hexdigest()
        path = self.root / "manifest.json"
        path.write_text(json.dumps(dict(file_sha256=files)))
        return path, hashlib.sha256(path.read_bytes()).hexdigest(), self.members

    def test_exact_join_and_no_data_audit(self):
        rows, summary = load_exposures(*self.seal())
        self.assertEqual([(r.symbol, r.industry, r.total_mv) for r in rows], [("sh.600000", "123456", 100)])
        self.assertEqual(summary["excluded_by_date"], {"2024-06-17": 1})
        self.assertEqual(summary["excluded_by_symbol"], {"sz.000001": 1})
        self.assertEqual(summary["member_rows"], 2)

    def test_missing_day_wrong_cap_and_network_errors_block(self):
        for key, value in [("TRADE_DATE", "2024-06-14 00:00:00"), ("TOTAL_MARKET_CAP", 99)]:
            original = self.quote[key]
            self.quote[key] = value
            with self.assertRaises(ValueError):
                load_exposures(*self.seal())
            self.quote[key] = original
        self.empty["code"] = 500
        with self.assertRaises(ValueError):
            load_exposures(*self.seal())

    def test_changed_raw_file_blocks(self):
        args = self.seal()
        (self.root / "exposures/600000.SH.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "摘要"):
            load_exposures(*args)

    def test_label_mask_is_after_regression(self):
        rows = [PriceRow(self.day, str(i), 10, industry=str(i % 2), total_mv=100 + i) for i in range(12)]
        for mode in ("industry", "size", "industry_size"):
            def scores(last):
                data = {k: [Observation(self.day, str(i), (i + k) ** 2, i / 100 if i < 11 else last)
                            for i in range(12)] for k in range(4)}
                return historical_scores(data, [], {}, {"neutralization": mode}, rows)
            full = scores(0.1)[0]
            masked, (raw, info), _, _, _ = scores(float("nan"))
            self.assertEqual(masked, [x for x in full if x.symbol != "11"])
            self.assertEqual(len(raw), 11)
            self.assertEqual(info["daily"][0]["observations"], 12)
            self.assertLess(info["daily"][0]["max_abs_group_mean"], 1e-12)
            self.assertLess(abs(info["daily"][0]["log_size_correlation"] or 0), 1e-12)

    def test_replay_tolerance_is_only_for_numerical_zero_in_ols_checks(self):
        from tools.verify_historical_recomputation import _same_result
        for field in ("max_abs_group_mean", "log_size_correlation"):
            self.assertTrue(_same_result({field: 1e-16}, {field: -2e-16}))
            self.assertFalse(_same_result({field: 1e-16}, {field: 1e-12}))
            self.assertFalse(_same_result({field: 1e-16}, {field: 0}))
        self.assertFalse(_same_result({"ic_mean": 1e-16}, {"ic_mean": 2e-16}))
