"""仓位罗盘预算 v2 纯函数测试。"""
from __future__ import annotations

from app.compass.budget import (
    compute_exec_budget,
    compute_per_sector_cap,
    floor5,
    nearest5,
)


def cand(
    code: str = "A",
    *,
    pct: float | None = 50,
    flow: float | None = 1.0e8,
    breadth: float | None = 0.2,
    name: str | None = None,
) -> dict:
    return {
        "sector_code": code,
        "sector_name": name or f"板块{code}",
        "sentiment_percentile": pct,
        "main_net_inflow": flow,
        "breadth_below_ma20": breadth,
    }


def budget(
    *,
    tier: str = "range",
    temp: float | None = 56,
    output: list[dict] | None = None,
    confidence: int | None = 60,
    prev: int | None = None,
    prev_tier: str | None = None,
) -> dict:
    return compute_exec_budget(
        tier=tier,
        temp_score=temp,
        output=output if output is not None else [cand("A"), cand("B"), cand("C")],
        confidence_score=confidence,
        prev_exec_cap=prev,
        prev_tier=prev_tier,
    )


def test_zero_candidates_zero_budget() -> None:
    result = budget(output=[], prev=40)
    assert result["market_cap"] == 40
    assert result["exec_cap"] == 0
    assert result["per_sector_cap"] == 0
    assert result["delta"] == -40
    assert [s["key"] for s in result["steps"]] == ["档位上限", "候选结构", "执行预算"]
    assert result["steps"][-1]["kind"] == "result"


def test_structure_factor_one_two_three() -> None:
    one = budget(output=[cand("A")])
    two = budget(output=[cand("A"), cand("B")])
    three = budget(output=[cand("A"), cand("B"), cand("C")])
    assert (one["exec_cap"], one["per_sector_cap"]) == (20, 5)
    assert (two["exec_cap"], two["per_sector_cap"]) == (30, 10)
    assert (three["exec_cap"], three["per_sector_cap"]) == (40, 15)


def test_temperature_extremes() -> None:
    assert budget(temp=86)["exec_cap"] == 30
    assert budget(temp=80)["exec_cap"] == 30
    assert budget(temp=72)["exec_cap"] == 35
    assert budget(temp=70)["exec_cap"] == 35
    assert budget(temp=56)["exec_cap"] == 40
    assert budget(temp=20)["exec_cap"] == 40
    assert budget(temp=15)["exec_cap"] == 35
    assert budget(temp=None)["exec_cap"] == 40


def test_crowding_branches() -> None:
    hot_flow = budget(output=[cand("A", pct=93, flow=-1.0e8)])
    warm_flow = budget(output=[cand("A", pct=85, flow=-1.0e8)])
    hot_inflow = budget(output=[cand("A", pct=93, flow=1.0e8)])
    warm_null = budget(output=[cand("A", pct=85, flow=None)])
    hot_null = budget(output=[cand("A", pct=93, flow=None)])
    normal = budget(output=[cand("A", pct=75, flow=-1.0e8)])
    # 1 个候选时结构预算 20，再叠加拥挤修正
    assert hot_flow["exec_cap"] == 10
    assert warm_flow["exec_cap"] == 15
    assert hot_inflow["exec_cap"] == 15
    assert warm_null["exec_cap"] == 20
    assert hot_null["exec_cap"] == 15
    assert normal["exec_cap"] == 20


def test_breadth_break() -> None:
    assert budget(output=[cand("A", breadth=0.61)])["exec_cap"] == 15
    assert budget(output=[cand("A", breadth=0.60)])["exec_cap"] == 20
    assert budget(output=[cand("A", breadth=None)])["exec_cap"] == 20


def test_confidence_low() -> None:
    assert budget(confidence=38)["exec_cap"] == 35
    assert budget(confidence=45)["exec_cap"] == 40
    assert budget(confidence=None)["exec_cap"] == 40


def test_combined_deductions_floor_zero() -> None:
    result = budget(
        output=[cand("A", pct=93, flow=-1.0e8, breadth=0.70)],
        temp=86,
        confidence=38,
    )
    assert result["exec_cap"] == 0
    assert result["per_sector_cap"] == 0


def test_daily_change_cap_down_and_up() -> None:
    down = budget(output=[cand("A")], prev=40, prev_tier="range")
    assert down["exec_cap"] == 25
    assert down["capped"] is True

    up = budget(output=[cand("A"), cand("B"), cand("C")], prev=20, prev_tier="range")
    assert up["exec_cap"] == 35
    assert up["capped"] is True

    inside = budget(
        output=[cand("A"), cand("B")], temp=72, prev=20, prev_tier="range",
    )
    assert inside["exec_cap"] == 25
    assert inside["capped"] is False

    first = budget(output=[cand("A")], prev=None)
    assert first["exec_cap"] == 20
    assert first["capped"] is False

    tier_changed = budget(
        output=[cand("A")], prev=40, prev_tier="attack",
    )
    assert tier_changed["exec_cap"] == 20
    assert tier_changed["capped"] is False

    zero = budget(output=[], prev=40, prev_tier="range")
    assert zero["exec_cap"] == 0
    assert zero["capped"] is False


def test_per_sector_cap_minimum_and_bounds() -> None:
    assert compute_per_sector_cap(0) == 0
    assert compute_per_sector_cap(5) == 5
    assert compute_per_sector_cap(10) == 5
    assert compute_per_sector_cap(15) == 5
    assert compute_per_sector_cap(20) == 5
    assert compute_per_sector_cap(25) == 10
    assert compute_per_sector_cap(40) == 15
    assert compute_per_sector_cap(80) == 20
    assert compute_per_sector_cap(100) == 20


def test_rounding_helpers() -> None:
    assert nearest5(7.5) == 10
    assert nearest5(2.5) == 5
    assert nearest5(12.5) == 15
    assert floor5(7.5) == 5
    assert floor5(15.0) == 15
    assert floor5(14.999) == 10


def test_steps_recompute_final_budget() -> None:
    result = budget(
        output=[
            cand("A", pct=93, flow=-1.0e8),
            cand("B", pct=60, flow=1.0e8, breadth=0.70),
            cand("C", pct=50, flow=1.0e8),
        ],
        temp=72,
        confidence=38,
        prev=40,
        prev_tier="range",
    )
    steps = result["steps"]
    assert steps[0]["kind"] == "base"
    assert steps[0]["pct"] == 40
    assert steps[-1]["kind"] == "result"
    reconstructed = steps[0]["pct"] + sum(
        int(step["delta"] or 0) for step in steps if step["kind"] == "adjust"
    )
    assert reconstructed == result["exec_cap"]
    assert result["exec_cap"] == steps[-1]["pct"]


def test_impacts_attribute_to_sector() -> None:
    result = budget(
        output=[
            cand("A", pct=93, flow=-1.0e8),
            cand("B", pct=50, flow=1.0e8, breadth=0.70),
            cand("C"),
        ],
    )
    assert any("拥挤" in item for item in result["impacts"]["A"])
    assert any("广度" in item for item in result["impacts"]["B"])
    assert "C" not in result["impacts"]
