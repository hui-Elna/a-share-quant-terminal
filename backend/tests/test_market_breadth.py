"""市场宽度测试（P2）"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

pd = pytest.importorskip("pandas")

from app.engine.market_breadth import (  # noqa: E402
    build_market_breadth,
    compute_breakout,
    compute_breakout_from_counts,
    compute_erp_percentile,
    compute_ma_ratios,
    compute_t2108,
    ma_ratios_from_counts,
)

START = date(2026, 1, 1)


def test_compute_ma_ratios() -> None:
    rows = [
        {"close": 110, "ma20": 100, "ma60": 105, "ma120": 108, "is_suspended": False}
        for _ in range(100)
    ]
    rows += [
        {"close": 90, "ma20": 95, "ma60": 95, "ma120": 95, "is_suspended": False}
        for _ in range(100)
    ]
    ratios, sample = compute_ma_ratios(rows)
    assert sample == 200
    assert ratios["above_ma20"] == 0.5
    assert ratios["above_ma60"] == 0.5
    assert ratios["above_ma120"] == 0.5


def test_compute_ma_ratios_insufficient() -> None:
    rows = [
        {"close": 110, "ma20": 100, "ma60": 100, "ma120": 100, "is_suspended": False}
        for _ in range(10)
    ]
    ratios, sample = compute_ma_ratios(rows)
    assert sample == 10
    assert all(value is None for value in ratios.values())


def test_ma_ratios_from_counts() -> None:
    ratios, sample = ma_ratios_from_counts({
        20: (60, 120),
        60: (40, 120),
        120: (0, 0),
    })
    assert sample == 120
    assert ratios["above_ma20"] == 0.5
    assert ratios["above_ma60"] == 0.3333
    assert ratios["above_ma120"] is None


def test_compute_breakout() -> None:
    rows = []
    for offset in range(10):
        trade_date = START + timedelta(days=offset)
        # 每天 10 个 +4% 突破、5 个 -4% 跌破
        rows.extend({"trade_date": trade_date, "pct_chg": 4.5} for _ in range(10))
        rows.extend({"trade_date": trade_date, "pct_chg": -4.5} for _ in range(5))
    result = compute_breakout(rows)
    assert result["up4"] == 10
    assert result["down4"] == 5
    assert result["ratio5"] == 2.0
    assert result["ratio10"] == 2.0


def test_compute_breakout_no_denominator() -> None:
    rows = [{"trade_date": START, "pct_chg": 5.0} for _ in range(10)]
    result = compute_breakout(rows)
    assert result["up4"] == 10
    assert result["down4"] == 0
    assert result["ratio5"] is None
    assert result["ratio10"] is None


def test_compute_breakout_from_counts() -> None:
    rows = [
        {"trade_date": START + timedelta(days=index), "up4": 10, "down4": 5}
        for index in range(10)
    ]
    result = compute_breakout_from_counts(rows)
    assert result["up4"] == 10
    assert result["down4"] == 5
    assert result["ratio5"] == 2.0
    assert result["ratio10"] == 2.0


def test_compute_t2108() -> None:
    rows = []
    for code_index in range(120):
        code = f"{code_index:06d}"
        above = code_index < 60
        for offset in range(41):
            close = 110.0 if (above and offset == 40) else 90.0 if offset == 40 else 100.0
            rows.append({
                "code": code,
                "trade_date": START + timedelta(days=offset),
                "close": close,
                "is_suspended": False,
            })
    result = compute_t2108(rows)
    assert result == 50.0


def test_compute_erp_percentile() -> None:
    history = list(range(1, 301))
    percentile = compute_erp_percentile(history, 150, window=300)
    assert percentile == pytest.approx(50.0, abs=0.5)
    assert compute_erp_percentile(history[:100], 50, window=300) is None


def test_build_market_breadth_partial() -> None:
    ma_rows = [
        {"close": 110, "ma20": 100, "ma60": 100, "ma120": 100, "is_suspended": False}
        for _ in range(120)
    ]
    payload = build_market_breadth(
        START,
        ma_rows=ma_rows,
        breakout_rows=[],
        t2108_rows=[],
        market_row={
            "above_ma30_ratio": 0.7, "new_high_60_ratio": 0.1,
            "adv_dec_ratio": 1.2, "erp": 3.5, "cn_10y": 2.0,
            "bond_equity_gap": 1.5,
        },
        temperature_row={
            "above_ma20_ratio": 0.6, "limit_up_count": 30, "limit_down_count": 5,
            "median_pct": 0.4, "up_count": 3000, "down_count": 2000, "total_count": 5000,
        },
        erp_history=[3.0, 3.2, 3.5],
    )
    assert payload["trade_date"] == START.isoformat()
    assert payload["above_ma20_ratio"] == 1.0
    assert payload["above_ma60_ratio"] == 1.0
    assert payload["limit_up"] == 30
    assert payload["erp"] == 3.5
    assert payload["erp_percentile_750d"] is None
    assert payload["quality_warnings"]


def test_market_breadth_route_registered() -> None:
    from app.main import app

    paths = {route.path for route in app.routes}
    assert "/api/v1/market/breadth" in paths
