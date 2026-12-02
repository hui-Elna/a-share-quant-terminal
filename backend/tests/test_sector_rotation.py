"""板块四相位轮动测试（P2）"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

pd = pytest.importorskip("pandas")

from app.engine.sector_rotation import (  # noqa: E402
    PHASE_STRONG_CONTINUE,
    PHASE_STRONG_REVERSE,
    PHASE_WEAK_CONTINUE,
    PHASE_WEAK_REBOUND,
    classify_pace,
    classify_phase,
    compute_sector_rotation,
)

DAYS = 21
START = date(2026, 1, 1)


def _path(start: float, mid: float, end: float, days: int) -> list[float]:
    values: list[float] = []
    for index in range(days):
        if index <= days // 2:
            ratio = index / (days // 2)
            values.append(start + (mid - start) * ratio)
        else:
            ratio = (index - days // 2) / (days - days // 2)
            values.append(mid + (end - mid) * ratio)
    return values


def _rows() -> tuple[list[dict], list[dict]]:
    specs = {
        "BK001": ("强势延续", _path(100, 110, 121, DAYS)),
        "BK002": ("强势反转", _path(100, 110, 104.5, DAYS)),
        "BK003": ("弱势反弹", _path(100, 95, 104.5, DAYS)),
        "BK004": ("弱势延续", _path(100, 95, 90.25, DAYS)),
    }
    sector_rows: list[dict] = []
    benchmark_rows: list[dict] = []
    for offset in range(DAYS):
        trade_date = START + timedelta(days=offset)
        benchmark_rows.append({"trade_date": trade_date, "close": 3000.0})
        for code, (name, path) in specs.items():
            sector_rows.append({
                "sector_code": code,
                "sector_name": name,
                "trade_date": trade_date,
                "close": round(path[offset], 4),
            })
    return sector_rows, benchmark_rows


def test_classify_phase() -> None:
    assert classify_phase(10, 10, 0, 0) == PHASE_STRONG_CONTINUE
    assert classify_phase(10, -5, 0, 0) == PHASE_STRONG_REVERSE
    assert classify_phase(-5, 10, 0, 0) == PHASE_WEAK_REBOUND
    assert classify_phase(-5, -5, 0, 0) == PHASE_WEAK_CONTINUE


def test_classify_pace() -> None:
    assert classify_pace(1.0) == "普涨普跌"
    assert classify_pace(4.0) == "结构化行情"
    assert classify_pace(7.0) == "快速轮动/剧烈分化"
    assert classify_pace(None) == "样本不足"


def test_compute_sector_rotation_contract() -> None:
    sector_rows, benchmark_rows = _rows()
    valuation_rows = [
        {"sector_code": "BK001", "trade_date": START + timedelta(days=DAYS - 1),
         "pe_percentile": 80, "pb_percentile": 70, "dv_percentile": 20,
         "crowding_score": 75, "crowding_level": "偏热"},
        {"sector_code": "BK002", "trade_date": START + timedelta(days=DAYS - 1),
         "pe_percentile": 60, "pb_percentile": 50, "dv_percentile": 40,
         "crowding_score": 50, "crowding_level": "正常"},
    ]
    score_rows = [
        {"sector_code": "BK001", "trade_date": START + timedelta(days=DAYS - 1),
         "composite_score": 8.2},
    ]
    result = compute_sector_rotation(
        sector_rows,
        benchmark_rows,
        valuation_rows,
        score_rows,
        window=20,
        end_date=START + timedelta(days=DAYS - 1),
    )

    assert result["as_of"] == (START + timedelta(days=DAYS - 1)).isoformat()
    assert result["window"] == 20
    assert result["dispersion"] is not None
    assert result["pace"] in {"普涨普跌", "结构化行情", "快速轮动/剧烈分化"}
    assert len(result["items"]) == 4
    assert result["missing"] == []

    phases = {item["code"]: item["phase"] for item in result["items"]}
    assert phases["BK001"] == PHASE_STRONG_CONTINUE
    assert phases["BK002"] == PHASE_STRONG_REVERSE
    assert phases["BK003"] == PHASE_WEAK_REBOUND
    assert phases["BK004"] == PHASE_WEAK_CONTINUE

    excess = [item["excess_20d"] for item in result["items"]]
    assert excess == sorted(excess, reverse=True)

    first = result["items"][0]
    assert first["code"] == "BK001"
    assert first["composite_score"] == 8.2
    assert first["pe_percentile"] == 80
    assert first["crowding_level"] == "偏热"


def test_compute_sector_rotation_missing_short_history() -> None:
    sector_rows, benchmark_rows = _rows()
    short_rows = [row for row in sector_rows if row["sector_code"] != "BK004"]
    short_rows.extend(
        {
            "sector_code": "BK005",
            "sector_name": "短历史",
            "trade_date": START + timedelta(days=index),
            "close": 100.0 + index,
        }
        for index in range(5)
    )
    result = compute_sector_rotation(
        short_rows, benchmark_rows, window=20,
        end_date=START + timedelta(days=DAYS - 1),
    )
    missing_codes = {item["code"] for item in result["missing"]}
    assert "BK005" in missing_codes
    assert all(item["code"] != "BK005" for item in result["items"])


def test_compute_sector_rotation_rejects_empty() -> None:
    with pytest.raises(ValueError, match="没有板块日线"):
        compute_sector_rotation([], [], window=20)


def test_sector_rotation_route_registered() -> None:
    from app.main import app

    paths = {route.path for route in app.routes}
    assert "/api/v1/market/rotation/sectors" in paths
