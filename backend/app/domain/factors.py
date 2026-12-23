"""Built-in factor registry and dependency-free calculation functions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from statistics import fmean, pstdev
from typing import Callable

from app.domain.research import Observation, PriceRow, calendar_positions, rows_by_symbol


@dataclass(frozen=True)
class FactorDefinition:
    key: str
    name: str
    category: str
    version: str
    formula: str
    description: str
    required_columns: tuple[str, ...]
    default_lookback: int | None
    calculator: Callable[[list[PriceRow], int | None, dict[date, int], bool], list[Observation]]

    def public_dict(self) -> dict:
        return {
            "id": self.key,
            "name": self.name,
            "category": self.category,
            "version": self.version,
            "formula": self.formula,
            "description": self.description,
            "required_columns": list(self.required_columns),
            "default_lookback": self.default_lookback,
            "status": "available",
        }


def _windows(values, history, positions, include_unlabeled):
    """Keep t signals for cross-sectional transforms even if the t+1 label is absent."""
    for index in range(history, len(values)):
        pos = positions[values[index].trade_date]
        if pos - positions[values[index - history].trade_date] != history:
            continue
        following = values[index + 1] if index + 1 < len(values) else None
        if following and positions[following.trade_date] != pos + 1:
            following = None
        if following or include_unlabeled:
            yield index, following


def _observation(row: PriceRow, next_row: PriceRow | None, factor: float) -> Observation:
    return Observation(
        trade_date=row.trade_date,
        symbol=row.symbol,
        factor=factor,
        forward_return=next_row.close / row.close - 1.0 if next_row else float("nan"),
    )


def _momentum(rows: list[PriceRow], lookback: int | None, positions: dict[date, int], include_unlabeled=False) -> list[Observation]:
    period = lookback or 20
    output: list[Observation] = []
    for values in rows_by_symbol(rows).values():
        for index, following in _windows(values, period, positions, include_unlabeled):
            output.append(_observation(values[index], following, values[index].close / values[index - period].close - 1.0))
    return output


def _reversal(rows: list[PriceRow], lookback: int | None, positions: dict[date, int], include_unlabeled=False) -> list[Observation]:
    return [
        Observation(item.trade_date, item.symbol, -item.factor, item.forward_return)
        for item in _momentum(rows, lookback or 5, positions, include_unlabeled)
    ]


def _volatility(rows: list[PriceRow], lookback: int | None, positions: dict[date, int], include_unlabeled=False) -> list[Observation]:
    period = lookback or 20
    output: list[Observation] = []
    for values in rows_by_symbol(rows).values():
        for index, following in _windows(values, period, positions, include_unlabeled):
            daily_returns = [values[pos].close / values[pos - 1].close - 1.0 for pos in range(index - period + 1, index + 1)]
            output.append(_observation(values[index], following, pstdev(daily_returns)))
    return output


def _rolling_field(rows: list[PriceRow], lookback: int | None, field: str, positions: dict[date, int], include_unlabeled=False) -> list[Observation]:
    period = lookback or 20
    output: list[Observation] = []
    found = False
    for values in rows_by_symbol(rows).values():
        for index, following in _windows(values, period - 1, positions, include_unlabeled):
            window = [getattr(values[pos], field) for pos in range(index - period + 1, index + 1)]
            if any(value is None for value in window):
                continue
            found = True
            output.append(_observation(values[index], following, fmean(window)))
    if not found:
        raise ValueError(f"dataset does not contain enough non-empty {field} values")
    return output


def _point_field(rows: list[PriceRow], _: int | None, field: str, positions: dict[date, int], include_unlabeled=False) -> list[Observation]:
    output: list[Observation] = []
    found = False
    for values in rows_by_symbol(rows).values():
        for index, following in _windows(values, 0, positions, include_unlabeled):
            value = getattr(values[index], field)
            if value is None:
                continue
            found = True
            output.append(_observation(values[index], following, value))
    if not found:
        raise ValueError(f"dataset does not contain non-empty {field} values")
    return output


FACTOR_REGISTRY = {
    item.key: item
    for item in (
        FactorDefinition("momentum_20d", "20日动量", "price", "1.0.0", "close(t) / close(t-N) - 1", "衡量过去一段时间的累计涨跌幅。", ("close",), 20, _momentum),
        FactorDefinition("reversal_5d", "5日反转", "price", "1.0.0", "-(close(t) / close(t-N) - 1)", "用短期收益的相反数衡量价格反转。", ("close",), 5, _reversal),
        FactorDefinition("volatility_20d", "20日波动率", "risk", "1.0.0", "std(daily_return, N)", "衡量窗口内日收益率的总体标准差。", ("close",), 20, _volatility),
        FactorDefinition("turnover_20d", "20日平均换手率", "liquidity", "1.0.0", "mean(turnover_rate, N)", "衡量股票在窗口内的平均换手水平。", ("close", "turnover_rate"), 20, lambda rows, lookback, positions, missing=False: _rolling_field(rows, lookback, "turnover_rate", positions, missing)),
        FactorDefinition("market_cap", "总市值", "size", "1.0.0", "total_mv(t)", "使用当日总市值衡量公司规模。", ("close", "total_mv"), None, lambda rows, lookback, positions, missing=False: _point_field(rows, lookback, "total_mv", positions, missing)),
        FactorDefinition("pb", "市净率 PB", "valuation", "1.0.0", "pb(t)", "每股价格与每股净资产之比。", ("close", "pb"), None, lambda rows, lookback, positions, missing=False: _point_field(rows, lookback, "pb", positions, missing)),
        FactorDefinition("roe", "净资产收益率 ROE", "quality", "1.0.0", "roe(t)", "截至信号日已公开的净资产收益率（%）。", ("close", "roe"), None, lambda rows, lookback, positions, missing=False: _point_field(rows, lookback, "roe", positions, missing)),
        FactorDefinition("netprofit_yoy", "归母净利润同比增长率", "growth", "1.0.0", "netprofit_yoy(t)", "截至信号日已公开的归母净利润同比增速（%）。", ("close", "netprofit_yoy"), None, lambda rows, lookback, positions, missing=False: _point_field(rows, lookback, "netprofit_yoy", positions, missing)),
        FactorDefinition("pe", "市盈率", "valuation", "1.0.0", "pe(t)", "CSV 使用给定 PE，历史财报包使用静态市盈率。", ("close", "pe"), None, lambda rows, lookback, positions, missing=False: _point_field(rows, lookback, "pe", positions, missing)),
    )
}


def get_factor(key: str) -> FactorDefinition:
    try:
        return FACTOR_REGISTRY[key]
    except KeyError as exc:
        raise ValueError(f"unsupported factor: {key}") from exc


def calculate_factor(
    key: str, rows: list[PriceRow], lookback: int | None = None,
    *, market_positions: dict[date, int] | None = None, include_unlabeled: bool = False,
) -> list[Observation]:
    definition = get_factor(key)
    if lookback is not None and not 2 <= lookback <= 120:
        raise ValueError("lookback must be between 2 and 120")
    positions = market_positions if market_positions is not None else calendar_positions(rows)
    observations = definition.calculator(rows, lookback or definition.default_lookback, positions, include_unlabeled)
    if not observations:
        raise ValueError("dataset does not have enough history for this factor")
    return observations
