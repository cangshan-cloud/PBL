"""Seal a new local bundle. Optional weights.csv uses date,code,weight (fraction)."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.domain.historical_research import load_historical_bundle
from app.services.benchmark import INDEX, WEIGHTS, load_benchmark
from app.services.historical_bundle import IDENTITY_FIELDS, verify_historical_bundle

URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh000300,day,2024-01-01,2024-12-31,500,"


def build(base, source, weights=None):
    manifest = verify_historical_bundle(base / "manifest.json")["manifest"]
    hashes = manifest["file_sha256"]
    if INDEX in hashes or not any(k.startswith("exposures/") for k in hashes):
        raise ValueError("请使用原行业市值增强包")
    if source:
        raw = source.read_bytes()
    else:
        with urlopen(URL, timeout=20) as response:
            raw = response.read()
    payload = json.loads(raw)
    # Retain only the historical bars, omitting live quote metadata.
    clean = {"code": payload["code"], "data": {"sh000300": {"day": payload["data"]["sh000300"]["day"]}}}
    files = {INDEX: json.dumps(clean, separators=(",", ":")).encode()}
    if weights:
        files[WEIGHTS] = weights.read_bytes()
    hashes.update({k: hashlib.sha256(v).hexdigest() for k, v in files.items()})
    identity = {k: manifest[k] for k in IDENTITY_FIELDS}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    name = "hs300_2024_" + digest[:16]
    manifest.update(version_sha256=digest, bundle_id=name)
    target = base.parent / name
    with tempfile.TemporaryDirectory(dir=base.parent) as tmp:
        stage = Path(tmp) / name
        shutil.copytree(base, stage)
        (stage / "benchmark").mkdir()
        for key, value in files.items():
            (stage / key).write_bytes(value)
        path = stage / "manifest.json"
        path.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        _, members, _ = load_historical_bundle(path, checksum)
        _, _, info = load_benchmark(path, checksum, members)
        if target.exists():
            verify_historical_bundle(target / "manifest.json", checksum)
        else:
            stage.rename(target)
        print(name, info)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("--source", type=Path, help="offline Tencent daily JSON, otherwise download")
    parser.add_argument("--weights", type=Path)
    args = parser.parse_args()
    build(args.base, args.source, args.weights)
