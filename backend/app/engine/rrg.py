"""RRG（Relative Rotation Graph）相对轮动（P1）
================================================
把 6 个风格/宽基指数相对沪深300 的强弱与动量投影到二维平面：

    RS   = close / benchmark_close
    RSR  = 100 + zscore(RS, window)
    ROC  = RSR / RSR.shift(step) - 1
    RSM  = 100 + zscore(ROC, window)

象限（以 100 为中枢）：
    x>=100 & y>=100 → leading   领先
    x<100  & y>=100 → improving 改善
    x<100  & y<100  → lagging   落后
    x>=100 & y<100  → weakening 走弱

只读本地指数日线；不访问外部数据源；不输出买卖建议。
口径版本固定在 ``RRG_VERSION``，不同版本不得混用。

方法来源（仅参考公开方法论，未复制任何源码）：
  - JdK Relative Rotation Graph（Julius de Kempenaer）公开方法；
  - deeleeramone/RRG-Dashboard（MIT）：Z-Score 标准化与长/短窗口思路；
  - An0n1mity/RRGPy（无许可证）：RS-Ratio / RS-Momentum 四象限定义。

本文件为本项目独立重写，参数与实现均按本项目数据口径固定。
"""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import numpy as np
import pandas as pd

RRG_VERSION = 1

#: RRG 标的池：风格指数 + 宽基。沪深300 仅作基准，不进入标的池。
RRG_INDEX_MAP: dict[str, str] = {
    "sz399673": "创业板50",
    "H30269": "红利低波50",
    "sz399006": "创业板指",
    "sh000922": "中证红利",
    "sh000905": "中证500",
    "sh000688": "科创50",
}

#: 允许的基准；默认沪深300。
RRG_BENCHMARK_MAP: dict[str, str] = {
    "sh000300": "沪深300",
    "sh000985": "中证全指",
}

DEFAULT_WINDOW = 20
DEFAULT_STEP = 5
DEFAULT_TAIL = 8

DISCLAIMER = "RRG 只描述相对强弱与动量的位置，不构成投资建议，不预测涨跌。"

CAVEATS = [
    "RRG 是相对强弱与动量的二维投影，不预测涨跌，也不代表绝对收益。",
    "RS-Ratio / RS-Momentum 以 100 为中枢；本接口固定 RRG_VERSION=1，不同实现口径不可混用。",
    "共同交易日不足或相对强弱波动为 0 的指数不输出点位，不做补值。",
    "只使用本地指数日线；指数代码与名称以 RRG_INDEX_MAP 为准。",
]


def _round(value: Any, digits: int = 2) -> float | None:
    if value is None or not np.isfinite(float(value)):
        return None
    return round(float(value), digits)


def quadrant_of(x: float, y: float) -> str:
    """按 100 中枢判定 RRG 象限。"""
    if x >= 100 and y >= 100:
        return "leading"
    if x < 100 and y >= 100:
        return "improving"
    if x < 100 and y < 100:
        return "lagging"
    return "weakening"


def _min_points(window: int, step: int, tail: int) -> int:
    """RSR 需要 window 点，RSM 再需要 window 点 ROC，外加尾巴。"""
    return window * 2 + step + tail


def compute_rrg(
    rows: Iterable[dict[str, Any]],
    *,
    benchmark: str = "sh000300",
    window: int = DEFAULT_WINDOW,
    step: int = DEFAULT_STEP,
    tail: int = DEFAULT_TAIL,
    end_date: date | None = None,
) -> dict[str, Any]:
    """计算 RRG 序列。

    ``rows``: ``[{index_code, trade_date, close, src?}]``，只接受 RRG 标的池 + 基准。
    返回可直接作为 API 响应的字典；数据不足时抛 ``ValueError``。
    """
    if benchmark not in RRG_BENCHMARK_MAP:
        raise ValueError(f"不支持的 RRG 基准：{benchmark}")
    if step >= window:
        raise ValueError("step 必须小于 window")

    frame = pd.DataFrame(list(rows))
    if frame.empty:
        raise ValueError("RRG 没有指数日线数据")
    frame["index_code"] = frame["index_code"].astype(str)
    frame["trade_date"] = pd.to_datetime(frame["trade_date"])
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    frame = frame.dropna(subset=["trade_date", "close"])
    allowed = set(RRG_INDEX_MAP) | {benchmark}
    frame = frame[frame["index_code"].isin(allowed)]
    if end_date is not None:
        frame = frame[frame["trade_date"].dt.date <= end_date]
    if frame.empty:
        raise ValueError("RRG 在指定日期前没有数据")

    pivot = frame.pivot_table(
        index="trade_date", columns="index_code", values="close", aggfunc="last"
    ).sort_index()
    if benchmark not in pivot.columns:
        raise ValueError(f"RRG 基准 {benchmark} 没有日线数据")
    benchmark_prices = pivot[benchmark].dropna()
    if benchmark_prices.empty:
        raise ValueError(f"RRG 基准 {benchmark} 没有有效收盘价")
    price_as_of = benchmark_prices.index[-1].date()
    pivot = pivot.loc[pivot.index.date <= price_as_of]

    min_points = _min_points(window, step, tail)
    series: list[dict[str, Any]] = []
    missing: list[dict[str, str]] = []

    for code, name in RRG_INDEX_MAP.items():
        if code not in pivot.columns:
            missing.append({"code": code, "name": name, "reason": "没有指数日线"})
            continue
        pair = pivot[[code, benchmark]].dropna()
        if len(pair) < min_points:
            missing.append({
                "code": code,
                "name": name,
                "reason": f"共同交易日不足（{len(pair)} < {min_points}）",
            })
            continue

        relative = pair[code] / pair[benchmark]
        rolling = relative.rolling(window)
        rsr = 100 + (relative - rolling.mean()) / rolling.std(ddof=0)
        roc = rsr / rsr.shift(step) - 1
        rolling_roc = roc.rolling(window)
        rsm = 100 + (roc - rolling_roc.mean()) / rolling_roc.std(ddof=0)

        points_frame = pd.DataFrame({"x": rsr, "y": rsm})
        points_frame = points_frame.replace([np.inf, -np.inf], np.nan).dropna()
        if points_frame.empty:
            missing.append({
                "code": code,
                "name": name,
                "reason": "RRG 序列为空（历史不足或相对强弱无波动）",
            })
            continue

        points = points_frame.tail(tail)
        point_rows = [
            {
                "date": stamp.date().isoformat(),
                "x": _round(row["x"]),
                "y": _round(row["y"]),
                "quadrant": quadrant_of(float(row["x"]), float(row["y"])),
            }
            for stamp, row in points.iterrows()
        ]
        latest = point_rows[-1]
        excess_20d = None
        if len(relative) > window:
            base = float(relative.iloc[-1 - window])
            if np.isfinite(base) and base != 0:
                excess_20d = _round((float(relative.iloc[-1]) / base - 1) * 100, 2)

        series.append({
            "code": code,
            "name": name,
            "points": point_rows,
            "latest": {**latest, "excess_20d": excess_20d},
        })

    if not series:
        raise ValueError("RRG 没有可用的指数序列：请先回补风格与宽基指数日线")

    leading = [item["name"] for item in series if item["latest"]["quadrant"] == "leading"]
    lagging = [item["name"] for item in series if item["latest"]["quadrant"] == "lagging"]
    if leading and lagging:
        readout = (
            f"风格上，{'、'.join(leading)} 位于 Leading 象限；"
            f"{'、'.join(lagging)} 位于 Lagging 象限。"
        )
    elif leading:
        readout = f"风格上，{'、'.join(leading)} 位于 Leading 象限；暂无明显落后指数。"
    elif lagging:
        readout = f"风格上，{'、'.join(lagging)} 位于 Lagging 象限；暂无明显领先指数。"
    else:
        readout = "当前没有指数位于 Leading 或 Lagging 象限，轮动方向不明确。"

    names = {code: name for code, name in RRG_INDEX_MAP.items()}
    sources: dict[str, list[str]] = {}
    if "src" in frame.columns:
        for code, group in frame.groupby("index_code"):
            values = sorted({str(value) for value in group["src"].dropna()})
            if values:
                sources[str(code)] = values

    return {
        "version": RRG_VERSION,
        "as_of": price_as_of.isoformat(),
        "benchmark": benchmark,
        "benchmark_name": RRG_BENCHMARK_MAP[benchmark],
        "window": window,
        "step": step,
        "tail": tail,
        "series": series,
        "missing": missing,
        "readout": readout,
        "caveats": CAVEATS,
        "disclaimer": DISCLAIMER,
        "meta": {
            "index_names": names,
            "sources": sources,
            "price_range": {
                "start": pivot.index[0].date().isoformat(),
                "end": price_as_of.isoformat(),
            },
        },
    }


__all__ = [
    "RRG_VERSION",
    "RRG_INDEX_MAP",
    "RRG_BENCHMARK_MAP",
    "DEFAULT_WINDOW",
    "DEFAULT_STEP",
    "DEFAULT_TAIL",
    "quadrant_of",
    "compute_rrg",
    "DISCLAIMER",
    "CAVEATS",
]
