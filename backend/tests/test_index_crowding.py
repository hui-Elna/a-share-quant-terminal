"""指数拥挤度纯函数测试（不联网、不连库）。"""
from __future__ import annotations

import pandas as pd
import pytest

from app.compass.index_crowding import (
    INDEX_CROWDING_MAP,
    effective_turnover,
    index_return_20,
    parse_constituents,
    weighted_average,
)


def test_target_pool_covers_required_indices() -> None:
    """创业板、科创50、红利低波系列必须在目标池内，代码为裸 6 位。"""
    codes = set(INDEX_CROWDING_MAP)
    assert {"sz399006", "sh000688", "H30269", "930955"} <= codes
    assert {"sh000300", "sh000905", "sh000001", "sh000922", "sz399673"} <= codes
    for meta in INDEX_CROWDING_MAP.values():
        assert len(meta["symbol"]) == 6
        assert meta["symbol"].isalnum()
        assert meta["name"]


def test_weighted_average_weights_and_fallback() -> None:
    assert weighted_average(
        [(10.0, 1.0), (20.0, 3.0)], min_samples=2
    ) == pytest.approx(17.5)
    # 权重缺失/非正时退化为等权
    assert weighted_average([
        (10.0, None), (20.0, 0), (30.0, -1),
    ], min_samples=3) == pytest.approx(20.0)
    # 无效值跳过；有效样本 <5 返回 None
    rows = [(float(value), 1.0) for value in range(5)]
    assert weighted_average(rows) == pytest.approx(2.0)
    assert weighted_average(rows[:4]) is None


def test_index_return_20() -> None:
    closes = [100.0 + value for value in range(21)]
    assert index_return_20(closes) == pytest.approx((120.0 / 100.0 - 1) * 100)
    # 含空值的序列先清洗，清洗后不足 21 个返回 None
    assert index_return_20([None] + closes[:20]) is None
    assert index_return_20([None] + closes) == pytest.approx(20.0)
    assert index_return_20([0.0] + closes[1:]) is None


def test_effective_turnover_falls_back_to_volume_and_float_cap() -> None:
    assert effective_turnover({"turnover_rate": 1.23, "volume": 1, "close": 1, "float_cap": 1}) == 1.23
    # 沪市历史行情原始换手为空：volume*close/float_cap*100
    assert effective_turnover({
        "turnover_rate": None, "volume": 1_000_000, "close": 10.0, "float_cap": 1_000_000_000,
    }) == pytest.approx(1.0)
    assert effective_turnover({
        "turnover_rate": None, "volume": None, "close": 10.0, "float_cap": 1.0e9,
    }) is None
    assert effective_turnover({
        "turnover_rate": None, "volume": 1_000_000, "close": 10.0, "float_cap": 0,
    }) is None


def test_parse_constituents_handles_codes_and_duplicates() -> None:
    frame = pd.DataFrame({
        "品种代码": ["600519", 1, "000001.0", "300750", "600519", "bad"],
        "品种名称": ["贵州茅台", "平安银行", "平安银行", "宁德时代", "贵州茅台", "无效"],
    })
    assert parse_constituents(frame) == ["000001", "300750", "600519"]
    # 中证官网接口列名
    csi = pd.DataFrame({
        "成分券代码": ["000001", "600519", "920001"],
        "成分券名称": ["平安银行", "贵州茅台", "北交所样本"],
    })
    assert parse_constituents(csi) == ["000001", "600519", "920001"]
    assert parse_constituents(None) == []
    assert parse_constituents(pd.DataFrame()) == []
