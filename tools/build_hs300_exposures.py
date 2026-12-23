"""Build a new immutable CSI 300 snapshot from independently cached valuations."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import tempfile
import time
from urllib.request import urlopen

if __package__:
    from .fetch_a_share_exposures import request_url, parse_valuations, sha
else:
    from fetch_a_share_exposures import request_url, parse_valuations, sha
from app.services.historical_bundle import verify_historical_bundle, IDENTITY_FIELDS
from app.domain.historical_research import load_historical_bundle
from app.services.historical_exposures import load_exposures


def download(base, cache):
    cache.mkdir(parents=True, exist_ok=True)

    def fetch(path):
        exchange, code = path.stem.split("_")
        symbol = f"{code}.{exchange.upper()}"
        dest = cache / f"{symbol}.json"
        if dest.exists():
            return
        for attempt in range(3):
            try:
                time.sleep(0.5 + attempt * 2)
                with urlopen(request_url(symbol, "2024-01-01", "2024-12-31"), timeout=20) as response:
                    raw = response.read()
                payload = json.loads(raw)
                if not (payload.get("code") == 9201 and payload.get("success") is False
                        and payload.get("result") is None):
                    parse_valuations(raw, symbol)
                with tempfile.NamedTemporaryFile(dir=cache, delete=False) as handle:
                    handle.write(raw)
                Path(handle.name).replace(dest)
                return
            except Exception as exc:
                if attempt == 2:
                    raise RuntimeError(f"failed to obtain {symbol}") from exc

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, sorted((base / "prices_source/symbols").glob("*.csv"))))


def build(base, cache):
    manifest = verify_historical_bundle(base / "manifest.json")["manifest"]
    hashes = manifest["file_sha256"]
    if any(k.startswith("exposures/") for k in hashes):
        raise ValueError("expected the original historical bundle")
    for source in sorted(cache.glob("*.json")):
        hashes["exposures/" + source.name] = sha(source.read_bytes())
    if not any(k.startswith("exposures/") for k in hashes):
        raise ValueError("empty valuation cache")
    identity = {k: manifest[k] for k in IDENTITY_FIELDS}
    digest = sha(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode())
    name = "hs300_2024_" + digest[:16]
    manifest.update(version_sha256=digest, bundle_id=name)
    target = base.parent / name
    with tempfile.TemporaryDirectory(dir=base.parent) as temp:
        stage = Path(temp) / name
        shutil.copytree(base, stage)
        (stage / "exposures").mkdir()
        for source in cache.glob("*.json"):
            shutil.copyfile(source, stage / "exposures" / source.name)
        path = stage / "manifest.json"
        path.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
        checksum = sha(path.read_bytes())
        _, members, _ = load_historical_bundle(path, checksum)
        _, report = load_exposures(path, checksum, members)
        if target.exists():
            verify_historical_bundle(target / "manifest.json", checksum)
        else:
            stage.rename(target)
        print(name, {k: v for k, v in report.items() if k != "excluded_by_date"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.download:
        download(args.base, args.cache)
    build(args.base, args.cache)
