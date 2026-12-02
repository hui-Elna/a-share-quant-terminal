"""板块四相位轮动（P2）
========================
把行业板块按窗口前后半段收益切成四个相位，并给出横截面离散度：

    ret_20d    = close_t / close_t-window - 1
    excess_20d = ret_20d - benchmark_ret_20d
    first_half = close_mid / close_start - 1
    second_half= close_end / close_mid - 1

相位（前/后半段收益分别与横截面中位数比较）：
    强势延续：前高后高
    强势反转：前高后低
    弱势反弹：前低后高
    弱势延续：前低后低

离散度（行业 20 日收益的横截面标准差）：
    σ < 3pp          → 普涨普跌
    3pp ≤ σ < 6pp    → 结构化行情
    σ ≥ 6pp          → 快速轮动/剧烈分化

只读本地板块日线、指数日线与板块估值快照；不预测涨跌。

方法来源（仅参考公开方法论，未复制源码）：
  - eason2026/market-style-sector-profiler（无许可证）：行业四相位、横截面离散度、
    前/后半段动量延续/反转思路；
  - 本项目按本地同花顺行业板块口径独立重写。
"""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import numpy as np
import pandas as pd

SIGMA_BALANCED = 3.0
SIGMA_ACTIVE = 6.0

PHASE_STRONG_CONTINUE = "强势延续"
PHASE_STRONG_REVERSE = "强势反转"
PHASE_WEAK_REBOUND = "弱势反弹"
PHASE_WEAK_CONTINUE = "弱势延续"

PHASES = (
    PHASE_STRONG_CONTINUE,
    PHASE_STRONG_REVERSE,
    PHASE_WEAK_REBOUND,
    PHASE_WEAK_CONTINUE,
)

DISCLAIMER = "板块相位只描述相对强弱与轮动位置，不构成投资建议，不预测涨跌。"

CAVEATS = [
    "相位由窗口前后半段收益的横截面中位数切分，只描述相对位置。",
    "行业收益按板块指数收盘价计算，不代表成分股个股收益。",
    "PE/PB/股息率分位为 250 个交易日窗口，样本不足显示为空。",
    "拥挤度只由情绪、成交额占比、换手率与 20 日涨幅加权，不含估值。",
]


def _round(value: Any, digits: int = 2) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(number):
        return None
    return round(number, digits)


def classify_pace(sigma: float | None) -> str:
    if sigma is None or not np.isfinite(sigma):
        return "样本不足"
    if sigma < SIGMA_BALANCED:
        return "普涨普跌"
    if sigma < SIGMA_ACTIVE:
        return "结构化行情"
    return "快速轮动/剧烈分化"


def classify_phase(
    first_half: float,
    second_half: float,
    median_first: float,
    median_second: float,
) -> str:
    strong_first = first_half >= median_first
    strong_second = second_half >= median_second
    if strong_first and strong_second:
        return PHASE_STRONG_CONTINUE
    if strong_first and not strong_second:
        return PHASE_STRONG_REVERSE
    if not strong_first and strong_second:
        return PHASE_WEAK_REBOUND
    return PHASE_WEAK_CONTINUE


def _latest_by_code(rows: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for row in rows:
        code = str(row.get("sector_code") or "")
        if not code:
            continue
        current = latest.get(code)
        if current is None:
            latest[code] = row
            continue
        current_date = current.get("trade_date")
        row_date = row.get("trade_date")
        if row_date is not None and (current_date is None or row_date >= current_date):
            latest[code] = row
    return latest


def compute_sector_rotation(
    sector_rows: Iterable[dict[str, Any]],
    benchmark_rows: Iterable[dict[str, Any]],
    valuation_rows: Iterable[dict[str, Any]] = (),
    score_rows: Iterable[dict[str, Any]] = (),
    *,
    window: int = 20,
    end_date: date | None = None,
) -> dict[str, Any]:
    """计算行业板块四相位。

    ``sector_rows``: ``[{sector_code, sector_name, trade_date, close}]``，只传行业。
    ``benchmark_rows``: ``[{trade_date, close}]``，默认沪深300。
    返回 API 可直接序列化的字典；数据不足时抛 ``ValueError``。
    """
    if window < 6:
        raise ValueError("window 至少为 6")

    frame = pd.DataFrame(list(sector_rows))
    if frame.empty:
        raise ValueError("板块轮动没有板块日线数据")
    frame["sector_code"] = frame["sector_code"].astype(str)
    frame["trade_date"] = pd.to_datetime(frame["trade_date"])
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    frame = frame.dropna(subset=["trade_date", "close"])
    if end_date is not None:
        frame = frame[frame["trade_date"].dt.date <= end_date]
    if frame.empty:
        raise ValueError("指定日期前没有板块日线数据")

    benchmark = pd.DataFrame(list(benchmark_rows))
    if benchmark.empty:
        raise ValueError("板块轮动没有基准日线数据")
    benchmark["trade_date"] = pd.to_datetime(benchmark["trade_date"])
    benchmark["close"] = pd.to_numeric(benchmark["close"], errors="coerce")
    benchmark = benchmark.dropna(subset=["trade_date", "close"])
    if end_date is not None:
        benchmark = benchmark[benchmark["trade_date"].dt.date <= end_date]
    if benchmark.empty:
        raise ValueError("指定日期前没有基准日线数据")
    benchmark_series = benchmark.set_index("trade_date")["close"].sort_index()

    pivot = frame.pivot_table(
        index="trade_date", columns="sector_code", values="close", aggfunc="last"
    ).sort_index()
    common_dates = pivot.index.intersection(benchmark_series.index)
    if common_dates.empty:
        raise ValueError("板块与基准没有共同交易日")
    pivot = pivot.loc[common_dates]
    benchmark_series = benchmark_series.loc[common_dates]
    price_as_of = common_dates[-1].date()

    names: dict[str, str] = {}
    for code, group in frame.groupby("sector_code"):
        names[str(code)] = str(group["sector_name"].iloc[-1])

    min_points = window + 1
    items: list[dict[str, Any]] = []
    missing: list[dict[str, str]] = []
    for code in sorted(pivot.columns):
        pair = pivot[code].dropna()
        if pair.empty:
            missing.append({"code": code, "name": names.get(code, code), "reason": "没有有效收盘价"})
            continue
        pair = pair.tail(min_points)
        if len(pair) < min_points:
            missing.append({
                "code": code,
                "name": names.get(code, code),
                "reason": f"共同交易日不足（{len(pair)} < {min_points}）",
            })
            continue
        bench = benchmark_series.reindex(pair.index).dropna()
        if len(bench) < min_points:
            missing.append({
                "code": code,
                "name": names.get(code, code),
                "reason": "基准共同交易日不足",
            })
            continue
        closes = pair.to_numpy(dtype=float)
        benchmarks = bench.to_numpy(dtype=float)
        ret_20d = (closes[-1] / closes[0] - 1) * 100
        bench_ret = (benchmarks[-1] / benchmarks[0] - 1) * 100
        mid = len(closes) // 2
        first_half = (closes[mid] / closes[0] - 1) * 100
        second_half = (closes[-1] / closes[mid] - 1) * 100
        ret_5d = (closes[-1] / closes[-6] - 1) * 100 if len(closes) >= 6 else None
        items.append({
            "code": code,
            "name": names.get(code, code),
            "ret_5d": _round(ret_5d),
            "ret_20d": _round(ret_20d),
            "excess_20d": _round(ret_20d - bench_ret),
            "first_half": first_half,
            "second_half": second_half,
        })

    if not items:
        raise ValueError("板块轮动没有可用的行业序列")

    median_first = float(np.median([item["first_half"] for item in items]))
    median_second = float(np.median([item["second_half"] for item in items]))
    valuations = _latest_by_code(valuation_rows)
    scores = _latest_by_code(score_rows)

    for item in items:
        item["phase"] = classify_phase(
            item["first_half"], item["second_half"], median_first, median_second
        )
        item["first_half"] = _round(item["first_half"])
        item["second_half"] = _round(item["second_half"])
        valuation = valuations.get(item["code"]) or {}
        score = scores.get(item["code"]) or {}
        item.update({
            "pe_percentile": valuation.get("pe_percentile"),
            "pb_percentile": valuation.get("pb_percentile"),
            "dv_percentile": valuation.get("dv_percentile"),
            "crowding_score": valuation.get("crowding_score"),
            "crowding_level": valuation.get("crowding_level") or "样本不足",
            "composite_score": score.get("composite_score"),
        })

    items.sort(
        key=lambda item: item["excess_20d"] if item["excess_20d"] is not None else -1e9,
        reverse=True,
    )
    sigma = float(np.std([item["ret_20d"] for item in items if item["ret_20d"] is not None], ddof=0))
    phase_counts = {phase: 0 for phase in PHASES}
    for item in items:
        phase_counts[item["phase"]] += 1

    return {
        "as_of": price_as_of.isoformat(),
        "window": window,
        "dispersion": _round(sigma),
        "pace": classify_pace(sigma),
        "phase_counts": phase_counts,
        "median_first_half": _round(median_first),
        "median_second_half": _round(median_second),
        "items": items,
        "missing": missing,
        "caveats": CAVEATS,
        "disclaimer": DISCLAIMER,
        "meta": {
            "benchmark": "sh000300",
            "benchmark_name": "沪深300",
            "sector_type": "industry",
            "item_count": len(items),
        },
    }


__all__ = [
    "SIGMA_BALANCED",
    "SIGMA_ACTIVE",
    "PHASES",
    "classify_pace",
    "classify_phase",
    "compute_sector_rotation",
    "DISCLAIMER",
    "CAVEATS",
]
