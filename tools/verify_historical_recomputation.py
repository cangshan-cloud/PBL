"""Read-only replay of a historical export against the local sealed CSI 300 bundle.

This uses the current research engine, so it verifies reproducibility against
current code and source bytes, not independent factor-formula correctness.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from app.domain.composite import combine_factor_observations
from app.domain.historical_research import FACTOR_WINDOWS, calculate_historical_observations, load_historical_bundle
from app.domain.research import evaluate
from app.domain.weight_optimizer import options
from app.domain.walk_forward import historical_walk_forward, summarize
from app.domain.time_split import evaluate_time_split
from app.services.coverage import enrich_daily_coverage
from tools.verify_reproducibility_export import load_verified_export


def recompute_result(manifest_path: Path, manifest_checksum: str, groups: int,
                     validation_start_date: str | None = None, rolling_params: dict | None = None) -> dict:
    calendar, members, bars = load_historical_bundle(manifest_path, manifest_checksum)
    components = {}
    audit = {}
    for key in FACTOR_WINDOWS:
        components[key], audit[key] = calculate_historical_observations(
            calendar, members, bars, key, include_unlabeled=bool(rolling_params))
    if rolling_params:
        observations, diagnostics, plan, base = historical_walk_forward(components, calendar, members, rolling_params)
    else:
        observations, diagnostics = combine_factor_observations(
            components, {key: 0.25 for key in FACTOR_WINDOWS},
        )
    result = evaluate(observations, groups, winsorize=False,
                      standardize=False, transaction_cost_bps=10.0)
    days = sorted(members)
    if rolling_params:
        summarize(plan, base, result)
        days = [d for d in days if plan["folds"][0]["test_start"] <= str(d) <= plan["folds"][-1]["test_end"]]
    enrich_daily_coverage(result, days, {day: len(codes) for day, codes in members.items()})
    result["composite"] = diagnostics
    result["preprocessing"] = diagnostics["component_preprocessing"]
    result["historical_audit"] = audit
    if validation_start_date and not rolling_params:
        result["time_split"] = evaluate_time_split(
            observations, validation_start_date, groups=groups,
            winsorize=False, standardize=False, mad_scale=3.0,
        )
    result["sample"] = {
        "price_basis": "source_close", "start_date": "2024-01-01",
        "end_date": "2024-12-31", "resolved_symbol_count": len(bars),
        "historical_bundle_id": manifest_path.parent.name,
        "interpretation": "conditional_research_not_executable_trading",
    }
    return result


def _same_result(left: object, right: object) -> bool:
    if type(left) is dict and type(right) is dict:
        return left.keys() == right.keys() and all(_same_result(left[key], right[key]) for key in left)
    if type(left) is list and type(right) is list:
        return len(left) == len(right) and all(_same_result(a, b) for a, b in zip(left, right))
    return type(left) is type(right) and left == right


def verify_recomputation(export_path: Path, manifest_path: Path, *, require_v2: bool = False) -> dict[str, int | str]:
    export = load_verified_export(export_path, require_v2=require_v2)
    task, dataset = export["task"], export["dataset"]
    parameters = task["parameters"]
    groups = parameters["groups"]
    method = parameters.get("weighting")
    rolling = method in ("rolling_ic", "rolling_icir", "optimized")
    expected_components = [
        {"key": key, "version": "1.0.0", "lookback": window, "weight": None if rolling else 0.25}
        for key, window in FACTOR_WINDOWS.items()
    ]
    validation_start = parameters.get("validation_start_date")
    expected_parameters = {
        "mode": "historical_hs300_2024", "dataset_version_id": dataset["id"],
        "groups": groups, "factors": list(FACTOR_WINDOWS), "lookbacks": FACTOR_WINDOWS,
        "weighting": "equal", "price_basis": "source_close",
        "components": expected_components, "winsorize": True,
        "standardize": True, "mad_scale": 3.0, "transaction_cost_bps": 10.0,
    }
    if rolling:
        window, step = parameters.get("training_window"), parameters.get("rebalance_interval")
        if (type(window) is not int or not 20 <= window <= (116 if validation_start else 240)
                or type(step) is not int or not 1 <= step <= 60):
            raise ValueError("unsupported historical rolling configuration")
        expected_parameters.update(weighting=method, training_window=window, rebalance_interval=step)
        if method == "optimized":
            expected_parameters.update(options(parameters, len(FACTOR_WINDOWS)))
    if validation_start is not None:
        expected_parameters["validation_start_date"] = "2024-07-01"
    if (task["status"] != "success" or task["dataset_version_id"] != dataset["id"] or
            type(groups) is not int or not 2 <= groups <= 10 or
            parameters != expected_parameters):
        raise ValueError("unsupported historical task configuration")
    result = recompute_result(manifest_path, dataset["checksum_sha256"], groups, validation_start,
                              **({"rolling_params": parameters} if rolling else {}))
    saved = export["result"]
    if "portfolio_risk" not in saved:  # Snapshots produced before risk analysis was introduced.
        result.pop("portfolio_risk", None)
    if not _same_result(result, saved):
        changed = sorted(key for key in result.keys() | saved.keys()
                         if key not in result or key not in saved or not _same_result(result[key], saved[key]))
        raise ValueError(f"historical recomputation mismatch: {', '.join(changed)}")
    return {"bundle_id": manifest_path.parent.name, "groups": groups,
            "observations": result["coverage"], "factors": len(FACTOR_WINDOWS)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reproducibility_json", type=Path)
    parser.add_argument("manifest_json", type=Path)
    parser.add_argument("--require-v2", action="store_true", help="Reject legacy V1 bundles")
    args = parser.parse_args()
    try:
        summary = verify_recomputation(args.reproducibility_json, args.manifest_json, require_v2=args.require_v2)
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        parser.exit(1, f"历史研究复算失败：{exc}\n")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
