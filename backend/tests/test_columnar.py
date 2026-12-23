"""Parity of file versions, direct queries and persisted matrices through the HTTP API."""
import hashlib
import sys
import unittest
from pathlib import Path

import duckdb
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_api_journey as journey
from app.models import DatasetVersion
from app.services.columnar import research_rows, snapshot_path
from app.services.market_calendar_audit import audit_existing_dataset_calendars
from app.services.sample_data import load_price_file


class ColumnarTests(unittest.TestCase):
    def setUp(self):
        self.app = journey.ApiJourneyTests()
        self.app.setUp()
        self.addCleanup(self.app.tearDown)
        self.client = self.app.client
        self.admin = self.app.auth("admin", "admin12345")
        self.user = self.app.auth("researcher", "research12345")
        self.viewer = self.app.auth("viewer", "viewer12345")
        self.tmp = Path(self.app.temp_dir.name)

    def upload(self, content, suffix="parquet", adapt=False):
        return self.client.post("/api/v1/datasets/import", headers=self.admin,
            data={"dataset_key":"col_demo", "name":"行情样本", "normalize_cn_csv":str(adapt).lower()},
            files={"file":("daily."+suffix,content,"application/octet-stream")})

    def make(self, sql):
        path = self.tmp / "input.parquet"
        with duckdb.connect() as db:
            db.execute("COPY ("+sql+") TO ? (FORMAT PARQUET)", [str(path)])
        return path.read_bytes()

    def publish(self, data, suffix):
        res = self.upload(data, suffix)
        self.assertEqual(res.status_code,201,res.text[:400])
        url = "/api/v1/datasets/"+res.json()["id"]
        self.assertEqual(self.client.get(url+"/prices",headers=self.user).status_code,403)
        return self.client.post(url+"/publish",headers=self.admin).raise_for_status().json()

    def test_snapshot_parity_and_download(self):
        results = []
        for suffix in ("csv","parquet"):
            source = journey.SAMPLE_CSV.with_suffix("."+suffix).read_bytes()
            item = self.publish(source,suffix)
            self.assertEqual(item["checksum"],hashlib.sha256(source).hexdigest())
            self.assertEqual(item["quality_report"]["columnar"]["source_format"],suffix)
            with Session(self.app.engine) as session:
                ds = session.get(DatasetVersion,item["id"])
                rows,calendar = research_rows(snapshot_path(ds),None)
                self.assertEqual(rows,load_price_file(journey.SAMPLE_CSV))
                self.assertEqual((len(rows),len(calendar)),(2400,120))
            response = self.client.post("/api/v1/research/composite-tasks",headers=self.user,
                json={"dataset_version_id":item["id"],"factors":["momentum_20d","reversal_5d"],
                      "symbols":["DEMO%02d"%i for i in range(1,11)],"weighting":"rolling_ic",
                      "training_window":30,"rebalance_interval":10}).raise_for_status().json()
            self.assertEqual(response["status"],"success",response["error_summary"])
            results.append(response["result"])
            task = "/api/v1/research/tasks/"+response["id"]
            download = task+"/observations.parquet"
            self.assertEqual(self.client.get(download,headers=self.viewer).status_code,403)
            binary = self.client.get(download,headers=self.user).raise_for_status().content
            self.assertEqual(hashlib.sha256(binary).hexdigest(),response["observation_parquet"]["sha256"])
            out = self.tmp/"download.parquet"
            out.write_bytes(binary)
            with duckdb.connect() as db:
                counts = db.execute("SELECT count(*),count(raw_momentum_20d),count(raw_reversal_5d),"
                                    "count(DISTINCT symbol) FROM read_parquet(?)",[str(out)]).fetchone()
            self.assertEqual(counts,(results[-1]["coverage"],)*3+(10,))
            report = self.client.get("/api/v1/reports/"+response["id"]+"/delivery",headers=self.user)
            self.assertIn(("CSV" if suffix=="csv" else "Parquet")+" 导入数据",report.text)
            (self.tmp/"artifacts"/response["id"]/"observations.parquet").write_bytes(b"changed")
            self.assertEqual(self.client.get(download,headers=self.user).status_code,409)
        self.assertEqual(results[0],results[1])
        with Session(self.app.engine) as session:
            self.assertEqual(audit_existing_dataset_calendars(session)["error_count"],0)

    def test_query_dates_nulls_full_calendar_and_corruption(self):
        payload = self.make("""SELECT * FROM (VALUES
          (DATE '2025-01-02','000001',1,NULL), (DATE '2025-01-03','000002',2,0),
          (DATE '2025-01-06','000001',3,5)) AS t(trade_date,symbol,close,pe)""")
        ds = self.publish(payload,"parquet")
        url = "/api/v1/datasets/"+ds["id"]
        preview = self.client.get(url+"/preview",headers=self.user).raise_for_status().json()
        self.assertEqual(preview["rows"][0]["pe"],"")
        self.assertEqual(preview["rows"][0]["symbol"],"000001")
        def query(**kwargs):
            return self.client.get(url+"/prices",params=kwargs,headers=self.user)
        self.assertEqual(query(symbol="000001",limit=1).json()["total_rows"],2)
        self.assertEqual(query(symbol="000001",start="2025-01-06",end="2025-01-06").json()["total_rows"],1)
        self.assertEqual(query(start="2025-01-06",end="2025-01-01").status_code,422)
        self.assertEqual(query(symbol="未收录").json()["total_rows"],0)
        with Session(self.app.engine) as session:
            path = snapshot_path(session.get(DatasetVersion,ds["id"]))
            rows, dates = research_rows(path, ["000001"])
            self.assertEqual(len(rows),2)
            self.assertEqual(dates[rows[-1].trade_date],2)
            path.write_bytes(b"broken")
        self.assertEqual(query().status_code,409)
        self.assertEqual(self.client.get(url+"/preview",headers=self.user).status_code,409)
        self.assertEqual(self.client.post(url+"/publish",headers=self.admin).status_code,409)

    def test_rejects_invalid_parquet_before_publication(self):
        for content in (b"bad",self.make("SELECT 1 AS symbol,1 AS close,current_date AS trade_date"),
                        self.make("SELECT 'x' AS symbol,0 AS close,current_date AS trade_date"),
                        self.make("SELECT 'x' AS symbol,1 AS close,current_date AS trade_date FROM range(2)"),
                        self.make("SELECT 'x' AS symbol,[1,2] AS close,current_date AS trade_date")):
            self.assertEqual(self.upload(content).status_code,422)
        self.assertEqual(self.upload(b"bad",adapt=True).status_code,422)
        self.assertEqual(list((self.tmp/"col_demo").glob("*")),[])

    def test_legacy_csv_and_columnar_results_are_equal(self):
        # Legacy demo_daily has no columnar metadata or snapshot.
        ds = self.publish(journey.SAMPLE_CSV.with_suffix(".parquet").read_bytes(),"parquet")
        results = []
        for dataset_id in [None,ds["id"]]:
            task = self.client.post("/api/v1/research/tasks",headers=self.user,json={
                "factor":"momentum_20d", "dataset_version_id":dataset_id, "lookback":20,
                "price_basis":"factor_adjusted", "start_date":"2025-03-03",
                "end_date":"2025-05-07"}).raise_for_status().json()
            self.assertEqual(task["status"],"success",task["error_summary"])
            results.append(task["result"])
        self.assertEqual(results[0],results[1])

    def test_source_damage_cannot_be_hidden_by_valid_snapshot(self):
        ds = self.publish(journey.SAMPLE_CSV.with_suffix(".parquet").read_bytes(),"parquet")
        with Session(self.app.engine) as session:
            Path(session.get(DatasetVersion,ds["id"]).storage_uri).write_bytes(b"broken")
        self.assertEqual(self.client.get("/api/v1/datasets/"+ds["id"]+"/prices",headers=self.user).status_code,409)
        task = self.client.post("/api/v1/research/tasks",headers=self.user,
            json={"dataset_version_id":ds["id"]}).raise_for_status().json()
        self.assertEqual(task["status"],"failed")
        self.assertIsNone(task["observation_parquet"])
