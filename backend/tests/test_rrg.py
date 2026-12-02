"""RRG 计算与路由测试（P1）"""
from __future__ import annotations

import math
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

pd = pytest.importorskip("pandas")

from app.engine.rrg import (  # noqa: E402
    RRG_INDEX_MAP,
    compute_rrg,
    quadrant_of,
)


def _rows(days: int = 160, missing: str | None = None) -> list[dict]:
    codes = list(RRG_INDEX_MAP) + ["sh000300"]
    rows: list[dict] = []
    start = date(2026, 1, 1)
    for index in range(days):
        trade_date = start + timedelta(days=index)
        benchmark = 3000.0 * (1.0005 ** index)
        for offset, code in enumerate(codes):
            if code == missing:
                continue
            if code == "sh000300":
                close = benchmark
            else:
                phase = offset * 0.7
                relative = (1 + 0.001 * offset) ** index * (
                    1 + 0.02 * math.sin(index / 12 + phase)
                )
                close = benchmark * relative
            rows.append({
                "index_code": code,
                "trade_date": trade_date,
                "close": round(close, 4),
                "src": "test",
            })
    return rows


def test_quadrant_of() -> None:
    assert quadrant_of(101, 101) == "leading"
    assert quadrant_of(99, 101) == "improving"
    assert quadrant_of(99, 99) == "lagging"
    assert quadrant_of(101, 99) == "weakening"
    assert quadrant_of(100, 100) == "leading"


def test_compute_rrg_contract() -> None:
    result = compute_rrg(_rows(), tail=8)

    assert result["version"] == 1
    assert result["benchmark"] == "sh000300"
    assert result["benchmark_name"] == "沪深300"
    assert result["window"] == 20
    assert result["step"] == 5
    assert result["tail"] == 8
    assert len(result["series"]) == len(RRG_INDEX_MAP)
    assert result["missing"] == []

    for item in result["series"]:
        assert item["code"] in RRG_INDEX_MAP
        assert item["name"] == RRG_INDEX_MAP[item["code"]]
        assert 0 < len(item["points"]) <= 8
        for point in item["points"]:
            assert point["quadrant"] in {"leading", "improving", "lagging", "weakening"}
            assert math.isfinite(point["x"])
            assert math.isfinite(point["y"])
        latest = item["latest"]
        assert latest["date"] == item["points"][-1]["date"]
        assert latest["quadrant"] in {"leading", "improving", "lagging", "weakening"}
        assert latest["excess_20d"] is not None

    assert result["readout"]
    assert result["caveats"]
    assert result["disclaimer"]


def test_compute_rrg_missing_series() -> None:
    result = compute_rrg(_rows(missing="sz399673"), tail=8)
    missing_codes = {item["code"] for item in result["missing"]}
    assert "sz399673" in missing_codes
    assert all(item["code"] != "sz399673" for item in result["series"])


def test_compute_rrg_rejects_unknown_benchmark() -> None:
    with pytest.raises(ValueError, match="不支持的 RRG 基准"):
        compute_rrg(_rows(), benchmark="sh000001")


def test_compute_rrg_rejects_short_history() -> None:
    with pytest.raises(ValueError, match="没有可用的指数序列"):
        compute_rrg(_rows(days=30), tail=8)


def test_compute_rrg_rejects_bad_window() -> None:
    with pytest.raises(ValueError, match="step 必须小于 window"):
        compute_rrg(_rows(), window=10, step=10, tail=8)


def test_rrg_route_registered() -> None:
    from app.main import app

    paths = {route.path for route in app.routes}
    assert "/api/v1/market/rotation/rrg" in paths
