"""Attach the pinned Qlib PIT archive to a new immutable multiyear bundle."""
import argparse
import json
import hashlib
import math
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.build_hs300_multiyear import QLIB, digest, write
from app.domain.financial import FILE, FIELDS, disclosures
from app.services.historical_bundle import IDENTITY_FIELDS, verify_historical_bundle


def records(archive, symbols):
    schema = json.loads(archive.read("cn_data/financial/fields.json"))
    if schema["format_version"] != 2 or schema["byte_order"] != "little":
        raise ValueError("unsupported PIT format")
    ids = {int(i): f["name"] for i, f in schema["fields"].items()
           if f["name"] in FIELDS[3:] and f["source"] == "fina_indicator_vip"}
    if set(ids.values()) != set(FIELDS[3:]):
        raise ValueError("incomplete financial schema")
    for code in sorted(symbols):
        ticker = code[3:] + "." + code[:2].upper()
        raw = archive.read("cn_data/financial/" + ticker + "/pit.data")
        if (struct.unpack_from("<8sII", raw) != (b"QLPITD2\0", 2, 28)
                or len(raw) != 72 + struct.unpack_from("<Q", raw, 32)[0] * 28):
            raise ValueError("bad financial header")
        events = {}
        for key, stamp, period, value, _ in struct.iter_unpack("<IIIdq", raw[72:]):
            if key not in ids or period < 201804 or stamp > 20251231:
                continue
            event = events.setdefault((stamp, period), {})
            if ids[key] in event or math.isinf(value):
                raise ValueError("ambiguous financial record")
            event[ids[key]] = "" if math.isnan(value) else value
        for (stamp, period), fields in sorted(events.items()):
            date = f"{stamp//10000:04}-{stamp//100%100:02}-{stamp%100:02}"
            yield code, date, period, *(fields.get(k, "") for k in FIELDS[3:])


def build(base, source):
    manifest = verify_historical_bundle(base / "manifest.json")["manifest"]
    if manifest["schema_version"] != 2 or FILE in manifest["file_sha256"] or digest(source) != QLIB:
        raise ValueError("expected a plain multiyear bundle and pinned cn_data.zip")
    symbols = {p.stem for p in (base / "fundamentals").glob("*.csv")}
    with tempfile.TemporaryDirectory(dir=base.parent) as temp:
        stage = Path(temp) / "stage"
        shutil.copytree(base, stage)
        with zipfile.ZipFile(source) as archive:
            write(stage / FILE, FIELDS, records(archive, symbols))
        manifest["file_sha256"][FILE] = digest(stage / FILE)
        identity = {k: manifest[k] for k in IDENTITY_FIELDS}
        version = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        name = "hs300_2020_2025_" + version[:16]
        manifest.update(version_sha256=version, bundle_id=name)
        (stage / "manifest.json").write_bytes(json.dumps(manifest, sort_keys=True, indent=2).encode())
        sealed = stage.rename(Path(temp) / name)
        checksum = verify_historical_bundle(sealed / "manifest.json")["checksum"]
        events = disclosures(sealed / "manifest.json", checksum, symbols)
        if (base.parent / name).exists():
            verify_historical_bundle(base.parent / name / "manifest.json", checksum)
        else:
            sealed.rename(base.parent / name)
        print(name, len(events), sum(map(len, events.values())), checksum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    build(args.base, args.source)
