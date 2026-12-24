from __future__ import annotations

from datetime import date, datetime, timezone
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.domain.factors import calculate_factor, get_factor
from app.domain.neutralization import LABELS, check_exposures, paired_summary, prepare_signal
from app.domain.prices import apply_price_basis
from app.domain.composite import combine_factor_observations
from app.domain import financial
from app.domain.historical_research import (factor_windows, FACTOR_WINDOWS, CUSTOM_NAMES, custom_selection,
                                            describe_selection, calculate_historical_observations, load_historical_bundle)
from app.domain.research import calendar_positions, evaluate
from app.domain.research import Observation, PriceRow
from app.domain.weight_optimizer import DEFAULTS, METHODS, options
from app.services.historical_exposures import load_exposures
from app.services.benchmark import load_benchmark
from app.services import multiyear
from app.domain.execution import simulate
from app.schemas import ExecutionConfig, ScreeningConfig
from app.domain.walk_forward import historical_scores, add_historical_controls, walk_forward, summarize
from app.domain.time_split import evaluate_time_split
from app.models import Artifact, DatasetVersion, Experiment, FactorVersion, Run, RunLog, RunStatus
from app.services.catalog import ensure_composite_factor, ensure_demo_catalog, ensure_factor_catalog
from app.services.sample_data import load_price_file
from app.services import columnar
from app.services.datasets import verify_dataset_file
from app.services.observation_artifact import create_observation_artifact
from app.services.coverage import enrich_daily_coverage
from app.config import get_settings
from app.versioning import source_fingerprint


TERMINAL_STATUSES = {RunStatus.SUCCESS, RunStatus.FAILED, RunStatus.CANCELLED}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def add_run_log(session: Session, run: Run, event: str, message: str, level: str = "info") -> None:
    progress = {"dataset_loaded": 25, "factor_calculated": 60, "metrics_calculated": 85}
    if event in progress:
        run.progress = progress[event]
    run.logs.append(RunLog(level=level, event=event, message=message))
    session.commit()


def _normalize_sample_parameters(parameters: dict) -> dict:
    output = dict(parameters)
    basis = output.setdefault("price_basis", "source_close")
    if basis not in {"source_close", "factor_adjusted"}:
        raise ValueError("unsupported price_basis")
    start_date = output.get("start_date")
    end_date = output.get("end_date")
    if isinstance(start_date, date):
        start_date = start_date.isoformat()
    if isinstance(end_date, date):
        end_date = end_date.isoformat()
    if start_date and end_date and date.fromisoformat(start_date) > date.fromisoformat(end_date):
        raise ValueError("start_date must not be later than end_date")
    validation_start = output.get("validation_start_date")
    if isinstance(validation_start, date):
        validation_start = validation_start.isoformat()
    if validation_start:
        validation_start = date.fromisoformat(validation_start).isoformat()
    if validation_start and ((start_date and validation_start <= start_date) or
                             (end_date and validation_start > end_date)):
        raise ValueError("validation_start_date must be after start_date and no later than end_date")
    symbols = output.get("symbols")
    if symbols is not None:
        cleaned = list(dict.fromkeys(str(symbol).strip() for symbol in symbols if str(symbol).strip()))
        if not cleaned:
            raise ValueError("symbols must contain at least one non-empty symbol")
        output["symbols"] = cleaned
    output["start_date"] = start_date
    output["end_date"] = end_date
    output["validation_start_date"] = validation_start
    return output


def _validate_dataset_price_basis(dataset: DatasetVersion, basis: str, symbols: list[str] | None = None) -> None:
    """Reject unavailable or unsafe adjustment before a run is queued."""
    if basis != "factor_adjusted":
        return
    adapter = (dataset.quality_report or {}).get("adapter_report")
    if isinstance(adapter, dict):
        flags = adapter.get("source_adjustment_flags", [])
        if flags and flags != ["3"]:
            raise ValueError("source prices are already adjusted or adjustment status is ambiguous; refusing double adjustment")
    if "adj_factor" not in (dataset.quality_report or {}).get("columns", []):
        raise ValueError("dataset is missing adj_factor required by factor_adjusted price basis")
    missing = (dataset.quality_report or {}).get("missing_counts", {}).get("adj_factor")
    if not symbols and isinstance(missing, int) and missing > 0:
        raise ValueError("dataset has missing adj_factor values; select symbols with complete factors or use source_close")
    by_symbol = (dataset.quality_report or {}).get("missing_adj_factor_by_symbol")
    if symbols and isinstance(by_symbol, dict) and any(
        isinstance(by_symbol.get(symbol), int) and by_symbol[symbol] > 0 for symbol in symbols
    ):
        raise ValueError("selected symbols have missing adj_factor values; use complete symbols or source_close")


def _filter_rows(rows: list[PriceRow], symbols: list[str] | None) -> list[PriceRow]:
    if not symbols:
        return rows
    selected = set(symbols)
    filtered = [row for row in rows if row.symbol in selected]
    if not filtered:
        raise ValueError("selected symbols do not exist in the dataset")
    return filtered


def _filter_observations(observations: list[Observation], start_date: str | None, end_date: str | None) -> list[Observation]:
    start = date.fromisoformat(start_date) if start_date else None
    end = date.fromisoformat(end_date) if end_date else None
    filtered = [
        item for item in observations
        if (start is None or item.trade_date >= start) and (end is None or item.trade_date <= end)
    ]
    if not filtered:
        raise ValueError("no factor observations remain in the selected date range")
    return filtered


def _research_name(title: str, parameters: dict) -> str:
    control = LABELS[parameters.get("neutralization", "none")]
    return f"{title} · {control}" if control else title


def create_research_run(session: Session, parameters: dict, created_by_id: str | None = None) -> Run:
    parameters = _normalize_sample_parameters(parameters)
    transaction_cost_bps = float(parameters.get("transaction_cost_bps", 10))
    if not 0 <= transaction_cost_bps <= 100:
        raise ValueError("transaction_cost_bps must be between 0 and 100")
    parameters["transaction_cost_bps"] = transaction_cost_bps
    demo_dataset, _ = ensure_demo_catalog(session)
    definition = get_factor(parameters.get("factor", "momentum_20d"))
    ensure_factor_catalog(session)
    factor = session.scalar(
        select(FactorVersion).where(
            FactorVersion.factor_key == definition.key,
            FactorVersion.version == definition.version,
        )
    )
    if factor is None:
        raise LookupError("factor version not found")
    dataset_id = parameters.get("dataset_version_id")
    dataset = session.get(DatasetVersion, dataset_id) if dataset_id else demo_dataset
    if dataset is None:
        raise LookupError("dataset version not found")
    if dataset.status != "published":
        raise ValueError("dataset version must be published before research")
    if (dataset.quality_report or {}).get("dataset_kind") == "hs300_bundle_v1":
        raise ValueError("historical bundle requires a dedicated research mode")
    _validate_dataset_price_basis(dataset, parameters["price_basis"], parameters.get("symbols"))
    available_columns = set(dataset.quality_report.get("columns", ("trade_date", "symbol", "close")))
    check_exposures(parameters.get("neutralization", "none"), available_columns)
    missing_columns = sorted(set(definition.required_columns) - available_columns)
    if missing_columns:
        raise ValueError(f"dataset is missing factor columns: {', '.join(missing_columns)}")
    parameters = {**parameters, "factor": definition.key, "dataset_version_id": dataset.id}
    if definition.default_lookback is None:
        parameters.pop("lookback", None)
    elif parameters.get("lookback") is None:
        parameters["lookback"] = definition.default_lookback
    experiment = Experiment(
        name=_research_name(f"{factor.name}因子研究", parameters),
        dataset_version_id=dataset.id,
        factor_version_id=factor.id,
        parameters=parameters,
        created_by_id=created_by_id,
        code_version=source_fingerprint(),
    )
    run = Run(experiment=experiment)
    session.add(run)
    session.commit()
    add_run_log(session, run, "queued", "研究任务已创建并进入等待队列")
    return get_run(session, run.id)


def _weighting(parameters: dict, max_window: int = 252) -> tuple[str, bool]:
    weighting = parameters.get("weighting", "equal")
    if weighting not in METHODS:
        raise ValueError("不支持的组合权重")
    rolling = weighting != "equal"
    supplied = {k: parameters.pop(k, None) for k in DEFAULTS}
    custom = {k: v for k, v in supplied.items() if v is not None}
    if weighting == "optimized":
        parameters.update(options(custom, len(parameters.get("factors", FACTOR_WINDOWS))))
    elif custom:
        raise ValueError("权重上限与惩罚参数仅适用于 ICIR 约束优化")
    if rolling and not parameters.get("standardize", True):
        raise ValueError("滚动 IC 加权需要开启标准化")
    for field, default, low, high in (("training_window", 60, 20, max_window), ("rebalance_interval", 20, 1, 60)):
        value = parameters.pop(field, default)
        if rolling:
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{field} must be between {low} and {high}")
            parameters[field] = value
    return weighting, rolling


def create_composite_run(session: Session, parameters: dict, created_by_id: str | None = None) -> Run:
    parameters = _normalize_sample_parameters(parameters)
    transaction_cost_bps = float(parameters.get("transaction_cost_bps", 10))
    if not 0 <= transaction_cost_bps <= 100:
        raise ValueError("transaction_cost_bps must be between 0 and 100")
    parameters["transaction_cost_bps"] = transaction_cost_bps
    demo_dataset, _ = ensure_demo_catalog(session)
    factor_keys = parameters.get("factors", [])
    if len(factor_keys) < 2 or len(factor_keys) > 8 or len(set(factor_keys)) != len(factor_keys):
        raise ValueError("select between two and eight distinct factors")
    definitions = [get_factor(key) for key in factor_keys]
    factor_versions = {item.factor_key: item for item in ensure_factor_catalog(session)}
    if parameters.get("weighting") == "rolling_screen":
        raise ValueError("滚动筛选仅适用于历史自选组合")
    weighting, rolling = _weighting(parameters)
    composite_factor = ensure_composite_factor(session, weighting)
    dataset_id = parameters.get("dataset_version_id")
    dataset = session.get(DatasetVersion, dataset_id) if dataset_id else demo_dataset
    if dataset is None:
        raise LookupError("dataset version not found")
    if dataset.status != "published":
        raise ValueError("dataset version must be published before research")
    if (dataset.quality_report or {}).get("dataset_kind") == "hs300_bundle_v1":
        raise ValueError("historical bundle requires a dedicated research mode")
    _validate_dataset_price_basis(dataset, parameters["price_basis"], parameters.get("symbols"))
    available_columns = set(dataset.quality_report.get("columns", ("trade_date", "symbol", "close")))
    check_exposures(parameters.get("neutralization", "none"), available_columns)
    missing_columns = sorted(set().union(*(set(item.required_columns) for item in definitions)) - available_columns)
    if missing_columns:
        raise ValueError(f"dataset is missing factor columns: {', '.join(missing_columns)}")

    requested_lookbacks = parameters.get("lookbacks", {})
    components = []
    for definition in definitions:
        lookback = requested_lookbacks.get(definition.key, definition.default_lookback)
        if lookback is not None and not 2 <= int(lookback) <= 120:
            raise ValueError("lookback must be between 2 and 120")
        version = factor_versions[definition.key]
        components.append({"key": definition.key, "version": version.version, "lookback": lookback, "weight": None if rolling else 1 / len(definitions)})
    stored_parameters = {
        **parameters,
        "mode": "composite",
        "factor": composite_factor.factor_key,
        "dataset_version_id": dataset.id,
        "weighting": weighting,
        "components": components,
    }
    experiment = Experiment(
        name=_research_name(f"{len(components)}因子{METHODS[weighting]}组合研究", parameters),
        dataset_version_id=dataset.id,
        factor_version_id=composite_factor.id,
        parameters=stored_parameters,
        created_by_id=created_by_id,
        code_version=source_fingerprint(),
    )
    run = Run(experiment=experiment)
    session.add(run)
    session.commit()
    add_run_log(session, run, "queued", "多因子研究任务已创建并进入等待队列")
    return get_run(session, run.id)


def create_historical_run(session: Session, parameters: dict, created_by_id: str | None = None) -> Run:
    dataset = session.get(DatasetVersion, parameters["dataset_version_id"])
    if dataset is None:
        raise LookupError("dataset version not found")
    if dataset.status != "published" or (dataset.quality_report or {}).get("dataset_kind") != "hs300_bundle_v1":
        raise ValueError("historical research requires a published CSI 300 bundle")
    validation_start = parameters.get("validation_start_date")
    multi = dataset.dataset_key == multiyear.KEY
    if not multi and any(parameters.get(k) is not None for k in ("start_year", "end_year")):
        raise ValueError("请使用跨年数据包选择研究年份")
    if not multi and validation_start is not None and validation_start != "2024-07-01":
        raise ValueError("historical validation_start_date must be 2024-07-01")
    parameters = dict(parameters)
    if parameters.get("execution") is not None:
        if not dataset.quality_report.get("historical_exposures"):
            raise ValueError("交易模拟需要含未复权价格的行业市值增强包")
        parameters["execution"] = ExecutionConfig.model_validate(parameters["execution"]).model_dump(exclude_none=True)
        if parameters["execution"].get("enhancement") and not dataset.quality_report.get("benchmark"):
            raise ValueError("请先选择含真实沪深300点位的指数增强包")
    control = parameters.get("neutralization", "none")
    if control != "none" and not dataset.quality_report.get("historical_exposures"):
        raise ValueError("请选择含行业市值的沪深300历史包")
    # 117 pre-July roster days minus the embargo, or 242 minus embargo and one test day.
    limit = 116 if validation_start else (239 if parameters.get("execution") else 240)
    years = {}
    label = "2024"
    if multi:
        start, end, limit = multiyear.period(parameters.get("start_year"), parameters.get("end_year"),
                                            validation_start, bool(parameters.get("execution")))
        years = dict(start_year=start, end_year=end)
        label = str(start) if start == end else f"{start}—{end}"
    choice = parameters.get("factor_set", "price")
    if choice == "custom":
        if not multi:
            raise ValueError("自选因子需要跨年历史包")
        windows, inverted = custom_selection(parameters.get("factors"), parameters.get("inverted_factors"))
        years["inverted_factors"] = inverted
    else:
        windows = factor_windows(choice)
        if parameters.get("inverted_factors") is not None or (
                parameters.get("factors") is not None and parameters.get("factors") != list(windows)):
            raise ValueError("请切换到自选因子方案")
    if parameters.get("screening") is not None:
        if choice != "custom" or len(windows) < 2 or not validation_start:
            raise ValueError("筛选需要自选至少两个因子并设置跨年验证起点")
        years["screening"] = ScreeningConfig.model_validate(parameters["screening"]).model_dump()
    parameters["factors"] = list(windows)
    weighting, rolling = _weighting(parameters, limit)
    if weighting == "rolling_screen" and ("screening" not in years or parameters["training_window"] < 60):
        raise ValueError("滚动筛选需要启用跨年自选筛选，训练窗口至少 60 日")
    if set(windows).intersection(financial.FACTORS) and (not multi or not dataset.quality_report.get("financial")):
        raise ValueError("请选择含公告日财报的历史包")
    if choice != "price":
        years["factor_set"] = choice
    if len(windows) == 1:
        if rolling:
            raise ValueError("单因子不支持滚动组合权重")
        factor = next(item for item in ensure_factor_catalog(session) if item.factor_key == next(iter(windows)))
    else:
        factor = ensure_composite_factor(session, weighting)
    title = f"{label}沪深300" + financial.LABELS.get(choice, "动态池" if rolling else "历史四因子")
    if choice == "custom":
        title = f"{label}沪深300自选" + "、".join(("−" if k in inverted else "") + CUSTOM_NAMES[k] for k in windows)
    stored = {
        "mode": multiyear.MODE if multi else "historical_hs300_2024", "dataset_version_id": dataset.id, **years,
        **({"neutralization": control} if control != "none" else {}),
        **({"execution": parameters["execution"]} if parameters.get("execution") else {}),
        "groups": int(parameters.get("groups", 5)), "factors": list(windows),
        "lookbacks": windows, "weighting": weighting, "price_basis": "source_close",
        "components": [
            {"key": key, "version": "1.0.0", "lookback": window, "weight": None if rolling else 1 / len(windows)}
            for key, window in windows.items()
        ],
        "winsorize": True, "standardize": True, "mad_scale": 3.0,
        "transaction_cost_bps": 10.0,
    }
    if rolling:
        stored.update(training_window=parameters["training_window"], rebalance_interval=parameters["rebalance_interval"])
    if not 2 <= stored["groups"] <= 10:
        raise ValueError("groups must be between 2 and 10")
    if weighting == "optimized":
        stored.update({k: parameters[k] for k in DEFAULTS})
    if validation_start is not None:
        stored["validation_start_date"] = validation_start
    experiment = Experiment(
        name=_research_name(title + (METHODS[weighting] if rolling else "") + "研究", stored)
        + (" · 指数增强" if stored.get("execution", {}).get("enhancement")
           else " · 交易回测" if stored.get("execution") else ""),
        dataset_version_id=dataset.id,
        factor_version_id=factor.id, parameters=stored,
        created_by_id=created_by_id, code_version=source_fingerprint(),
    )
    run = Run(experiment=experiment)
    session.add(run)
    session.commit()
    add_run_log(session, run, "queued", "历史沪深300研究任务已创建")
    return get_run(session, run.id)


def get_run(session: Session, run_id: str) -> Run | None:
    return session.scalar(
        select(Run)
        .where(Run.id == run_id)
        .options(
            selectinload(Run.experiment).selectinload(Experiment.dataset_version),
            selectinload(Run.experiment).selectinload(Experiment.factor_version),
            selectinload(Run.artifacts),
            selectinload(Run.logs),
        )
    )


def list_run_summaries(session: Session, owner_id: str | None) -> list[dict]:
    # Keep JSON metrics, report bodies and logs out of recurring list requests.
    has_result = select(Artifact.id).where(
        Artifact.run_id == Run.id, Artifact.artifact_type == "metrics"
    ).exists()
    query = (
        select(Run.id, Run.experiment_id, Experiment.name.label("experiment_name"),
               Run.status, Run.progress, Run.error_summary, Run.queued_at, Run.started_at,
               Run.finished_at, Run.cancellation_requested_at, Experiment.parameters,
               Experiment.dataset_version_id, DatasetVersion.version.label("dataset_version"),
               Experiment.factor_version_id, FactorVersion.version.label("factor_version"),
               Experiment.code_version, has_result.label("has_result"))
        .select_from(Run).join(Run.experiment).join(Experiment.dataset_version)
        .join(Experiment.factor_version).order_by(Run.queued_at.desc(), Run.id.desc())
    )
    if owner_id is not None:
        query = query.where(Experiment.created_by_id == owner_id)
    return [dict(row) for row in session.execute(query).mappings()]


def list_runs(session: Session) -> list[Run]:
    return list(
        session.scalars(
            select(Run)
            .order_by(Run.queued_at.desc())
            .options(
                selectinload(Run.experiment).selectinload(Experiment.dataset_version),
                selectinload(Run.experiment).selectinload(Experiment.factor_version),
                selectinload(Run.artifacts),
                selectinload(Run.logs),
            )
        )
    )


def transition(session: Session, run: Run, target: RunStatus, *, error: str | None = None) -> None:
    allowed = {
        RunStatus.PENDING: {RunStatus.RUNNING, RunStatus.FAILED, RunStatus.CANCELLED},
        RunStatus.RUNNING: {RunStatus.SUCCESS, RunStatus.FAILED, RunStatus.CANCELLED},
    }
    if target not in allowed.get(run.status, set()):
        raise ValueError(f"invalid run transition: {run.status.value} -> {target.value}")
    run.status = target
    if target == RunStatus.RUNNING:
        run.started_at = utc_now()
        run.progress = 5
    if target in TERMINAL_STATUSES:
        run.finished_at = utc_now()
        run.progress = 100 if target == RunStatus.SUCCESS else run.progress
    run.error_summary = error
    event_messages = {
        RunStatus.RUNNING: ("started", "Worker开始执行研究任务", "info"),
        RunStatus.SUCCESS: ("completed", "研究指标与报告生成完成", "info"),
        RunStatus.FAILED: ("failed", error or "研究任务执行失败", "error"),
        RunStatus.CANCELLED: ("cancelled", error or "研究任务已取消", "warning"),
    }
    event, message, level = event_messages[target]
    run.logs.append(RunLog(level=level, event=event, message=message))
    session.commit()


def request_cancellation(session: Session, run: Run, actor_name: str) -> Run:
    run_id = run.id
    reason = f"由{actor_name}在执行前取消"
    requested = False
    cancelled = session.execute(
        update(Run).where(Run.id == run_id, Run.status == RunStatus.PENDING).values(
            status=RunStatus.CANCELLED, finished_at=utc_now(), error_summary=reason,
        )
    ).rowcount == 1
    if cancelled:
        session.add(RunLog(run_id=run_id, level="warning", event="cancelled", message=reason))
        session.commit()
    else:
        session.rollback()
        requested = session.execute(
            update(Run).where(
                Run.id == run_id, Run.status == RunStatus.RUNNING,
                Run.cancellation_requested_at.is_(None),
            ).values(cancellation_requested_at=utc_now())
        ).rowcount == 1
        if requested:
            session.add(RunLog(run_id=run_id, level="warning", event="cancellation_requested",
                               message=f"{actor_name}请求取消运行中任务"))
            session.commit()
        else:
            session.rollback()
    session.expire_all()
    current = get_run(session, run_id)
    if current is None:
        raise LookupError(f"run not found: {run_id}")
    if not cancelled and not requested and current.status in TERMINAL_STATUSES:
        raise ValueError("terminal run cannot be cancelled")
    return current


def _stop_if_cancelled(session: Session, run_id: str) -> Run:
    session.expire_all()
    run = get_run(session, run_id)
    if run is None:
        raise LookupError(f"run not found: {run_id}")
    if run.cancellation_requested_at is not None:
        transition(session, run, RunStatus.CANCELLED, error="Worker已响应取消请求")
    return run


def list_run_logs(session: Session, run_id: str) -> list[RunLog]:
    return list(session.scalars(select(RunLog).where(RunLog.run_id == run_id).order_by(RunLog.created_at)))


def claim_pending_run(session: Session, run_id: str) -> tuple[Run, bool]:
    """Atomically let at most one worker move a queued run to running."""
    result = session.execute(
        update(Run).where(Run.id == run_id, Run.status == RunStatus.PENDING).values(
            status=RunStatus.RUNNING, started_at=utc_now(), progress=5, error_summary=None,
        )
    )
    claimed = result.rowcount == 1
    if claimed:
        session.add(RunLog(run_id=run_id, level="info", event="started", message="Worker开始执行研究任务"))
        session.commit()
    else:
        session.rollback()
    session.expire_all()
    run = get_run(session, run_id)
    if run is None:
        raise LookupError(f"run not found: {run_id}")
    return run, claimed


def fail_pending_enqueue(session: Session, run_id: str) -> bool:
    """Record a broker failure only if no worker has claimed the run."""
    reason = "消息队列连接失败，任务未能入队"
    marked = session.execute(
        update(Run).where(Run.id == run_id, Run.status == RunStatus.PENDING).values(
            status=RunStatus.FAILED, finished_at=utc_now(), error_summary=reason,
        )
    ).rowcount == 1
    if marked:
        session.add(RunLog(run_id=run_id, level="error", event="failed", message=reason))
        session.commit()
    else:
        session.rollback()
    return marked


def _publish_results(session: Session, run: Run, observations: list[Observation],
                     result: dict, metrics_name: str, components=None) -> Run:
    """Prepare files privately, then arbitrate cancellation before making results visible."""
    from app.services.reports import create_report_artifact

    run_id = run.id
    add_run_log(session, run, "metrics_calculated", "IC、分组收益、多空净值和换手率计算完成")
    run = _stop_if_cancelled(session, run_id)
    if run.status == RunStatus.CANCELLED:
        return run
    root = get_settings().data_root
    final = root / "artifacts" / run_id
    final.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=final.parent, prefix=".preparing-") as work:
        staging = Path(work)
        observations_file = create_observation_artifact(run_id, observations, staging, components)
        report_file = create_report_artifact(run, result, staging)
        # This update and request_cancellation contend for the same row. An
        # accepted cancellation must never be followed by a successful report.
        completed = session.execute(
            update(Run).where(Run.id == run_id, Run.status == RunStatus.RUNNING,
                              Run.cancellation_requested_at.is_(None))
            .values(status=RunStatus.SUCCESS, progress=100, finished_at=utc_now())
        ).rowcount
        if not completed:
            session.rollback()
            return _stop_if_cancelled(session, run_id)
        for artifact in (observations_file, report_file):
            artifact.storage_uri = str(final / artifact.name)
        run.artifacts.extend([
            Artifact(artifact_type="metrics", name=metrics_name, content=result),
            observations_file, report_file,
        ])
        run.logs.append(RunLog(level="info", event="completed", message="研究指标与报告生成完成"))
        session.flush()
        (staging / "artifacts" / run_id).rename(final)
        session.commit()
    return get_run(session, run_id)


def execute_research_run(session: Session, run_id: str) -> Run:
    run, claimed = claim_pending_run(session, run_id)
    if not claimed:
        return run
    try:
        run = _stop_if_cancelled(session, run_id)
        if run.status == RunStatus.CANCELLED:
            return run
        if run.experiment.code_version != source_fingerprint():
            raise ValueError("研究任务的代码指纹与当前 Worker 不一致；请使用相同源码版本重试")
        parameters = run.experiment.parameters
        dataset = run.experiment.dataset_version
        if parameters.get("mode") in {"historical_hs300_2024", "historical_hs300"}:
            if dataset.status != "published" or (dataset.quality_report or {}).get("dataset_kind") != "hs300_bundle_v1":
                raise ValueError("historical research requires a published CSI 300 bundle")
            calendar, members, bars = load_historical_bundle(Path(dataset.storage_uri), dataset.checksum)
            add_run_log(session, run, "dataset_loaded", f"历史数据包校验通过：{len(calendar)}个市场日、{len(members)}个成员日")
            rolling = parameters.get("weighting", "equal") != "equal"
            rows, report = [], None
            signals = [] if parameters.get("execution") else None
            industry_names = {}
            choice = parameters.get("factor_set", "price")
            uses_financials = bool(set(parameters["factors"]).intersection(financial.FACTORS))
            closes = {} if signals is not None or uses_financials else None
            if parameters.get("neutralization", "none") != "none" or closes is not None:
                rows, report = load_exposures(Path(dataset.storage_uri), dataset.checksum, members, closes=closes, industry_names=industry_names, bars=bars)
                if report != dataset.quality_report.get("historical_exposures"):
                    raise ValueError("行业市值覆盖与注册记录不一致")
            full_members = members
            multi = parameters["mode"] == multiyear.MODE
            if multi:
                members, bars, rows = multiyear.select_period(members, bars, rows, closes,
                                                              parameters["start_year"], parameters["end_year"])
            components = {}
            audit = {}
            values = financial.signals(Path(dataset.storage_uri), dataset.checksum, full_members, members, closes) if uses_financials else None
            inverted = parameters.get("inverted_factors", ("pe", "pb") if choice == "fundamental" else ())
            for key in parameters["factors"]:
                run = _stop_if_cancelled(session, run_id)
                if run.status == RunStatus.CANCELLED:
                    return run
                components[key], audit[key] = calculate_historical_observations(
                    calendar, members, bars, key, include_unlabeled=rolling or bool(report) or choice == "custom",
                    financial_values=values, invert=key in inverted)
            del values
            observations, controls, diagnostics, plan, base = historical_scores(
                components, calendar, members, parameters, rows, signals=signals)
            if rolling:
                add_run_log(session, run, "walk_forward", f"动态股票池完成 {len(plan['folds'])} 段样本外验证")
            add_run_log(session, run, "factor_calculated", f"{len(components)} 项因子有效收益观测{len(observations)}条")
            run = _stop_if_cancelled(session, run_id)
            if run.status == RunStatus.CANCELLED:
                return run
            result = evaluate(observations, int(parameters["groups"]), winsorize=False,
                              standardize=False, transaction_cost_bps=10.0)
            coverage_days = sorted(members)
            if rolling:
                summarize(plan, base, result)
                coverage_days = [d for d in coverage_days if plan["folds"][0]["test_start"] <= str(d) <= plan["folds"][-1]["test_end"]]
            enrich_daily_coverage(result, coverage_days, {day: len(codes) for day, codes in members.items()})
            if diagnostics is not None:
                result["composite"] = diagnostics
                result["preprocessing"] = diagnostics["component_preprocessing"]
            else:
                result["preprocessing"] = dict(winsorize=True, standardize=True, method="MAD", mad_scale=3.)
            describe_selection(result, parameters)
            result["historical_audit"] = audit
            add_historical_controls(result, controls, report, parameters["groups"])
            if signals is not None:
                result["historical_exposures"] = report
                benchmark = None
                if parameters["execution"].get("enhancement"):
                    benchmark = load_benchmark(Path(dataset.storage_uri), dataset.checksum, full_members)
                    if benchmark[2] != dataset.quality_report.get("benchmark"):
                        raise ValueError("沪深300基准与注册记录不一致")
                result["execution"] = simulate(signals, coverage_days, bars, closes, parameters["execution"],
                                               rows=rows, benchmark=benchmark, industry_names=industry_names)
                add_run_log(session, run, "execution", f"次日开盘模拟完成，成交 {result['execution']['filled_orders']} 笔")
            if not rolling and parameters.get("validation_start_date"):
                result["time_split"] = evaluate_time_split(
                    observations, parameters["validation_start_date"],
                    groups=int(parameters["groups"]), winsorize=False,
                    standardize=False, mad_scale=3.0,
                )
            result["sample"] = {
                "price_basis": "source_close", "start_date": "2024-01-01",
                "end_date": "2024-12-31", "resolved_symbol_count": len(bars),
                "historical_bundle_id": (dataset.quality_report or {}).get("bundle_id"),
                "interpretation": "conditional_research_not_executable_trading",
            }
            if multi:
                result["sample"].update(start_date=f"{parameters['start_year']}-01-01", end_date=f"{parameters['end_year']}-12-31")
                multiyear.annual_breakdown(result)
            return _publish_results(session, run, observations, result, "historical_hs300_result.json", components)
        if (dataset.quality_report or {}).get("columnar"):
            verify_dataset_file(dataset)
            rows, market_positions = columnar.research_rows(columnar.snapshot_path(dataset), parameters.get("symbols"))
            engine = "DuckDB / Parquet"
        else:
            rows = load_price_file(Path(dataset.storage_uri), expected_checksum=dataset.checksum)
            market_positions = calendar_positions(rows)
            engine = "CSV"
        add_run_log(session, run, "dataset_loaded", f"数据校验通过，{engine} 读取{len(rows)}行记录")
        run = _stop_if_cancelled(session, run_id)
        if run.status == RunStatus.CANCELLED:
            return run
        rows = _filter_rows(rows, parameters.get("symbols"))
        candidate_counts = Counter(row.trade_date for row in rows)
        price_basis = parameters.get("price_basis", "source_close")
        _validate_dataset_price_basis(dataset, price_basis, parameters.get("symbols"))
        rows = apply_price_basis(rows, price_basis)
        add_run_log(session, run, "price_basis_applied", f"研究价格口径：{price_basis}")
        resolved_symbols = sorted({row.symbol for row in rows})
        if len(resolved_symbols) < int(parameters["groups"]):
            raise ValueError("selected sample contains fewer symbols than the requested groups")
        add_run_log(session, run, "sample_selected", f"样本筛选完成，共{len(resolved_symbols)}只证券")
        composite_diagnostics = component_observations = None
        rolling = parameters.get("weighting", "equal") != "equal"
        if parameters.get("mode") == "composite":
            component_observations = {
                item["key"]: _filter_observations(
                    calculate_factor(item["key"], rows, item.get("lookback"), market_positions=market_positions,
                                     include_unlabeled=rolling),
                    parameters.get("start_date"),
                    parameters.get("end_date"),
                )
                for item in parameters["components"]
            }
            if rolling:
                observations, controls, composite_diagnostics, plan, base = walk_forward(
                    component_observations, rows, market_positions, parameters)
                add_run_log(session, run, "walk_forward", f"完成 {len(plan['folds'])} 段滚动验证，仅汇总样本外信号")
            else:
                observations, composite_diagnostics = combine_factor_observations(
                    component_observations,
                    {item["key"]: float(item["weight"]) for item in parameters["components"]},
                    winsorize=bool(parameters.get("winsorize", True)),
                    standardize=bool(parameters.get("standardize", True)),
                    mad_scale=float(parameters.get("mad_scale", 3.0)),
                )
            add_run_log(session, run, "factor_calculated", f"{len(component_observations)}个因子完成对齐，得到{len(observations)}个共同观测")
        else:
            observations = _filter_observations(
                calculate_factor(parameters["factor"], rows, parameters.get("lookback"), market_positions=market_positions),
                parameters.get("start_date"),
                parameters.get("end_date"),
            )
            add_run_log(session, run, "factor_calculated", f"因子计算完成，得到{len(observations)}个观测")
        run = _stop_if_cancelled(session, run_id)
        if run.status == RunStatus.CANCELLED:
            return run
        if not rolling:
            observations, controls = prepare_signal(observations, rows, parameters, composite_diagnostics is not None)
        prepared = bool(composite_diagnostics or controls)
        result = evaluate(
            observations,
            int(parameters["groups"]),
            winsorize=False if prepared else bool(parameters.get("winsorize", True)),
            standardize=False if prepared else bool(parameters.get("standardize", True)),
            mad_scale=float(parameters.get("mad_scale", 3.0)),
            transaction_cost_bps=float(parameters.get("transaction_cost_bps", 0)),
        )
        sample_start = date.fromisoformat(parameters["start_date"]) if parameters.get("start_date") else None
        sample_end = date.fromisoformat(parameters["end_date"]) if parameters.get("end_date") else None
        selected_market_dates = [day for day in market_positions if
                                 (sample_start is None or day >= sample_start) and
                                 (sample_end is None or day <= sample_end)]
        if rolling:
            summarize(plan, base, result)
            selected_market_dates = [d for d in selected_market_dates
                                     if plan["folds"][0]["test_start"] <= str(d) <= plan["folds"][-1]["test_end"]]
        enrich_daily_coverage(result, selected_market_dates, candidate_counts)
        if not rolling and parameters.get("validation_start_date"):
            result["time_split"] = evaluate_time_split(
                observations, parameters["validation_start_date"], groups=int(parameters["groups"]),
                winsorize=False if prepared else bool(parameters.get("winsorize", True)),
                standardize=False if prepared else bool(parameters.get("standardize", True)),
                mad_scale=float(parameters.get("mad_scale", 3.0)),
            )
        if composite_diagnostics:
            result["composite"] = composite_diagnostics
            result["preprocessing"] = composite_diagnostics["component_preprocessing"]
        if controls:
            baseline, info = controls
            raw = evaluate(baseline, int(parameters["groups"]), winsorize=False, standardize=False)
            info.update(paired_summary(raw, result))
            result["neutralization"] = info
            result["preprocessing"] = {
                **result["preprocessing"],
                "winsorize": parameters.get("winsorize", True),
                "standardize": parameters.get("standardize", True),
                "method": "MAD" if parameters.get("winsorize", True) else "none",
                "mad_scale": parameters.get("mad_scale", 3.0) if parameters.get("winsorize", True) else None,
                "neutralization": info["mode"],
            }
        if (dataset.quality_report or {}).get("market_exposures"):
            result["market_exposures"] = dataset.quality_report["market_exposures"]
        result["sample"] = {
            "price_basis": price_basis,
            "start_date": parameters.get("start_date"),
            "end_date": parameters.get("end_date"),
            "requested_symbols": parameters.get("symbols"),
            "resolved_symbol_count": len(resolved_symbols),
        }
        return _publish_results(session, run, observations, result, "single_factor_result.json", component_observations)
    except Exception as exc:
        session.rollback()
        run = get_run(session, run_id)
        if run is not None and run.status == RunStatus.RUNNING:
            transition(session, run, RunStatus.FAILED, error=str(exc)[:1000])
        raise


def serialize_run(run: Run) -> dict:
    result_artifact = next((item for item in run.artifacts if item.artifact_type == "metrics"), None)
    return {
        "id": run.id,
        "experiment_id": run.experiment_id,
        "experiment_name": run.experiment.name,
        "status": run.status,
        "progress": run.progress,
        "error_summary": run.error_summary,
        "queued_at": run.queued_at,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "cancellation_requested_at": run.cancellation_requested_at,
        "parameters": run.experiment.parameters,
        "dataset_version_id": run.experiment.dataset_version_id,
        "dataset_version": run.experiment.dataset_version.version,
        "factor_version_id": run.experiment.factor_version_id,
        "factor_version": run.experiment.factor_version.version,
        "code_version": run.experiment.code_version,
        "observation_parquet": next(((a.content or {}).get("parquet") for a in run.artifacts
                                     if a.artifact_type == "observations"), None),
        "result": result_artifact.content if result_artifact else None,
    }
