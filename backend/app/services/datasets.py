from __future__ import annotations

import csv
import hashlib
import io
import math
import re
from dataclasses import dataclass
from itertools import islice
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

import duckdb
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import DatasetVersion
from app.services import columnar
from app.services.exposure_data import ExposureCheck
from app.services.historical_bundle import BUNDLE_ID, verify_historical_bundle
from app.services.market_calendar import CALENDAR_VERSION, CALENDAR_SOURCES, is_announced_weekday_closure


REQUIRED_COLUMNS = {"trade_date", "symbol", "close"}
OPTIONAL_NUMERIC_COLUMNS = {"open", "high", "low", "volume", "amount", "adj_factor", "turnover_rate", "total_mv", "pe", "pb", "roe", "netprofit_yoy"}
DATASET_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{2,49}$")
TRADE_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class DatasetValidationError(ValueError):
    def __init__(self, message: str, report: dict | None = None):
        super().__init__(message)
        self.report = report or {"valid": False, "errors": [message]}


@dataclass(frozen=True)
class ParsedDataset:
    row_count: int
    symbol_count: int
    start_date: date
    end_date: date
    report: dict


def _number(value: str, column: str, line: int) -> float:
    if value == "":
        raise DatasetValidationError(f"第{line}行的{column}不能为空")
    try:
        number = float(value)
    except ValueError as exc:
        raise DatasetValidationError(f"第{line}行的{column}不是有效数字") from exc
    if not math.isfinite(number):
        raise DatasetValidationError(f"第{line}行的{column}必须是有限数值")
    return number


def _numeric_summary(values: list[float], column: str) -> dict:
    mean = sum(values) / len(values)
    if not math.isfinite(mean):
        raise DatasetValidationError(f"{column}的均值溢出，请检查异常数值")
    return {"count": len(values), "min": min(values), "max": max(values), "mean": mean}


def validate_csv(content: bytes) -> ParsedDataset:
    try:
        return _validate_csv(content)
    except csv.Error as exc:
        raise DatasetValidationError("CSV格式异常，请检查引号是否配对、单个字段是否过长") from exc


def _validate_csv(content: bytes) -> ParsedDataset:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DatasetValidationError("CSV必须使用UTF-8编码") from exc
    if "\x00" in text:
        raise DatasetValidationError("CSV包含空字符，请检查文件编码")
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    return _validate_rows(reader.fieldnames or [], reader)


def _validate_rows(fieldnames, reader):
    """Common business rules for UTF-8 CSV and flat Parquet sources."""
    if any(not item or not item.strip() for item in fieldnames):
        raise DatasetValidationError("CSV表头包含空字段名")
    if any(item != item.strip() for item in fieldnames):
        raise DatasetValidationError("标准CSV表头不能包含首尾空格，请使用字段适配功能")
    if len(fieldnames) != len(set(fieldnames)):
        raise DatasetValidationError("CSV表头包含重复字段名")
    columns = set(fieldnames)
    missing = sorted(REQUIRED_COLUMNS - columns)
    if missing:
        raise DatasetValidationError(f"缺少必填字段：{', '.join(missing)}")

    try:
        exposures = ExposureCheck(columns) if "exposure_schema" in columns else None
    except ValueError as exc:
        raise DatasetValidationError(str(exc)) from exc
    seen: set[tuple[str, date]] = set()
    symbols: set[str] = set()
    dates: list[date] = []
    weekend_dates: set[date] = set()
    weekend_rows = 0
    closure_dates: set[date] = set()
    closure_rows = 0
    uncovered_years: set[int] = set()
    uncovered_rows = 0
    symbol_dates: dict[str, list[date]] = {}
    errors: list[str] = []
    missing_counts = {column: 0 for column in columns}
    missing_adj_factor_by_symbol: dict[str, int] = {}
    numeric_values: dict[str, list[float]] = {column: [] for column in ({"close"} | OPTIONAL_NUMERIC_COLUMNS) & columns}
    rows = 0
    for line, raw in enumerate(reader, start=2):
        rows += 1
        try:
            if None in raw or any(value is None for value in raw.values()):
                raise DatasetValidationError(f"第{line}行的列数与表头不一致")
            for column in columns:
                if not (raw.get(column) or "").strip():
                    missing_counts[column] += 1
            symbol = (raw.get("symbol") or "").strip()
            if not symbol:
                raise DatasetValidationError(f"第{line}行的symbol不能为空")
            trade_date_text = (raw.get("trade_date") or "").strip()
            try:
                if not TRADE_DATE_PATTERN.fullmatch(trade_date_text):
                    raise ValueError("trade_date format")
                trade_date = date.fromisoformat(trade_date_text)
            except ValueError as exc:
                raise DatasetValidationError(f"第{line}行的trade_date不是YYYY-MM-DD格式") from exc
            key = (symbol, trade_date)
            if key in seen:
                raise DatasetValidationError(f"第{line}行存在重复证券日期：{symbol} {trade_date}")
            close = _number((raw.get("close") or "").strip(), "close", line)
            if close <= 0:
                raise DatasetValidationError(f"第{line}行的close必须大于0")
            numeric_values["close"].append(close)

            numeric: dict[str, float] = {}
            for column in OPTIONAL_NUMERIC_COLUMNS & columns:
                value = (raw.get(column) or "").strip()
                if value:
                    numeric[column] = _number(value, column, line)
                    numeric_values[column].append(numeric[column])
            for column in ("open", "high", "low"):
                if column in numeric and numeric[column] <= 0:
                    raise DatasetValidationError(f"第{line}行的{column}必须大于0")
            for column in ("volume", "amount", "turnover_rate", "total_mv"):
                if column in numeric and numeric[column] < 0:
                    raise DatasetValidationError(f"第{line}行的{column}不能为负数")
            if "adj_factor" in numeric and numeric["adj_factor"] <= 0:
                raise DatasetValidationError(f"第{line}行的adj_factor必须大于0")
            if "high" in numeric and numeric["high"] < max(
                close, numeric.get("open", close), numeric.get("low", close)
            ):
                raise DatasetValidationError(f"第{line}行的high低于open、close或low")
            if "low" in numeric and numeric["low"] > min(close, numeric.get("open", close)):
                raise DatasetValidationError(f"第{line}行的low高于open或close")
            if exposures:
                try:
                    exposures.add(raw, symbol, trade_date)
                except ValueError as exc:
                    raise DatasetValidationError(f"第{line}行的{exc}") from exc
            seen.add(key)
            symbols.add(symbol)
            if "adj_factor" in columns and not (raw.get("adj_factor") or "").strip():
                missing_adj_factor_by_symbol[symbol] = missing_adj_factor_by_symbol.get(symbol, 0) + 1
            dates.append(trade_date)
            if trade_date.weekday() >= 5:
                weekend_dates.add(trade_date)
                weekend_rows += 1
            if trade_date.year not in CALENDAR_SOURCES:
                uncovered_years.add(trade_date.year)
                uncovered_rows += 1
            elif is_announced_weekday_closure(trade_date):
                closure_dates.add(trade_date)
                closure_rows += 1
            symbol_dates.setdefault(symbol, []).append(trade_date)
        except DatasetValidationError as exc:
            errors.append(str(exc))
            if len(errors) >= 20:
                break

    if not rows:
        raise DatasetValidationError("CSV不包含数据行")
    if errors:
        raise DatasetValidationError(
            "数据质量检查失败",
            {"valid": False, "checked_rows": rows, "error_count": len(errors), "errors": errors},
        )
    calendar_positions = {day: index for index, day in enumerate(sorted(set(dates)))}
    internal_gaps = [
        calendar_positions[max(observed)] - calendar_positions[min(observed)] + 1 - len(observed)
        for observed in symbol_dates.values()
    ]
    try:
        exposure_meta = {"market_exposures": exposures.summary()} if exposures else {}
    except ValueError as exc:
        raise DatasetValidationError(str(exc)) from exc
    return ParsedDataset(
        row_count=rows,
        symbol_count=len(symbols),
        start_date=min(dates),
        end_date=max(dates),
        report={
            **exposure_meta,
            "valid": True,
            "checked_rows": rows,
            "duplicate_count": 0,
            "error_count": 0,
            "inferred_market_date_count": len(calendar_positions),
            "weekend_date_count": len(weekend_dates),
            "weekend_row_count": weekend_rows,
            "announced_closure_calendar_version": CALENDAR_VERSION,
            "announced_weekday_closure_date_count": len(closure_dates),
            "announced_weekday_closure_row_count": closure_rows,
            "announced_weekday_closure_dates": [day.isoformat() for day in sorted(closure_dates)],
            "calendar_uncovered_years": sorted(uncovered_years),
            "calendar_uncovered_row_count": uncovered_rows,
            "internal_calendar_gap_count": sum(internal_gaps),
            "symbols_with_internal_calendar_gaps": sum(count > 0 for count in internal_gaps),
            "required_columns": sorted(REQUIRED_COLUMNS),
            "columns": sorted(columns),
            "missing_counts": missing_counts,
            "missing_adj_factor_by_symbol": dict(sorted(missing_adj_factor_by_symbol.items())),
            "completeness": {
                column: (rows - missing_counts[column]) / rows for column in sorted(columns)
            },
            "numeric_summary": {
                column: _numeric_summary(values, column)
                for column, values in sorted(numeric_values.items()) if values
            },
        },
    )


def validate_parquet(path):
    try:
        with columnar.parquet_source(path) as (fields, rows):
            return _validate_rows(fields, rows)
    except DatasetValidationError:
        raise
    except (duckdb.Error, ValueError, OverflowError) as exc:
        reason = "无法解析文件，请检查格式和大小" if isinstance(exc, duckdb.Error) else str(exc)
        raise DatasetValidationError("Parquet 校验失败，" + reason) from exc


def _typed_records(reader):
    for row in reader:
        record = []
        for key, kind in columnar.PRICE_TYPES.items():
            value = (row.get(key) or "").strip()
            if kind == "DATE":
                record.append(date.fromisoformat(value))
            elif kind == "DOUBLE":
                record.append(float(value) if value else None)
            else:
                record.append(value or None)
        yield record


def _write_prices(source, content):
    target = source.with_name("prices.parquet")
    if source.suffix == ".parquet":
        with columnar.parquet_source(source) as (_, reader):
            return columnar.write_table(target, columnar.PRICE_TYPES, _typed_records(reader))
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    return columnar.write_table(target, columnar.PRICE_TYPES, _typed_records(reader))


def verify_dataset_file(dataset: DatasetVersion) -> Path:
    path = Path(dataset.storage_uri)
    if (dataset.quality_report or {}).get("dataset_kind") == "hs300_bundle_v1":
        verify_historical_bundle(path, dataset.checksum)
        return path
    if not path.is_file():
        raise FileNotFoundError("dataset file not found")
    if columnar.digest(path) != dataset.checksum:
        raise ValueError("dataset checksum mismatch")
    columnar.verify_snapshot(dataset)
    return path


def _read_verified_csv(dataset: DatasetVersion) -> bytes:
    path = Path(dataset.storage_uri)
    if not path.is_file():
        raise FileNotFoundError("dataset file not found")
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != dataset.checksum:
        raise ValueError("dataset checksum mismatch")
    return content


def preview_dataset(dataset: DatasetVersion, limit: int = 20) -> dict:
    if (dataset.quality_report or {}).get("dataset_kind") == "hs300_bundle_v1":
        verify_dataset_file(dataset)
        report = dataset.quality_report or {}
        rows = [
            {"item": "bundle_id", "value": str(report.get("bundle_id", ""))},
            {"item": "verified_files", "value": str(report.get("verified_files", ""))},
            {"item": "member_trading_days", "value": str(report.get("member_trading_days", ""))},
            {"item": "member_rows", "value": str(report.get("member_rows", ""))},
            {"item": "price_rows", "value": str(dataset.row_count)},
        ]
        return {"dataset_id": dataset.id, "columns": ["item", "value"], "rows": rows,
                "preview_count": len(rows), "total_rows": len(rows), "truncated": False}
    limit = max(1, min(limit, 100))
    if Path(dataset.storage_uri).suffix == ".parquet":
        path = verify_dataset_file(dataset)
        with columnar.parquet_source(path) as (columns, reader):
            rows = [{k: v[:200] for k, v in row.items()} for row in islice(reader, limit)]
        return dict(dataset_id=dataset.id, columns=columns, rows=rows, preview_count=len(rows),
                    total_rows=dataset.row_count, truncated=dataset.row_count > len(rows))
    columnar.verify_snapshot(dataset)
    content = _read_verified_csv(dataset)
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    columns = [column.strip() for column in (reader.fieldnames or [])]
    rows = []
    for index, raw in enumerate(reader):
        if index >= limit:
            break
        rows.append({column: (raw.get(column) or "")[:200] for column in columns})
    return {
        "dataset_id": dataset.id,
        "columns": columns,
        "rows": rows,
        "preview_count": len(rows),
        "total_rows": dataset.row_count,
        "truncated": dataset.row_count > len(rows),
    }


def import_prices(
    session: Session,
    *,
    content: bytes,
    source_filename: str,
    dataset_key: str,
    name: str,
    data_root: Path,
    quality_metadata: dict | None = None,
    created_by: str | None = None,
) -> DatasetVersion:
    if not DATASET_KEY_PATTERN.fullmatch(dataset_key):
        raise DatasetValidationError("数据集标识只能包含小写字母、数字和下划线，且必须以字母开头")
    if not name.strip():
        raise DatasetValidationError("数据集名称不能为空")
    if len(name.strip()) > 200 or len(Path(source_filename).name) > 255:
        raise DatasetValidationError("数据集名称不能超过200个字符，文件名不能超过255个字符")
    suffix = Path(source_filename).suffix.lower()
    if suffix not in (".csv", ".parquet"):
        raise DatasetValidationError("仅支持 CSV 或 Parquet 文件")
    parsed = validate_csv(content) if suffix == ".csv" else None
    checksum = hashlib.sha256(content).hexdigest()
    version = datetime.now(timezone.utc).strftime("%Y%m%d.%H%M%S.%f")
    version_id = str(uuid4())
    target_dir = data_root / dataset_key / version
    target_dir.mkdir(parents=True, exist_ok=False)
    target = target_dir / f"{version_id}{suffix}"
    try:
        target.write_bytes(content)
        if parsed is None:
            parsed = validate_parquet(target)
        snapshot = _write_prices(target, content)
        if snapshot["rows"] != parsed.row_count:
            raise DatasetValidationError("行情快照与校验行数不一致")
        snapshot["source_format"] = suffix[1:]
        dataset = DatasetVersion(
            id=version_id,
            dataset_key=dataset_key,
            name=name.strip(),
            version=version,
            start_date=parsed.start_date,
            end_date=parsed.end_date,
            row_count=parsed.row_count,
            symbol_count=parsed.symbol_count,
            checksum=checksum,
            storage_uri=str(target),
            source_filename=Path(source_filename).name,
            created_by_username=created_by,
            quality_report={**parsed.report, **(quality_metadata or {}), "columnar": snapshot},
            status="draft",
        )
        session.add(dataset)
        session.commit()
    except Exception:
        session.rollback()
        try:
            target.with_name("prices.parquet").unlink(missing_ok=True)
            target.unlink(missing_ok=True)
            target_dir.rmdir()
        except OSError:
            pass  # Preserve the original write/commit error; a nonempty directory is not ours to remove.
        raise
    session.refresh(dataset)
    return dataset


# Compatibility for existing CSV clients and offline tools.
import_csv = import_prices


def list_dataset_versions(session: Session) -> list[DatasetVersion]:
    return list(session.scalars(select(DatasetVersion).order_by(DatasetVersion.created_at.desc())))


def register_hs300_bundle(session: Session, *, bundle_id: str, data_root: Path,
                          created_by: str | None = None) -> DatasetVersion:
    if not BUNDLE_ID.fullmatch(bundle_id):
        raise DatasetValidationError("无效的历史数据包标识")
    manifest_path = data_root.parent / "real" / "bundles" / bundle_id / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError("historical bundle not found")
    verified = verify_historical_bundle(manifest_path)
    manifest = verified["manifest"]
    version = manifest["version_sha256"][:16]
    multi = manifest["schema_version"] == 2
    key = "hs300_2020_2025" if multi else "hs300_2024"
    existing = session.scalar(select(DatasetVersion).where(
        DatasetVersion.dataset_key == key, DatasetVersion.version == version,
    ))
    if existing is not None:
        raise DatasetValidationError("历史数据包已注册")
    extra = {}
    if multi or any(k.startswith("exposures/") for k in manifest["file_sha256"]):
        from app.domain.historical_research import load_historical_bundle
        from app.services.historical_exposures import load_exposures
        _, members, bars = load_historical_bundle(manifest_path, verified["checksum"])
        _, extra["historical_exposures"] = load_exposures(manifest_path, verified["checksum"], members, bars=bars)
        from app.services.benchmark import INDEX, load_benchmark
        if INDEX in manifest["file_sha256"]:
            _, _, extra["benchmark"] = load_benchmark(manifest_path, verified["checksum"], members)
    from app.domain import financial
    if multi and financial.FILE in manifest["file_sha256"]:
        events = financial.disclosures(manifest_path, verified["checksum"], set(bars))
        extra["financial"] = dict(symbols=len(events), reports=sum(map(len, events.values())), notice=financial.NOTICE)
    suffix = " · 行业市值" if extra else ""
    if "financial" in extra:
        suffix = " · 公告日财报" + suffix
    if "benchmark" in extra:
        suffix += " · 指数增强"
    dataset = DatasetVersion(
        dataset_key=key, name=("沪深300历史研究（2020—2025）" if multi else "沪深300历史成分与行情（2024）") + suffix,
        version=version, market="CN_A", frequency="1d",
        start_date=date.fromisoformat(manifest["research_start"]),
        end_date=date.fromisoformat(manifest["research_end"]),
        row_count=manifest["price_rows"], symbol_count=manifest["price_symbols"],
        checksum=verified["checksum"], storage_uri=str(manifest_path.resolve()),
        source_filename="manifest.json", status="draft",
        created_by_username=created_by,
        quality_report={
            **extra, "valid": True, "dataset_kind": "hs300_bundle_v1",
            "bundle_id": bundle_id, "verified_files": verified["verified_files"],
            "member_trading_days": manifest["member_trading_days"],
            "member_rows": manifest["member_rows"],
            "member_day_audit": manifest.get("member_day_audit", {}),
            "verification_scope": "manifest_identity_and_all_file_hashes",
        },
    )
    session.add(dataset)
    session.commit()
    session.refresh(dataset)
    return dataset


def get_dataset_version(session: Session, dataset_id: str) -> DatasetVersion | None:
    return session.get(DatasetVersion, dataset_id)


def publish_dataset_version(session: Session, dataset: DatasetVersion, *,
                            published_by: str | None = None) -> DatasetVersion:
    if dataset.status not in {"draft", "published"}:
        raise ValueError(f"cannot publish dataset in status {dataset.status}")
    verify_dataset_file(dataset)
    if dataset.status == "published":
        return dataset
    # Two admins may both have loaded the same draft. Only the first may stamp it.
    session.execute(
        update(DatasetVersion)
        .where(DatasetVersion.id == dataset.id, DatasetVersion.status == "draft")
        .values(status="published", published_at=datetime.now(timezone.utc),
                published_by_username=published_by)
    )
    session.commit()
    session.refresh(dataset)
    if dataset.status != "published":
        raise ValueError("数据版本状态已变更，请刷新后重试")
    return dataset
