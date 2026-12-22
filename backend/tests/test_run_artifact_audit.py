import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.audit_run_artifacts import FILES, audit_run_artifacts
from app.db import Base
from app.models import Artifact, Run, RunStatus


class RunArtifactAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        engine = create_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.db = Session(engine)
        self.addCleanup(self.db.close)
        self.db.add(Run(id="abc", experiment_id="test", status=RunStatus.SUCCESS))
        self.db.add(Artifact(run_id="abc", artifact_type="metrics", name="result"))
        self.folder = self.root / "artifacts" / "abc"
        self.folder.mkdir(parents=True)
        self.report = self.add_file("report_html")
        self.db.commit()

    def add_file(self, kind):
        path = self.folder / FILES[kind]
        path.write_bytes(b"original")
        self.db.add(Artifact(run_id="abc", artifact_type=kind, name=path.name, storage_uri=str(path),
                             checksum=hashlib.sha256(b"original").hexdigest()))
        return path

    def test_older_report_and_current_observations(self):
        result = audit_run_artifacts(self.db, self.root)
        self.assertEqual(result["without_observation_record"], 1)
        self.assertEqual(result["issues"], [])
        self.add_file("observations")
        self.db.commit()
        result = audit_run_artifacts(self.db, self.root)
        self.assertEqual(result["verified_files"], {"report_html": 1, "observations": 1})
        self.assertEqual(result["without_observation_record"], 0)

    def test_missing_and_modified_files_are_not_repaired(self):
        path = self.add_file("observations")
        self.db.commit()
        path.unlink()
        self.report.write_bytes(b"modified")
        result = audit_run_artifacts(self.db, self.root)
        self.assertEqual({i["problem"] for i in result["issues"]}, {"missing_file", "checksum_mismatch"})
        self.assertEqual(self.report.read_bytes(), b"modified")
        self.assertFalse(path.exists())

    def test_wrong_location_duplicate_and_unexpected_records(self):
        self.db.add(Artifact(run_id="abc", artifact_type="report_html", name="other", storage_uri=str(self.root / "x")))
        self.db.add(Run(id="def", experiment_id="test", status=RunStatus.SUCCESS))
        self.db.add(Run(id="ghi", experiment_id="test", status=RunStatus.CANCELLED))
        self.db.add(Artifact(run_id="ghi", artifact_type="metrics", name="result"))
        self.db.commit()
        result = audit_run_artifacts(self.db, self.root)
        self.assertEqual({i["problem"] for i in result["issues"]},
                         {"invalid_path", "duplicate", "missing_record", "unexpected_artifact"})
        self.assertEqual(result["issue_count"], 5)
