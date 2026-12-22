import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.fetch_a_share_exposures import build, combine, sha
from app.services.cn_csv_adapter import adapt_cn_stock_csv
from app.services.datasets import DatasetValidationError, validate_csv
from app.services.sample_data import load_price_file

PRICE = b"trade_date,symbol,close\n2024-01-02,000001.SZ,400\n2024-01-03,000001.SZ,500\n"
SYMBOL = "000001.SZ"


def valuation(day, name, code):
    return dict(SECUCODE=SYMBOL, SECURITY_CODE="000001", BOARD_CODE=code, BOARD_NAME=name,
                TRADE_DATE=day + " 00:00:00", TOTAL_MARKET_CAP=1030, TOTAL_SHARES=100, CLOSE_PRICE=10.3)


def raw(items, pages=1):
    return json.dumps({"success": True, "result": {"data": items, "count": len(items), "pages": pages}}).encode()


class ExposureTests(unittest.TestCase):
    def setUp(self):
        self.first = valuation("2024-01-02", "银行", "010001")
        self.second = valuation("2024-01-03", "保险", "010002")
        self.response = raw([self.second, self.first])

    def test_join_is_on_exact_date_and_uses_unadjusted_market_cap(self):
        data, meta = combine(PRICE, {SYMBOL: self.response})
        info = meta["audit"]
        self.assertEqual(info["changed_symbols"], 1)
        self.assertEqual(info["matched_rows"], 2)
        self.assertEqual(info["max_cap_difference_cny"], 0)
        self.assertFalse(info["industry_point_in_time_verified"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "daily.csv"
            path.write_bytes(data)
            rows = load_price_file(path, meta["csv_sha256"])
            self.assertEqual([row.industry for row in rows], ["银行", "保险"])
            self.assertEqual([row.close for row in rows], [400, 500])
            self.assertEqual([row.total_mv for row in rows], [1030, 1030])
        with self.assertRaisesRegex(DatasetValidationError, "关闭自动适配"):
            adapt_cn_stock_csv(data)

    def test_rejects_missing_duplicate_excess_or_mismatched_records(self):
        extra = valuation("2024-01-04", "银行", "010001")
        for response in [raw([self.first]), raw([self.first, self.first]),
                         raw([self.second, self.first, extra]), raw([self.second, self.first], pages=2),
                         raw([{**self.first, "SECUCODE": "000001.SH"}, self.second]),
                         raw([{**self.first, "BOARD_NAME": None}, self.second])]:
            with self.subTest(response=response), self.assertRaises(ValueError):
                combine(PRICE, {SYMBOL: response})

    def test_rechecks_import_after_tampering(self):
        data, _ = combine(PRICE, {SYMBOL: self.response})
        for field, value in [("mv_date", "2024-01-02"), ("mv_symbol", "000002.SZ"),
                             ("industry", "未知"), ("industry_code", "010001"),
                             ("mv_shares", "10.1"), ("mv_close", "500"), ("total_mv", "NaN"),
                             ("exposure_source_sha256", "a" * 64), ("exposure_schema", "other")]:
            rows = list(csv.DictReader(io.StringIO(data.decode())))
            rows[1][field] = value
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
            with self.subTest(field=field), self.assertRaises(DatasetValidationError):
                validate_csv(buf.getvalue().encode())

    def test_download_and_replay_without_network_or_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            dest = folder / "snapshot"
            (folder / "baostock_2024h1_daily.csv").write_bytes(PRICE)
            (folder / "baostock_2024h1_manifest.json").write_text(json.dumps(
                dict(csv_sha256=sha(PRICE), row_count=2, symbol_count=1, adjustflag="1 (test)",
                     start_date="2024-01-02", end_date="2024-01-03")))
            with patch("tools.fetch_a_share_exposures.urlopen", return_value=io.BytesIO(self.response)) as get, \
                    patch("tools.fetch_a_share_exposures.time.sleep"):
                result = build(folder, dest, download=True)
                self.assertEqual(build(folder, dest, verify=True), result)
                get.assert_called_once()
            with self.assertRaises(FileExistsError):
                build(folder, dest)
            (dest / "raw" / (SYMBOL + ".json")).write_bytes(self.response + b" ")
            with self.assertRaisesRegex(ValueError, "replay differs"):
                build(folder, dest, verify=True)

    def test_fixed_cohort_gaps_are_explicit_and_verifiable(self):
        prices = ["trade_date,symbol,close"]
        raw_files = {}
        for i in range(50):
            code = f"{i+1:06d}"
            symbol = code + ".SZ"
            prices.append(f"2024-01-02,{symbol},100")
            raw_files[symbol] = raw([{**self.first, "SECUCODE": symbol, "SECURITY_CODE": code}])
        content = ("\n".join(prices) + "\n").encode()
        with self.assertRaisesRegex(ValueError, "confirmed no-data"):
            combine(content, raw_files, fixed50=True, unavailable=(SYMBOL,))
        raw_files[SYMBOL] = b'{"success":false,"code":9201,"result":null}'
        with self.assertRaisesRegex(ValueError, "incomplete"):
            combine(content, raw_files, fixed50=True)
        _, result = combine(content, raw_files, fixed50=True, unavailable=(SYMBOL,))
        self.assertEqual(result["audit"]["selected_count"], 50)
        self.assertEqual(result["audit"]["available_count"], 49)
        self.assertEqual(result["audit"]["unavailable_symbols"], [SYMBOL])
        del raw_files[SYMBOL]
        with self.assertRaisesRegex(ValueError, "missing source evidence"):
            combine(content, raw_files, fixed50=True, unavailable=(SYMBOL,))

    def test_only_listed_suspended_keys_can_be_absent_from_prices(self):
        extra = valuation("2024-01-04", "银行", "010001")
        _, result = combine(PRICE, {SYMBOL: raw([self.first, extra, self.second])},
                            excluded={(SYMBOL, "2024-01-04")})
        self.assertEqual(result["audit"]["matched_rows"], 2)
