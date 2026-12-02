"""市场宽度（P2）
==================
在现有「涨跌家数 / 温度计」之外，补齐大盘方向最常用的宽度指标：

- MA 宽度：站上 MA20 / MA60 / MA120 的个股占比；
- 突破宽度：当日涨跌幅 ≥ +4% / ≤ -4% 的家数，及 5 日/10 日突破比率；
- T2108：收盘价高于 40 日均线的个股占比（%）；
- ERP：盈利收益率 − 10Y 国债，及近 750 个交易日分位。

只读本地 fact_stock_daily / fact_feature_daily / fact_market_daily /
market_temperature_daily；缺失值返回 None，不补 0。

方法来源（仅参考公开方法论，未复制源码）：
  - bankrollhunter/market-breadth（MIT）：MA 宽度 / 破线拐头思路；
  - dcimring/stockbee-dashboard（无许可证）：4% 突破/跌破、5/10 日比率、T2108；
  - 本项目按 A 股股票池与本地表结构独立重写。
"""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import numpy as np
import pandas as pd

MIN_SAMPLE = 100
MIN_ERP_SAMPLES = 250
T2108_WINDOW = 40
ERP_WINDOW = 750

DISCLAIMER = "市场宽度只描述参与度与扩散程度，不构成投资建议，不预测涨跌。"

CAVEATS = [
    "MA 宽度只统计当日有收盘价、有效均线且未停牌的股票。",
    "4% 突破/跌破是固定阈值，A 股不同板块涨跌停幅度不同，需结合涨跌停家数一起看。",
    "T2108 为收盘价高于 40 日均线的个股占比，不是 200 日均线。",
    "ERP 分位窗口为最近 750 个交易日，样本不足 250 日时返回空。",
    "所有分位只使用 T 日及以前的数据，不引入未来数据。",
]


def _round(value: Any, digits: int = 4) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(number):
        return None
    return round(number, digits)


def compute_ma_ratios(
    rows: Iterable[dict[str, Any]],
    windows: tuple[int, ...] = (20, 60, 120),
) -> tuple[dict[str, float | None], int]:
    """输入 [{close, ma20, ma60, ma120, is_suspended}]，输出各窗口站上比例。"""
    ratios: dict[str, float | None] = {f"above_ma{window}": None for window in windows}
    samples: dict[int, list[tuple[float, float]]] = {window: [] for window in windows}
    for row in rows:
        if row.get("is_suspended"):
            continue
        close = _round(row.get("close"), 6)
        if close is None or close <= 0:
            continue
        for window in windows:
            ma = _round(row.get(f"ma{window}"), 6)
            if ma is None or ma <= 0:
                continue
            samples[window].append((close, ma))
    for window in windows:
        values = samples[window]
        if len(values) < MIN_SAMPLE:
            continue
        above = sum(1 for close, ma in values if close > ma)
        ratios[f"above_ma{window}"] = _round(above / len(values))
    sample_size = max((len(values) for values in samples.values()), default=0)
    return ratios, sample_size


def ma_ratios_from_counts(
    counts: dict[int, tuple[int | None, int | None]],
) -> tuple[dict[str, float | None], int]:
    """SQL 聚合后的 MA 宽度：{window: (above, valid)}。"""
    ratios: dict[str, float | None] = {}
    sample_size = 0
    for window, (above, valid) in counts.items():
        if above is None or valid is None or valid < MIN_SAMPLE:
            ratios[f"above_ma{window}"] = None
        else:
            ratios[f"above_ma{window}"] = _round(above / valid)
        sample_size = max(sample_size, valid or 0)
    return ratios, sample_size


def compute_breakout(
    rows: Iterable[dict[str, Any]],
    *,
    threshold: float = 4.0,
    short_days: int = 5,
    long_days: int = 10,
) -> dict[str, Any]:
    """输入 [{trade_date, pct_chg}]，按日聚合 4% 突破/跌破与 5/10 日比率。"""
    frame = pd.DataFrame(list(rows))
    if frame.empty:
        return {
            "up4": None, "down4": None, "ratio5": None, "ratio10": None,
        }
    frame["trade_date"] = pd.to_datetime(frame["trade_date"])
    frame["pct_chg"] = pd.to_numeric(frame["pct_chg"], errors="coerce")
    frame = frame.dropna(subset=["trade_date", "pct_chg"])
    if frame.empty:
        return {
            "up4": None, "down4": None, "ratio5": None, "ratio10": None,
        }
    grouped = frame.groupby("trade_date")["pct_chg"]
    up = grouped.apply(lambda values: int((values >= threshold).sum())).sort_index()
    down = grouped.apply(lambda values: int((values <= -threshold).sum())).sort_index()
    if up.empty:
        return {
            "up4": None, "down4": None, "ratio5": None, "ratio10": None,
        }

    def _ratio(days: int) -> float | None:
        up_sum = int(up.tail(days).sum())
        down_sum = int(down.tail(days).sum())
        if down_sum <= 0:
            return None
        return _round(up_sum / down_sum, 4)

    return {
        "up4": int(up.iloc[-1]),
        "down4": int(down.iloc[-1]),
        "ratio5": _ratio(short_days),
        "ratio10": _ratio(long_days),
    }


def compute_breakout_from_counts(
    rows: Iterable[dict[str, Any]],
    *,
    short_days: int = 5,
    long_days: int = 10,
) -> dict[str, Any]:
    """SQL 聚合后的 4% 突破/跌破：输入 [{trade_date, up4, down4}]。"""
    frame = pd.DataFrame(list(rows))
    if frame.empty:
        return {
            "up4": None, "down4": None, "ratio5": None, "ratio10": None,
        }
    frame["trade_date"] = pd.to_datetime(frame["trade_date"])
    frame = frame.sort_values("trade_date")
    up = frame["up4"].astype(int)
    down = frame["down4"].astype(int)

    def _ratio(days: int) -> float | None:
        down_sum = int(down.tail(days).sum())
        if down_sum <= 0:
            return None
        return _round(int(up.tail(days).sum()) / down_sum, 4)

    return {
        "up4": int(up.iloc[-1]),
        "down4": int(down.iloc[-1]),
        "ratio5": _ratio(short_days),
        "ratio10": _ratio(long_days),
    }


def compute_t2108(
    rows: Iterable[dict[str, Any]],
    *,
    window: int = T2108_WINDOW,
) -> float | None:
    """输入最近 41 个交易日的个股收盘价，输出高于 40 日均线的占比（%）。"""
    frame = pd.DataFrame(list(rows))
    if frame.empty:
        return None
    frame["trade_date"] = pd.to_datetime(frame["trade_date"])
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    frame = frame.dropna(subset=["trade_date", "close"])
    frame = frame[frame["close"] > 0]
    if frame.empty:
        return None
    frame = frame.sort_values(["code", "trade_date"])
    frame["ma"] = frame.groupby("code")["close"].transform(
        lambda values: values.rolling(window, min_periods=window).mean()
    )
    latest = frame.groupby("code").tail(1).dropna(subset=["ma"])
    if len(latest) < MIN_SAMPLE:
        return None
    above = int((latest["close"] > latest["ma"]).sum())
    return _round(above / len(latest) * 100, 2)


def t2108_from_counts(above: int | None, total: int | None) -> float | None:
    """SQL 聚合后的 T2108：above / total；样本不足返回 None。"""
    if above is None or total is None or total < MIN_SAMPLE:
        return None
    return _round(int(above) / int(total) * 100, 2)


def compute_erp_percentile(
    history: Iterable[float],
    current: float | None,
    *,
    window: int = ERP_WINDOW,
) -> float | None:
    values = [
        float(value) for value in history
        if value is not None and np.isfinite(float(value))
    ]
    if current is None:
        current = values[-1] if values else None
    if current is None or not np.isfinite(float(current)):
        return None
    sample = values[-window:]
    if len(sample) < MIN_ERP_SAMPLES:
        return None
    below = sum(1 for value in sample if value <= float(current))
    return _round(below / len(sample) * 100, 2)


def build_market_breadth(
    trade_date: date,
    *,
    ma_rows: Iterable[dict[str, Any]] = (),
    ma_counts: dict[int, tuple[int | None, int | None]] | None = None,
    breakout_rows: Iterable[dict[str, Any]] = (),
    breakout_counts: Iterable[dict[str, Any]] | None = None,
    t2108_rows: Iterable[dict[str, Any]] = (),
    t2108_above: int | None = None,
    t2108_total: int | None = None,
    market_row: dict[str, Any] | None,
    temperature_row: dict[str, Any] | None,
    erp_history: Iterable[float] = (),
    erp_window: int = ERP_WINDOW,
) -> dict[str, Any]:
    """组装市场宽度响应；缺失项返回 None，并在 quality_warnings 中说明。"""
    warnings: list[str] = []
    if ma_counts is not None:
        ratios, sample_size = ma_ratios_from_counts(ma_counts)
    else:
        ratios, sample_size = compute_ma_ratios(ma_rows)
    if breakout_counts is not None:
        breakout = compute_breakout_from_counts(breakout_counts)
    else:
        breakout = compute_breakout(breakout_rows)
    if t2108_above is not None and t2108_total is not None:
        t2108 = t2108_from_counts(t2108_above, t2108_total)
    else:
        t2108 = compute_t2108(t2108_rows)
    market = market_row or {}
    temperature = temperature_row or {}

    if sample_size < MIN_SAMPLE:
        warnings.append(f"MA 宽度有效样本不足（{sample_size} < {MIN_SAMPLE}）")
    if not market:
        warnings.append("市场因子快照缺失（fact_market_daily）")
    if not temperature:
        warnings.append("温度快照缺失（market_temperature_daily）")
    if t2108 is None:
        warnings.append("T2108 样本不足（需要至少 41 个交易日）")

    erp = _round(market.get("erp"), 4)
    erp_percentile = compute_erp_percentile(
        erp_history, erp, window=erp_window
    )
    if erp_percentile is None:
        warnings.append("ERP 分位样本不足（需要至少 250 个交易日）")

    above_ma20 = ratios.get("above_ma20")
    if above_ma20 is None and temperature.get("above_ma20_ratio") is not None:
        above_ma20 = _round(temperature.get("above_ma20_ratio"))

    return {
        "trade_date": trade_date.isoformat(),
        "above_ma20_ratio": above_ma20,
        "above_ma30_ratio": _round(market.get("above_ma30_ratio")),
        "above_ma60_ratio": ratios.get("above_ma60"),
        "above_ma120_ratio": ratios.get("above_ma120"),
        "new_high_60_ratio": _round(market.get("new_high_60_ratio")),
        "adv_dec_ratio": _round(market.get("adv_dec_ratio")),
        "up4": breakout["up4"],
        "down4": breakout["down4"],
        "ratio5": breakout["ratio5"],
        "ratio10": breakout["ratio10"],
        "t2108": t2108,
        "limit_up": temperature.get("limit_up_count"),
        "limit_down": temperature.get("limit_down_count"),
        "median_pct": _round(temperature.get("median_pct"), 3),
        "up_count": temperature.get("up_count"),
        "down_count": temperature.get("down_count"),
        "total_count": temperature.get("total_count"),
        "erp": erp,
        "erp_percentile_750d": erp_percentile,
        "cn_10y": _round(market.get("cn_10y"), 4),
        "bond_equity_gap": _round(market.get("bond_equity_gap"), 4),
        "sample_size": sample_size,
        "quality_warnings": warnings,
        "caveats": CAVEATS,
        "disclaimer": DISCLAIMER,
    }


__all__ = [
    "MIN_SAMPLE",
    "MIN_ERP_SAMPLES",
    "T2108_WINDOW",
    "ERP_WINDOW",
    "compute_ma_ratios",
    "ma_ratios_from_counts",
    "compute_breakout",
    "compute_breakout_from_counts",
    "compute_t2108",
    "t2108_from_counts",
    "compute_erp_percentile",
    "build_market_breadth",
    "DISCLAIMER",
    "CAVEATS",
]
