"""Immutable 2024 CSI 300 price index and optional constituent weights."""
import csv
import hashlib
import io
import json
import math
from datetime import date

INDEX = "benchmark/tencent-sh000300.json"
WEIGHTS = "benchmark/weights.csv"


def load_benchmark(path, checksum, members):
    manifest = path.read_bytes()
    if hashlib.sha256(manifest).hexdigest() != checksum:
        raise ValueError("指数清单校验失败")
    hashes = json.loads(manifest)["file_sha256"]

    def checked(key):
        if key not in hashes:
            raise ValueError("请选择沪深300指数增强数据包")
        raw = (path.parent / key).read_bytes()
        if hashlib.sha256(raw).hexdigest() != hashes[key]:
            raise ValueError("基准文件校验失败")
        return raw

    try:
        payload = json.loads(checked(INDEX))
        records = payload["data"]["sh000300"]["day"]
        prices = {date.fromisoformat(r[0]): float(r[2]) for r in records}
        if (payload["code"] != 0 or len(prices) != len(records) or list(prices) != sorted(members)
                or any(not math.isfinite(p) or p <= 0 for p in prices.values())):
            raise ValueError("沪深300基准日期、代码或价格异常")
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("沪深300基准格式异常") from exc
    weights = {}
    if WEIGHTS in hashes:
        reader = csv.DictReader(io.StringIO(checked(WEIGHTS).decode("utf-8-sig")))
        if reader.fieldnames != ["date", "code", "weight"]:
            raise ValueError("需要 date,code,weight 三列")
        for row in reader:
            day, code, w = date.fromisoformat(row["date"]), row["code"], float(row["weight"])
            group = weights.setdefault(day, {})
            if code not in members.get(day, ()) or code in group or not 0 <= w <= 1:
                raise ValueError("成分权重范围、证券或日期异常")
            group[code] = w
        for day, codes in members.items():
            if weights.get(day, {}).keys() != codes or abs(math.fsum(weights[day].values()) - 1) > 1e-6:
                raise ValueError(f"{day} 需要完整成分权重且合计为 1")
    info = dict(code="000300", source="腾讯证券", price_sha256=hashes[INDEX],
                days=len(prices), weights_sha256=hashes.get(WEIGHTS),
                industry_basis="导入的逐日成分权重" if weights else "可用成分总市值代理")
    return prices, weights, info
