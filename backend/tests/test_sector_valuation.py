"""板块估值/拥挤度纯函数测试（不依赖数据库）。"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.compass.sector_valuation import (
    _cross_percentile,
    _crowding_level,
    _crowding_score,
    _median,
    _percentile_rank,
    _quantile,
    _return_20,
    aggregate_sector_valuation,
)


def stock(
    *,
    close: float | None = 10.0,
    pe: float | None = 20.0,
    pb: float | None = 2.0,
    dv: float | None = 1.0,
    suspended: bool = False,
) -> dict:
    return {
        "close": close,
        "pe_ttm": pe,
        "pb": pb,
        "dv_ttm": dv,
        "is_suspended": suspended,
    }


def test_median_and_quantile() -> None:
    assert _median([]) is None
    assert _median([3, 1, 2]) == 2
    assert _median([4, 1, 3, 2]) == 2.5
    assert _quantile([1, 2, 3, 4, 5], 0.25) == 2
    assert _quantile([1, 2, 3, 4, 5], 0.75) == 4


def test_aggregate_excludes_negative_pe_and_non_positive_pb() -> None:
    rows = [
        stock(pe=10, pb=1, dv=0),
        stock(pe=20, pb=2, dv=1),
        stock(pe=30, pb=3, dv=2),
        stock(pe=40, pb=4, dv=3),
        stock(pe=50, pb=5, dv=0),
        stock(pe=-10, pb=-1, dv=None),
    ]
    result = aggregate_sector_valuation(rows)
    assert result["member_count"] == 6
    assert result["valid_pe_count"] == 5
    assert result["pe_not_null_count"] == 6
    assert result["pe_median"] == 30
    assert result["pe_p25"] == 20
    assert result["pe_p75"] == 40
    assert result["valid_pb_count"] == 5
    assert result["pb_median"] == 3
    assert result["dv_median"] == 1
    assert result["loss_ratio"] == pytest.approx(1 / 6)


def test_aggregate_loss_ratio_counts_zero_pe() -> None:
    rows = [
        stock(pe=0, pb=1, dv=0),
        stock(pe=-1, pb=1, dv=0),
        stock(pe=10, pb=1, dv=0),
        stock(pe=20, pb=1, dv=0),
        stock(pe=30, pb=1, dv=0),
        stock(pe=None, pb=1, dv=0),
    ]
    result = aggregate_sector_valuation(rows)
    # 分母是 pe_not_null_count=5，亏损 2 只（0 与 -1）
    assert result["pe_not_null_count"] == 5
    assert result["loss_ratio"] == pytest.approx(2 / 5)


def test_aggregate_insufficient_samples_returns_null() -> None:
    rows = [stock(pe=10), stock(pe=20), stock(pe=30), stock(pe=40)]
    result = aggregate_sector_valuation(rows)
    assert result["valid_pe_count"] == 4
    assert result["pe_median"] is None
    assert result["pe_p25"] is None
    assert result["pe_p75"] is None


def test_aggregate_excludes_suspended_and_zero_close() -> None:
    rows = [
        stock(close=0, pe=10),
        stock(suspended=True, pe=20),
        stock(close=10, pe=30),
        stock(close=10, pe=40),
        stock(close=10, pe=50),
        stock(close=10, pe=60),
        stock(close=10, pe=70),
    ]
    result = aggregate_sector_valuation(rows)
    assert result["member_count"] == 5
    assert result["valid_pe_count"] == 5
    assert result["pe_median"] == 50


def test_aggregate_dividend_includes_zero_and_ignores_negative() -> None:
    rows = [
        stock(dv=0), stock(dv=0), stock(dv=2), stock(dv=4),
        stock(dv=-1), stock(dv=None),
    ]
    result = aggregate_sector_valuation(rows)
    assert result["dv_median"] == 1


def test_percentile_rank_min_samples_and_null() -> None:
    values = [float(value) for value in range(100)]
    assert _percentile_rank(values, 95.0) == 96
    assert _percentile_rank(values[:59], 50.0) is None
    assert _percentile_rank(values, None) is None


def test_cross_percentile() -> None:
    assert _cross_percentile([10, 20, 30, 40, 50], 30) == 60
    assert _cross_percentile([10, 20, 30, 40], 30) is None
    assert _cross_percentile([10, 20, 30, 40, 50], None) is None


def test_crowding_score_renormalizes_and_handles_insufficient() -> None:
    assert _crowding_score({
        "sentiment": (90, 0.30),
        "amount": (80, 0.30),
        "turnover": (70, 0.20),
        "ret20": (60, 0.20),
    }) == 77
    assert _crowding_score({
        "sentiment": (90, 0.30),
        "amount": (80, 0.30),
        "turnover": (None, 0.20),
        "ret20": (None, 0.20),
    }) == 85
    assert _crowding_score({
        "sentiment": (90, 0.30),
        "amount": (None, 0.30),
        "turnover": (None, 0.20),
        "ret20": (None, 0.20),
    }) is None


def test_crowding_level_thresholds() -> None:
    assert _crowding_level(None) == "样本不足"
    assert _crowding_level(90) == "过热"
    assert _crowding_level(89) == "偏热"
    assert _crowding_level(80) == "偏热"
    assert _crowding_level(79) == "正常"
    assert _crowding_level(30) == "正常"
    assert _crowding_level(29) == "偏冷"


def test_return_20() -> None:
    start = date(2026, 1, 1)
    closes = [
        (start + timedelta(days=index), 100.0 + index)
        for index in range(21)
    ]
    current, values = _return_20(closes)
    assert current == pytest.approx((120.0 / 100.0 - 1) * 100)
    assert len(values) == 1

    short_current, short_values = _return_20(closes[:20])
    assert short_current is None
    assert short_values == []
