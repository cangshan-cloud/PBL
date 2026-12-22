"""Read-only audit of Run records and their archived files. Supports Docker stdin."""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

if __file__ != "<stdin>":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.models import Artifact, Run, RunStatus  # noqa: E402

FILES = {"report_html": "factor_report.html", "observations": "observations.jsonl.gz"}


def file_problem(root: Path, run_id: str, kind: str, uri: str | None, digest: str | None) -> str | None:
    if not uri or not run_id or Path(run_id).name != run_id or run_id in {".", ".."}:
        return "invalid_path"
    target = root / run_id / FILES[kind]
    try:
        if Path(uri).resolve() != target or target.resolve() != target:
            return "invalid_path"
        if not target.is_file():
            return "missing_file"
        with target.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        return None if actual == digest else "checksum_mismatch"
    except (OSError, RuntimeError, ValueError):
        return "unreadable"


def audit_run_artifacts(session: Session, data_root: Path) -> dict:
    # One query keeps status and artifact metadata consistent during concurrent publication.
    rows = session.execute(
        select(Run.id, Run.status, Artifact.artifact_type, Artifact.storage_uri, Artifact.checksum)
        .outerjoin(Artifact, Run.id == Artifact.run_id).order_by(Run.id, Artifact.artifact_type)
    )
    root = data_root.resolve() / "artifacts"
    counts: dict[str, Counter] = {}
    successful: set[str] = set()
    verified = Counter()
    issues = []
    for run_id, status, kind, uri, checksum in rows:
        record = counts.setdefault(run_id, Counter())
        if status == RunStatus.SUCCESS:
            successful.add(run_id)
        if kind is None:
            continue
        record[kind] += 1
        if status != RunStatus.SUCCESS:
            issues.append({"run": run_id, "artifact": kind, "problem": "unexpected_artifact"})
        if kind in FILES:
            problem = file_problem(root, run_id, kind, uri, checksum)
            if problem:
                issues.append({"run": run_id, "artifact": kind, "problem": problem})
            else:
                verified[kind] += 1
    for run_id in sorted(successful):
        for kind in ("metrics", "report_html", "observations"):
            count = counts[run_id][kind]
            # Early releases stored only a report and metrics.
            if count > 1 or (not count and kind != "observations"):
                issues.append({"run": run_id, "artifact": kind, "problem": "duplicate" if count else "missing_record"})
    return {
        "runs": len(counts), "successful": len(successful),
        "verified_files": dict(verified),
        "without_observation_record": sum(not counts[key]["observations"] for key in successful),
        "issue_count": len(issues), "issues": issues,
    }


def main() -> int:
    from app.config import get_settings
    from app.db import engine

    if engine.url.get_backend_name() == "sqlite" and engine.url.database not in (None, ":memory:"):
        if not Path(engine.url.database).is_file():
            print("database file not found", file=sys.stderr)
            return 2
    with Session(engine, autoflush=False) as session:
        result = audit_run_artifacts(session, get_settings().data_root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result["issue_count"]))


if __name__ == "__main__":
    raise SystemExit(main())
