"""Typed, private Parquet snapshots. Only server-defined queries and paths are used."""
from __future__ import annotations

import hashlib
from contextlib import contextmanager
from datetime import datetime, time
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from app.domain.research import PriceRow

PRICE_TYPES = {"trade_date": "DATE", "symbol": "VARCHAR", "close": "DOUBLE",
               "turnover_rate": "DOUBLE", "total_mv": "DOUBLE", "pe": "DOUBLE",
               "adj_factor": "DOUBLE", "industry": "VARCHAR", "pb": "DOUBLE",
               "roe": "DOUBLE", "netprofit_yoy": "DOUBLE", "open": "DOUBLE",
               "high": "DOUBLE", "low": "DOUBLE", "volume": "DOUBLE", "amount": "DOUBLE"}
FACTOR_TYPES = {"trade_date": "DATE", "symbol": "VARCHAR", "factor": "DOUBLE", "forward_return": "DOUBLE"}
MAX_ROWS = 1_000_000
BATCH = 8192


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


@contextmanager
def connection(path):
    # DuckDB operates on one private file. Never pass a user filename or SQL expression.
    with duckdb.connect(config={"threads": 1, "memory_limit": "256MB",
                                "autoload_known_extensions": False,
                                "autoinstall_known_extensions": False}) as db:
        db.execute("SET allowed_paths = ?", [[str(path.resolve())]])
        db.execute("SET enable_external_access = false")
        yield db


def write_table(path, schema, records):
    with TemporaryDirectory(prefix=".parquet-", dir=path.parent) as work:
        staged = Path(work) / path.name
        info = _write_table(staged, schema, records)
        staged.replace(path)
    return info


def _write_table(path, schema, records):
    fields = ", ".join(f'"{key}" {kind}' for key, kind in schema.items())
    arrays = ", ".join(f"unnest(?::{kind}[])" for kind in schema.values())
    total = 0
    with connection(path) as db:
        db.execute(f"CREATE TABLE snapshot ({fields})")
        iterator = iter(records)
        while batch := list(islice(iterator, BATCH)):
            db.execute(f"INSERT INTO snapshot SELECT {arrays}", [list(col) for col in zip(*batch, strict=True)])
            total += len(batch)
        db.execute("COPY snapshot TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(path.resolve())])
    return {"sha256": digest(path), "rows": total, "bytes": path.stat().st_size,
            "schema_version": 1, "engine": "DuckDB", "engine_version": duckdb.__version__}


def _text(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo or value.time() != time.min:
            raise ValueError("时间戳必须是不带时区的零点日期")
        value = value.date()
    text = str(value)
    if "\x00" in text or len(text) > 131072:
        raise ValueError("Parquet 字段过长或包含空字符")
    return text


@contextmanager
def parquet_source(path):
    with connection(path) as db:
        source = str(path.resolve())
        meta = db.execute("SELECT num_rows, num_row_groups FROM parquet_file_metadata(?)", [source]).fetchone()
        if not meta or not 0 < meta[0] <= MAX_ROWS or meta[1] > 10000:
            raise ValueError("Parquet 需要 1 至 100 万行，行组不能超过 10000 个")
        size = db.execute("SELECT sum(total_uncompressed_size) FROM parquet_metadata(?)", [source]).fetchone()[0]
        if not size or size > 256 * 1024**2:
            raise ValueError("Parquet 未压缩数据超过 256 MiB 或为空")
        schema = db.execute("SELECT name, num_children FROM parquet_schema(?)", [source]).fetchall()[1:]
        names = [name for name, _ in schema]
        if not 1 <= len(names) <= 64 or any(children for _, children in schema):
            raise ValueError("Parquet 仅支持不超过 64 列的平面表")
        if len({name.casefold() for name in names}) != len(names):
            raise ValueError("Parquet 存在重复列名")
        reader = db.execute("SELECT * FROM read_parquet(?, hive_partitioning=false)", [source])
        types = {col[0]: str(col[1]) for col in reader.description}
        if list(types) != names or any(t in ("BLOB", "INTERVAL", "TIME WITH TIME ZONE") for t in types.values()):
            raise ValueError("Parquet 字段类型或列名不受支持")
        if "symbol" in types and types["symbol"] != "VARCHAR":
            raise ValueError("Parquet 的 symbol 必须为字符串，以保留证券代码前导零")

        def records():
            total = 0
            while batch := reader.fetchmany(512):
                for row in batch:
                    values = [_text(value) for value in row]
                    total += sum(map(len, values))
                    if total > 128 * 1024**2:
                        raise ValueError("Parquet 展开后的字段总长度超过限制")
                    yield dict(zip(names, values, strict=True))

        yield names, records()


def snapshot_path(dataset):
    return Path(dataset.storage_uri).with_name("prices.parquet")


def verify_snapshot(dataset):
    info = (dataset.quality_report or {}).get("columnar")
    if not info:
        return None
    path = snapshot_path(dataset)
    if not path.is_file():
        raise FileNotFoundError("行情 Parquet 快照缺失")
    if info.get("schema_version") != 1 or info.get("rows") != dataset.row_count or digest(path) != info.get("sha256"):
        raise ValueError("行情 Parquet 快照校验失败")
    return path


def research_rows(path, symbols):
    # Preserve the entire market calendar even if a selected stock is suspended.
    source = str(path.resolve())
    with connection(path) as db:
        dates = db.execute("SELECT DISTINCT trade_date FROM read_parquet(?) ORDER BY trade_date", [source])
        positions = {day: i for i, (day,) in enumerate(dates.fetchall())}
        fields = ", ".join(PriceRow.__dataclass_fields__)
        query = f"SELECT {fields} FROM read_parquet(?)"
        args = [source]
        if symbols:
            query += " WHERE symbol IN (SELECT unnest(?::VARCHAR[]))"
            args.append(list(symbols))
        result = db.execute(query, args)
        rows = []
        while batch := result.fetchmany(BATCH):
            rows.extend(PriceRow(*row) for row in batch)
    return rows, positions


def query_prices(path, symbol, start, end, limit):
    clauses, args = [], [str(path.resolve())]
    for predicate, value in (("symbol = ?", symbol), ("trade_date >= ?", start), ("trade_date <= ?", end)):
        if value is not None:
            clauses.append(predicate)
            args.append(value)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with connection(path) as db:
        query = " FROM read_parquet(?)" + where
        count = db.execute("SELECT count(*)" + query, args).fetchone()[0]
        result = db.execute("SELECT *" + query + " ORDER BY trade_date, symbol LIMIT ?", [*args, limit])
        names = [col[0] for col in result.description]
        rows = [dict(zip(names, map(_text, row), strict=True)) for row in result.fetchall()]
    return names, rows, count
