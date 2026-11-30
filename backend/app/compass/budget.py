"""预算 v2：档位上限不变，执行预算在档位内连续调节。

纯函数，不访问数据库。所有百分比为整数，按 5% 步长取整。
输入输出口径见 `docs/GFNA_V11_仓位罗盘升级任务书.md` 3.2。
"""
from __future__ import annotations

import math
from typing import Any

from app.compass.constants import (
    BREADTH_ADJ,
    BREADTH_BREAK,
    CAP_RATIO,
    CAP_STEP,
    CONFIDENCE_ADJ,
    CONFIDENCE_LOW,
    CROWD_HOT,
    CROWD_HOT_ADJ,
    CROWD_HOT_FLOW_ADJ,
    CROWD_WARM,
    CROWD_WARM_FLOW_ADJ,
    DAILY_CHANGE_CAP,
    MAX_PER_SECTOR,
    STRUCTURE_FACTOR,
    TEMP_COLD,
    TEMP_COLD_ADJ,
    TEMP_HOT,
    TEMP_HOT_ADJ,
    TEMP_WARM,
    TEMP_WARM_ADJ,
    TIER_CAP,
    TIER_LABEL,
)


def _f(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def nearest5(value: float) -> int:
    """四舍五入到最近的 5（半值向上），用于候选结构预算。"""
    return int(math.floor(value / CAP_STEP + 0.5) * CAP_STEP)


def floor5(value: float) -> int:
    """向下取整到 5 的倍数；+1e-9 抵消二进制浮点误差。"""
    return int(math.floor(value / CAP_STEP + 1e-9) * CAP_STEP)


def _clamp(value: float, low: float, high: float) -> int:
    return int(max(low, min(high, value)))


def compute_per_sector_cap(exec_cap: int) -> int:
    """单板块上限：预算 5% 时也必须 >=5，避免防守档出现“有预算但单板块 0%”。"""
    if exec_cap <= 0:
        return 0
    raw = min(float(MAX_PER_SECTOR), float(exec_cap) * CAP_RATIO)
    stepped = floor5(raw)
    return max(CAP_STEP, min(int(exec_cap), stepped))


def _step(key: str, kind: str, pct: int, delta: int | None, note: str) -> dict:
    return {"key": key, "kind": kind, "pct": pct, "delta": delta, "note": note}


def _crowding_adjustment(output: list[dict]) -> tuple[int, str, str | None]:
    """返回 (调整值, 说明, 触发板块代码)。"""
    top = max(
        (c for c in output if _f(c.get("sentiment_percentile")) is not None),
        key=lambda c: _f(c.get("sentiment_percentile")) or 0.0,
        default=None,
    )
    if top is None:
        return 0, "无可用情绪分位，不做拥挤修正", None

    pct = _f(top.get("sentiment_percentile")) or 0.0
    flow = _f(top.get("main_net_inflow"))
    code = str(top.get("sector_code") or "")
    name = str(top.get("sector_name") or code or "候选板块")

    if pct >= CROWD_HOT and flow is not None and flow < 0:
        adj = CROWD_HOT_FLOW_ADJ
        note = f"{name} 情绪分位 {pct:.0f} ≥ {CROWD_HOT} 且主力净流出，拥挤扣减"
    elif pct >= CROWD_WARM and flow is not None and flow < 0:
        adj = CROWD_WARM_FLOW_ADJ
        note = f"{name} 情绪分位 {pct:.0f} ≥ {CROWD_WARM} 且主力净流出，拥挤扣减"
    elif pct >= CROWD_HOT:
        adj = CROWD_HOT_ADJ
        note = f"{name} 情绪分位 {pct:.0f} ≥ {CROWD_HOT}，拥挤扣减"
    else:
        adj = 0
        note = f"{name} 情绪分位 {pct:.0f}，不触发拥挤修正"
    return adj, note, (code or None)


def _breadth_adjustment(output: list[dict]) -> tuple[int, str, list[str]]:
    """返回 (调整值, 说明, 触发板块代码列表)。"""
    broken: list[dict] = []
    for cand in output:
        ratio = _f(cand.get("breadth_below_ma20"))
        if ratio is not None and ratio > BREADTH_BREAK:
            broken.append(cand)
    if not broken:
        return 0, "输出板块成分股广度未触发扣减", []

    names = "、".join(
        str(c.get("sector_name") or c.get("sector_code")) for c in broken[:2]
    )
    note = f"{names} 成分股跌破 MA20 超 {BREADTH_BREAK:.0%}，广度扣减"
    return BREADTH_ADJ, note, [
        str(c.get("sector_code") or "") for c in broken if c.get("sector_code")
    ]


def compute_exec_budget(
    *,
    tier: str,
    temp_score: float | None,
    output: list[dict],
    confidence_score: int | None = None,
    prev_exec_cap: int | None = None,
    prev_tier: str | None = None,
) -> dict:
    """按档位上限、候选结构、温度、拥挤、广度、把握度计算执行预算。"""
    if tier not in TIER_CAP:
        raise ValueError(f"unknown tier: {tier!r}")

    ceiling = int(TIER_CAP[tier])
    count = len(output)
    steps: list[dict] = [
        _step("档位上限", "base", ceiling, None, f"{TIER_LABEL[tier]}档上限"),
    ]
    impacts: dict[str, list[str]] = {}

    if count == 0:
        steps.append(_step("候选结构", "adjust", -ceiling, -ceiling, "候选池为空，预算归零"))
        steps.append(_step("执行预算", "result", 0, -ceiling, "最终结果"))
        return {
            "market_cap": ceiling,
            "exec_cap": 0,
            "per_sector_cap": 0,
            "prev_exec_cap": prev_exec_cap,
            "delta": None if prev_exec_cap is None else -int(prev_exec_cap),
            "capped": False,
            "steps": steps,
            "impacts": impacts,
        }

    factor = STRUCTURE_FACTOR.get(count, 1.0)
    structure = nearest5(ceiling * factor)
    structure_delta = structure - ceiling
    steps.append(_step(
        "候选结构", "adjust", structure_delta, structure_delta,
        f"{count} 个方向通过门槛，按 {factor:.0%} 执行",
    ))

    temp = _f(temp_score)
    temp_adj = 0
    if temp is not None:
        if temp >= TEMP_HOT:
            temp_adj = TEMP_HOT_ADJ
            temp_note = f"温度 {temp:.0f} ≥ {TEMP_HOT}，过热扣减"
        elif temp >= TEMP_WARM:
            temp_adj = TEMP_WARM_ADJ
            temp_note = f"温度 {temp:.0f} ≥ {TEMP_WARM}，偏热扣减"
        elif temp < TEMP_COLD:
            temp_adj = TEMP_COLD_ADJ
            temp_note = f"温度 {temp:.0f} < {TEMP_COLD}，冰点扣减"
        else:
            temp_note = f"温度 {temp:.0f}，不触发极值修正"
    else:
        temp_note = "温度缺失，不做温度修正"
    steps.append(_step("温度修正", "adjust", temp_adj, temp_adj, temp_note))

    crowd_adj, crowd_note, crowd_code = _crowding_adjustment(output)
    steps.append(_step("拥挤修正", "adjust", crowd_adj, crowd_adj, crowd_note))
    if crowd_adj and crowd_code:
        impacts.setdefault(crowd_code, []).append(crowd_note)

    breadth_adj, breadth_note, breadth_codes = _breadth_adjustment(output)
    steps.append(_step("广度修正", "adjust", breadth_adj, breadth_adj, breadth_note))
    if breadth_adj:
        for code in breadth_codes:
            impacts.setdefault(code, []).append(breadth_note)

    confidence = _f(confidence_score)
    if confidence is not None and confidence < CONFIDENCE_LOW:
        conf_adj = CONFIDENCE_ADJ
        conf_note = f"状态机把握度 {confidence:.0f} < {CONFIDENCE_LOW}，保守扣减"
    elif confidence is not None:
        conf_adj = 0
        conf_note = f"状态机把握度 {confidence:.0f}，不触发修正"
    else:
        conf_adj = 0
        conf_note = "把握度缺失，不触发修正"
    steps.append(_step("把握度修正", "adjust", conf_adj, conf_adj, conf_note))

    raw = floor5(structure + temp_adj + crowd_adj + breadth_adj + conf_adj)
    raw = _clamp(raw, 0, ceiling)

    capped = False
    if prev_exec_cap is not None and prev_tier == tier and raw > 0:
        previous = int(prev_exec_cap)
        lower = max(0, previous - DAILY_CHANGE_CAP)
        upper = min(ceiling, previous + DAILY_CHANGE_CAP)
        if raw < lower or raw > upper:
            capped_value = _clamp(floor5(raw), lower, upper)
            steps.append(_step(
                "单日限幅", "adjust", capped_value - raw, capped_value - raw,
                f"较上一张卡片 {previous}% 限幅 ±{DAILY_CHANGE_CAP}%",
            ))
            raw = capped_value
            capped = True
        else:
            steps.append(_step(
                "单日限幅", "adjust", 0, 0,
                f"较上一张卡片 {previous}%，未触发限幅",
            ))
    else:
        if prev_exec_cap is None:
            note = "首次生成，不做单日限幅"
        elif prev_tier != tier:
            note = "档位切换，不做单日限幅"
        else:
            note = "预算归零，不做限幅"
        steps.append(_step("单日限幅", "adjust", 0, 0, note))

    per_sector = compute_per_sector_cap(raw)
    steps.append(_step("执行预算", "result", raw, raw - ceiling, "最终结果"))
    return {
        "market_cap": ceiling,
        "exec_cap": raw,
        "per_sector_cap": per_sector,
        "prev_exec_cap": prev_exec_cap,
        "delta": None if prev_exec_cap is None else raw - int(prev_exec_cap),
        "capped": capped,
        "steps": steps,
        "impacts": impacts,
    }


__all__ = [
    "compute_exec_budget",
    "compute_per_sector_cap",
    "floor5",
    "nearest5",
]
