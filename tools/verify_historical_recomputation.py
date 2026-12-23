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

from app.domain import financial
from app.domain.historical_research import (factor_windows, calculate_historical_observations, load_historical_bundle,
                                            custom_selection, describe_selection)
from app.domain.research import evaluate
from app.domain.weight_optimizer import options
from app.services.historical_exposures import load_exposures
from app.services.benchmark import load_benchmark
from app.domain.execution import simulate
from app.schemas import ExecutionConfig, ScreeningConfig
from app.domain.walk_forward import historical_scores, add_historical_controls, summarize
from app.domain.time_split import evaluate_time_split
from app.services import multiyear
from app.services.coverage import enrich_daily_coverage
from tools.verify_reproducibility_export import load_verified_export


def recompute_result(manifest_path: Path, manifest_checksum: str, groups: int,
                     validation_start_date: str | None = None, rolling_params: dict | None = None, neutralization: str = "none",
                     execution: dict | None = None, years=None, choice="price", selection=None, screening=None) -> dict:
    calendar, members, bars = load_historical_bundle(manifest_path, manifest_checksum)
    parameters = rolling_params or {"neutralization": neutralization, "factor_set": choice}
    if screening:
        parameters = dict(parameters, groups=groups, validation_start_date=validation_start_date, screening=screening)
    rows, report = [], None
    signals = [] if execution else None
    industry_names = {}
    if selection:
        windows, inverted = selection
        parameters = {**parameters, "factors": list(windows), "inverted_factors": inverted}
    else:
        windows, inverted = factor_windows(choice), ("pe", "pb") if choice == "fundamental" else ()
    uses_financials = bool(set(windows).intersection(financial.FACTORS))
    closes = {} if execution or uses_financials else None
    if parameters.get("neutralization", "none") != "none" or closes is not None:
        rows, report = load_exposures(manifest_path, manifest_checksum, members, closes=closes, industry_names=industry_names, bars=bars)
    full_members = members
    if years:
        members, bars, rows = multiyear.select_period(members, bars, rows, closes, *years)
    components = {}
    audit = {}
    values = financial.signals(manifest_path, manifest_checksum, full_members, members, closes) if uses_financials else None
    for key in windows:
        components[key], audit[key] = calculate_historical_observations(
            calendar, members, bars, key, include_unlabeled=bool(rolling_params) or bool(report) or choice == "custom",
            financial_values=values, invert=key in inverted)
    del values
    observations, controls, diagnostics, plan, base = historical_scores(
        components, calendar, members, parameters, rows, signals=signals)
    result = evaluate(observations, groups, winsorize=False,
                      standardize=False, transaction_cost_bps=10.0)
    days = sorted(members)
    if rolling_params:
        summarize(plan, base, result)
        days = [d for d in days if plan["folds"][0]["test_start"] <= str(d) <= plan["folds"][-1]["test_end"]]
    enrich_daily_coverage(result, days, {day: len(codes) for day, codes in members.items()})
    if diagnostics is not None:
        result["composite"] = diagnostics
        result["preprocessing"] = diagnostics["component_preprocessing"]
    else:
        result["preprocessing"] = dict(winsorize=True, standardize=True, method="MAD", mad_scale=3.)
    describe_selection(result, parameters)
    result["historical_audit"] = audit
    add_historical_controls(result, controls, report, groups)
    if execution:
        result["historical_exposures"] = report
        benchmark = load_benchmark(manifest_path, manifest_checksum, full_members) if execution.get("enhancement") else None
        result["execution"] = simulate(signals, days, bars, closes, execution, rows=rows, benchmark=benchmark, industry_names=industry_names)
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
    if years:
        result["sample"].update(start_date=f"{years[0]}-01-01", end_date=f"{years[1]}-12-31")
        multiyear.annual_breakdown(result)
    return result


def _same_result(left: object, right: object, field: str = "") -> bool:
    # macOS and Linux libm log() can differ by one ULP. Only near-zero
    # orthogonality diagnostics tolerate this, never IC, weights or returns.
    if (field in {"log_size_correlation", "max_abs_group_mean"}
            and type(left) is float and type(right) is float
            and abs(left) <= 1e-14 and abs(right) <= 1e-14):
        return True
    if type(left) is dict and type(right) is dict:
        return left.keys() == right.keys() and all(_same_result(left[key], right[key], key) for key in left)
    if type(left) is list and type(right) is list:
        return len(left) == len(right) and all(_same_result(a, b) for a, b in zip(left, right))
    return type(left) is type(right) and left == right


def verify_recomputation(export_path: Path, manifest_path: Path, *, require_v2: bool = False) -> dict[str, int | str]:
    export = load_verified_export(export_path, require_v2=require_v2)
    task, dataset = export["task"], export["dataset"]
    parameters = task["parameters"]
    groups = parameters["groups"]
    method = parameters.get("weighting")
    rolling = method in ("rolling_ic", "rolling_icir", "optimized", "rolling_screen")
    choice = parameters.get("factor_set", "price")
    if choice == "custom":
        windows, inverted = custom_selection(parameters.get("factors"), parameters.get("inverted_factors"))
    else:
        windows = factor_windows(choice)
    if rolling and len(windows) == 1:
        raise ValueError("single factor cannot be reweighted")
    expected_components = [
        {"key": key, "version": "1.0.0", "lookback": window, "weight": None if rolling else 1 / len(windows)}
        for key, window in windows.items()
    ]
    validation_start = parameters.get("validation_start_date")
    expected_parameters = {
        "mode": "historical_hs300_2024", "dataset_version_id": dataset["id"],
        "groups": groups, "factors": list(windows), "lookbacks": windows,
        "weighting": "equal", "price_basis": "source_close",
        "components": expected_components, "winsorize": True,
        "standardize": True, "mad_scale": 3.0, "transaction_cost_bps": 10.0,
    }
    multi = manifest_path.parent.name.startswith(multiyear.KEY + "_")
    limit = 116 if validation_start else 240
    if multi:
        start, end, limit = multiyear.period(parameters.get("start_year"), parameters.get("end_year"),
                                             validation_start, bool(parameters.get("execution")))
        expected_parameters.update(mode=multiyear.MODE, start_year=start, end_year=end)
        if choice != "price":
            expected_parameters["factor_set"] = choice
        if choice == "custom":
            expected_parameters["inverted_factors"] = inverted
    if rolling:
        window, step = parameters.get("training_window"), parameters.get("rebalance_interval")
        if (type(window) is not int or not 20 <= window <= limit
                or type(step) is not int or not 1 <= step <= 60):
            raise ValueError("unsupported historical rolling configuration")
        expected_parameters.update(weighting=method, training_window=window, rebalance_interval=step)
        if method == "optimized":
            expected_parameters.update(options(parameters, len(windows)))
    if "execution" in parameters:
        expected_parameters["execution"] = ExecutionConfig.model_validate(parameters["execution"]).model_dump(exclude_none=True)
    if parameters.get("neutralization") in ("industry", "size", "industry_size"):
        expected_parameters["neutralization"] = parameters["neutralization"]
    if validation_start is not None:
        expected_parameters["validation_start_date"] = validation_start if multi else "2024-07-01"
    if "screening" in parameters and choice == "custom" and len(windows) > 1 and validation_start:
        expected_parameters["screening"] = ScreeningConfig.model_validate(parameters["screening"]).model_dump()
    if method == "rolling_screen" and ("screening" not in expected_parameters or window < 60):
        raise ValueError("invalid rolling screening configuration")
    if (task["status"] != "success" or task["dataset_version_id"] != dataset["id"] or
            type(groups) is not int or not 2 <= groups <= 10 or
            parameters != expected_parameters):
        raise ValueError("unsupported historical task configuration")
    config = {"rolling_params": parameters} if rolling else {}
    if "screening" in parameters:
        config["screening"] = parameters["screening"]
    if "execution" in parameters:
        config["execution"] = parameters["execution"]
    if not rolling and "neutralization" in parameters:
        config["neutralization"] = parameters["neutralization"]
    if multi:
        config["years"] = (start, end)
        if choice != "price":
            config["choice"] = choice
        if choice == "custom":
            config["selection"] = (windows, inverted)
    result = recompute_result(manifest_path, dataset["checksum_sha256"], groups, validation_start, **config)
    saved = export["result"]
    if "portfolio_risk" not in saved:  # Snapshots produced before risk analysis was introduced.
        result.pop("portfolio_risk", None)
    if not _same_result(result, saved):
        changed = sorted(key for key in result.keys() | saved.keys()
                         if key not in result or key not in saved or not _same_result(result[key], saved[key]))
        raise ValueError(f"historical recomputation mismatch: {', '.join(changed)}")
    return {"bundle_id": manifest_path.parent.name, "groups": groups,
            "observations": result["coverage"], "factors": len(windows)}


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
