"""板块估值与拥挤度快照（V11）。

口径：
- 只读本地库，不访问外部数据源；
- PE/PB 只取正值，股息率包含 0；
- 缺失值一律 NULL，不补 0；
- 所有历史分位窗口 250 个交易日，有效样本 <60 返回 NULL；
- 分位统计只使用 T 日及以前的数据。
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.compass.constants import (
    MIN_MEMBERS, SENTIMENT_MIN_SAMPLES, SENTIMENT_WINDOW,
)
from app.core.logging import get_logger
from app.db.models import (
    DimSectorMember, FactMarketDaily, FactSectorDaily, FactSectorValuationDaily,
    FactStockDaily, SectorScore,
)

logger = get_logger(__name__)

LOOKBACK_DAYS = 400
MIN_VALUATION_SAMPLES = 5
MIN_PERCENTILE_SAMPLES = max(60, SENTIMENT_MIN_SAMPLES)
WINDOW_DAYS = SENTIMENT_WINDOW


# ============================================================
# 纯函数
# ============================================================

def _f(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def weighted_average(
    pairs: list[tuple[Any, Any]], min_samples: int = MIN_MEMBERS
) -> float | None:
    """按权重求均值；权重缺失/非正时退化为等权，有效样本不足返回 None。"""
    values: list[tuple[float, float]] = []
    for raw_value, raw_weight in pairs:
        value = _f(raw_value)
        if value is None:
            continue
        weight = _f(raw_weight)
        if weight is None or weight <= 0:
            weight = 1.0
        values.append((value, weight))
    if len(values) < min_samples:
        return None
    total = sum(weight for _, weight in values)
    if total <= 0:
        return None
    return round(sum(value * weight for value, weight in values) / total, 4)


def effective_turnover(stock: dict) -> float | None:
    """换手率：优先原始字段；缺失时用 ``成交量×收盘价/流通市值`` 推导。

    板块日线与部分个股快照不提供原始换手，但成交量与流通市值齐全；
    该公式在原始换手有值样本上误差 <1e-4，可用于补齐而不伪造数据。
    """
    value = _f(stock.get("turnover_rate"))
    if value is not None:
        return value
    volume = _f(stock.get("volume"))
    close = _f(stock.get("close"))
    float_cap = _f(stock.get("float_cap"))
    if volume is None or close is None or float_cap is None:
        return None
    if volume <= 0 or close <= 0 or float_cap <= 0:
        return None
    return round(volume * close / float_cap * 100, 4)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def _quantile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _percentile_rank(
    values: list[float],
    current: float | None,
    min_samples: int = MIN_PERCENTILE_SAMPLES,
) -> int | None:
    if current is None:
        return None
    valid = [value for value in values if math.isfinite(value)]
    if len(valid) < min_samples:
        return None
    hits = sum(1 for value in valid if value <= current)
    return int(round(hits / len(valid) * 100))


def _cross_percentile(
    values: list[float | None],
    current: float | None,
    min_samples: int = MIN_MEMBERS,
) -> int | None:
    if current is None:
        return None
    valid = [value for value in values if value is not None and math.isfinite(value)]
    if len(valid) < min_samples:
        return None
    hits = sum(1 for value in valid if value <= current)
    return int(round(hits / len(valid) * 100))


def _crowding_level(score: int | None) -> str:
    if score is None:
        return "样本不足"
    if score >= 90:
        return "过热"
    if score >= 80:
        return "偏热"
    if score >= 30:
        return "正常"
    return "偏冷"


def _crowding_score(parts: dict[str, tuple[int | None, float]]) -> int | None:
    available = [
        (float(value), weight)
        for value, weight in parts.values()
        if value is not None
    ]
    if len(available) < 2:
        return None
    weight_sum = sum(weight for _, weight in available)
    if weight_sum <= 0:
        return None
    return int(round(sum(value * weight for value, weight in available) / weight_sum))


def aggregate_sector_valuation(rows: list[dict]) -> dict:
    """把单板块当日成分股估值聚合成板块指标（纯函数）。"""
    valid = [
        row for row in rows
        if not row.get("is_suspended") and (_f(row.get("close")) or 0.0) > 0
    ]
    member_count = len(valid)
    pe_values = [
        value for value in (_f(row.get("pe_ttm")) for row in valid)
        if value is not None
    ]
    pe_positive = [value for value in pe_values if value > 0]
    pb_values = [
        value for value in (_f(row.get("pb")) for row in valid)
        if value is not None and value > 0
    ]
    dv_values = [
        value for value in (_f(row.get("dv_ttm")) for row in valid)
        if value is not None and value >= 0
    ]
    loss_count = sum(1 for value in pe_values if value <= 0)

    return {
        "member_count": member_count,
        "valid_pe_count": len(pe_positive),
        "valid_pb_count": len(pb_values),
        "pe_not_null_count": len(pe_values),
        "pe_median": _median(pe_positive) if len(pe_positive) >= MIN_VALUATION_SAMPLES else None,
        "pe_p25": _quantile(pe_positive, 0.25) if len(pe_positive) >= MIN_VALUATION_SAMPLES else None,
        "pe_p75": _quantile(pe_positive, 0.75) if len(pe_positive) >= MIN_VALUATION_SAMPLES else None,
        "pb_median": _median(pb_values) if len(pb_values) >= MIN_VALUATION_SAMPLES else None,
        "pb_p25": _quantile(pb_values, 0.25) if len(pb_values) >= MIN_VALUATION_SAMPLES else None,
        "pb_p75": _quantile(pb_values, 0.75) if len(pb_values) >= MIN_VALUATION_SAMPLES else None,
        "dv_median": _median(dv_values),
        "loss_ratio": (
            loss_count / len(pe_values)
            if len(pe_values) >= MIN_VALUATION_SAMPLES else None
        ),
    }


def _return_20(closes: list[tuple[date, float]]) -> tuple[float | None, list[float]]:
    """返回 (当前 20 日涨幅, 历史 20 日涨幅序列)。"""
    values: list[float] = []
    for index in range(20, len(closes)):
        previous = closes[index - 20][1]
        current = closes[index][1]
        if previous > 0:
            values.append((current / previous - 1) * 100)
    current = values[-1] if values else None
    return current, values


# ============================================================
# 数据库读取
# ============================================================

async def _load_stock_valuations(
    db: AsyncSession, trade_date: date, codes: list[str]
) -> dict[str, dict]:
    if not codes:
        return {}
    rows = (await db.execute(
        select(
            FactStockDaily.code,
            FactStockDaily.close,
            FactStockDaily.pe_ttm,
            FactStockDaily.pb,
            FactStockDaily.dv_ttm,
            FactStockDaily.float_cap,
            FactStockDaily.turnover_rate,
            FactStockDaily.volume,
            FactStockDaily.amount,
            FactStockDaily.is_suspended,
        ).where(and_(
            FactStockDaily.trade_date == trade_date,
            FactStockDaily.code.in_(codes),
        ))
    )).all()
    return {
        code: {
            "close": close,
            "pe_ttm": pe,
            "pb": pb,
            "dv_ttm": dv,
            "float_cap": float_cap,
            "turnover_rate": turnover,
            "volume": volume,
            "amount": amount,
            "is_suspended": bool(suspended),
        }
        for code, close, pe, pb, dv, float_cap, turnover, volume, amount, suspended in rows
    }


async def _load_members(
    db: AsyncSession, trade_date: date, codes: list[str]
) -> dict[str, list[str]]:
    if not codes:
        return {}
    rows = (await db.execute(
        select(DimSectorMember.sector_code, DimSectorMember.stock_code).where(and_(
            DimSectorMember.sector_code.in_(codes),
            DimSectorMember.effective_from <= trade_date,
            or_(
                DimSectorMember.effective_to.is_(None),
                DimSectorMember.effective_to > trade_date,
            ),
        ))
    )).all()
    grouped: dict[str, list[str]] = defaultdict(list)
    for sector_code, stock_code in rows:
        grouped[sector_code].append(stock_code)
    return grouped


async def market_amount_for(db: AsyncSession, trade_date: date) -> float | None:
    """市场成交额：优先 ``fact_market_daily``，缺失时用当日个股成交额合计兜底。

    ``sector_valuation`` 在 ``market_factors`` 之前执行，当日市场级成交额可能尚未落库；
    个股成交额合计与市场成交额同口径（实测逐日完全一致），可在任务顺序未调整时保证
    拥挤度成交占比可用。
    """
    value = _f((await db.execute(
        select(FactMarketDaily.amount).where(
            FactMarketDaily.trade_date == trade_date
        )
    )).scalar())
    if value is not None and value > 0:
        return value
    total = (await db.execute(
        select(func.sum(FactStockDaily.amount)).where(
            FactStockDaily.trade_date == trade_date
        )
    )).scalar()
    return _f(total)


# ============================================================
# 单日计算
# ============================================================

async def compute_sector_valuation(
    trade_date: date, db: AsyncSession
) -> dict[str, Any]:
    """计算并 upsert 指定交易日的板块估值/拥挤度快照。"""
    sector_rows = (await db.execute(
        select(FactSectorDaily).where(FactSectorDaily.trade_date == trade_date)
    )).scalars().all()
    if not sector_rows:
        return {
            "rows": 0,
            "failed": 0,
            "detail": {"task": "sector_valuation", "skipped": "no_sector_daily"},
            "quality_status": "ok",
        }

    codes = [row.sector_code for row in sector_rows]
    market_amount = await market_amount_for(db, trade_date)
    if market_amount is None:
        logger.warning(
            "市场成交额缺失（含个股兜底）date=%s，成交占比与拥挤分将为空", trade_date
        )

    members = await _load_members(db, trade_date, codes)
    stock_codes = sorted({code for values in members.values() for code in values})
    stocks = await _load_stock_valuations(db, trade_date, stock_codes)

    lookback_start = trade_date - timedelta(days=LOOKBACK_DAYS)
    history_rows = (await db.execute(
        select(
            FactSectorDaily.trade_date,
            FactSectorDaily.sector_code,
            FactSectorDaily.close,
            FactSectorDaily.amount,
            FactSectorDaily.turnover_rate,
            FactSectorDaily.main_net_inflow,
        ).where(and_(
            FactSectorDaily.sector_code.in_(codes),
            FactSectorDaily.trade_date <= trade_date,
            FactSectorDaily.trade_date >= lookback_start,
        )).order_by(FactSectorDaily.trade_date)
    )).all()
    market_amounts = {
        row[0]: _f(row[1])
        for row in (await db.execute(
            select(FactMarketDaily.trade_date, FactMarketDaily.amount).where(and_(
                FactMarketDaily.trade_date <= trade_date,
                FactMarketDaily.trade_date >= lookback_start,
            ))
        )).all()
    }
    sentiment_rows = (await db.execute(
        select(
            SectorScore.sector_code,
            SectorScore.trade_date,
            SectorScore.sentiment_score,
        ).where(and_(
            SectorScore.sector_code.in_(codes),
            SectorScore.trade_date <= trade_date,
            SectorScore.trade_date >= lookback_start,
        )).order_by(SectorScore.sector_code, SectorScore.trade_date)
    )).all()
    valuation_history = (await db.execute(
        select(
            FactSectorValuationDaily.sector_code,
            FactSectorValuationDaily.pe_median,
            FactSectorValuationDaily.pb_median,
            FactSectorValuationDaily.dv_median,
        ).where(and_(
            FactSectorValuationDaily.sector_code.in_(codes),
            FactSectorValuationDaily.trade_date < trade_date,
            FactSectorValuationDaily.trade_date >= lookback_start,
        )).order_by(FactSectorValuationDaily.trade_date)
    )).all()

    history_by_sector: dict[str, list[dict]] = defaultdict(list)
    for row in history_rows:
        history_by_sector[row.sector_code].append({
            "trade_date": row.trade_date,
            "close": _f(row.close),
            "amount": _f(row.amount),
            "turnover_rate": _f(row.turnover_rate),
            "main_net_inflow": _f(row.main_net_inflow),
        })
    sentiment_by_sector: dict[str, list[tuple[date, float]]] = defaultdict(list)
    for sector_code, day, value in sentiment_rows:
        number = _f(value)
        if number is not None:
            sentiment_by_sector[sector_code].append((day, number))
    valuation_by_sector: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: {"pe": [], "pb": [], "dv": []}
    )
    for sector_code, pe, pb, dv in valuation_history:
        for key, value in (("pe", pe), ("pb", pb), ("dv", dv)):
            number = _f(value)
            if number is not None:
                valuation_by_sector[sector_code][key].append(number)

    candidates: list[dict] = []
    skipped: list[str] = []
    for sector in sector_rows:
        code = sector.sector_code
        sector_stocks = [
            stocks[stock_code]
            for stock_code in members.get(code, [])
            if stock_code in stocks
        ]
        agg = aggregate_sector_valuation(sector_stocks)
        if agg["member_count"] < MIN_MEMBERS:
            skipped.append(code)
            continue

        # 板块日线的成交额/换手可能缺失（同花顺日线不提供这些列），
        # 用当日 SCD2 成分股聚合兜底，保证当前时点的拥挤度可计算。
        member_amount = sum(
            value for value in (
                _f(stock.get("amount")) for stock in sector_stocks
            ) if value is not None
        )
        member_turnover = weighted_average([
            (effective_turnover(stock), stock.get("float_cap"))
            for stock in sector_stocks
        ])

        history = history_by_sector.get(code, [])
        closes = [
            (item["trade_date"], item["close"])
            for item in history
            if item["close"] is not None
        ]
        ret20, ret20_values = _return_20(closes) if closes else (None, [])
        if closes and closes[-1][0] != trade_date:
            ret20 = None

        amount_share_values: list[float] = []
        turnover_values: list[float] = []
        current_amount_share: float | None = None
        current_turnover: float | None = None
        for item in history:
            market_value = market_amounts.get(item["trade_date"])
            if item["amount"] is not None and market_value and market_value > 0:
                share = item["amount"] / market_value
                amount_share_values.append(share)
                if item["trade_date"] == trade_date:
                    current_amount_share = share
            if item["turnover_rate"] is not None:
                turnover_values.append(item["turnover_rate"])
                if item["trade_date"] == trade_date:
                    current_turnover = item["turnover_rate"]
        if current_amount_share is None and market_amount and market_amount > 0:
            sector_amount = _f(sector.amount)
            if sector_amount is None or sector_amount <= 0:
                sector_amount = member_amount if member_amount > 0 else None
            if sector_amount is not None:
                current_amount_share = sector_amount / market_amount
                amount_share_values.append(current_amount_share)
        if current_turnover is None:
            current_turnover = _f(sector.turnover_rate)
            if current_turnover is None:
                current_turnover = member_turnover
            if current_turnover is not None:
                turnover_values.append(current_turnover)

        inflow_values = [
            item["main_net_inflow"]
            for item in history[-5:]
            if item["main_net_inflow"] is not None
        ]
        inflow_5d = sum(inflow_values) if inflow_values else None

        sentiment_pairs = sentiment_by_sector.get(code, [])
        sentiment_values = [value for _, value in sentiment_pairs][-WINDOW_DAYS:]
        current_sentiment = next(
            (value for day, value in reversed(sentiment_pairs) if day == trade_date),
            None,
        )
        pe_history = valuation_by_sector[code]["pe"][-WINDOW_DAYS:]
        pb_history = valuation_by_sector[code]["pb"][-WINDOW_DAYS:]
        dv_history = valuation_by_sector[code]["dv"][-WINDOW_DAYS:]
        amount_share_values = amount_share_values[-WINDOW_DAYS:]
        turnover_values = turnover_values[-WINDOW_DAYS:]
        ret20_values = ret20_values[-WINDOW_DAYS:]

        candidates.append({
            "sector_code": code,
            "sector_name": sector.sector_name or code,
            "sector_type": sector.sector_type or "industry",
            "member_count": agg["member_count"],
            "valid_pe_count": agg["valid_pe_count"],
            "valid_pb_count": agg["valid_pb_count"],
            "pe_not_null_count": agg["pe_not_null_count"],
            "pe_median": agg["pe_median"],
            "pe_p25": agg["pe_p25"],
            "pe_p75": agg["pe_p75"],
            "pb_median": agg["pb_median"],
            "pb_p25": agg["pb_p25"],
            "pb_p75": agg["pb_p75"],
            "dv_median": agg["dv_median"],
            "loss_ratio": agg["loss_ratio"],
            "pe_percentile": _percentile_rank(
                pe_history + ([agg["pe_median"]] if agg["pe_median"] is not None else []),
                agg["pe_median"],
            ),
            "pb_percentile": _percentile_rank(
                pb_history + ([agg["pb_median"]] if agg["pb_median"] is not None else []),
                agg["pb_median"],
            ),
            "dv_percentile": _percentile_rank(
                dv_history + ([agg["dv_median"]] if agg["dv_median"] is not None else []),
                agg["dv_median"],
            ),
            "amount_share": current_amount_share,
            "amount_share_percentile": _percentile_rank(
                amount_share_values, current_amount_share
            ),
            "turnover_raw": current_turnover,
            "turnover_percentile": _percentile_rank(
                turnover_values, current_turnover
            ),
            "ret20": ret20,
            "ret20_percentile": _percentile_rank(ret20_values, ret20),
            "sentiment_raw": current_sentiment,
            "sentiment_percentile": _percentile_rank(
                sentiment_values, current_sentiment
            ),
            "main_net_inflow": _f(sector.main_net_inflow),
            "main_net_inflow_5d": inflow_5d,
        })

    pe_cross_values = [item["pe_median"] for item in candidates]
    pb_cross_values = [item["pb_median"] for item in candidates]
    now = datetime.now(timezone.utc)
    rows: list[dict] = []
    for item in candidates:
        score = _crowding_score({
            "sentiment": (item["sentiment_percentile"], 0.30),
            "amount_share": (item["amount_share_percentile"], 0.30),
            "turnover": (item["turnover_percentile"], 0.20),
            "ret20": (item["ret20_percentile"], 0.20),
        })
        rows.append({
            "trade_date": trade_date,
            **{key: value for key, value in item.items() if not key.startswith("_")},
            "pe_cross_percentile": _cross_percentile(pe_cross_values, item["pe_median"]),
            "pb_cross_percentile": _cross_percentile(pb_cross_values, item["pb_median"]),
            "crowding_score": score,
            "crowding_level": _crowding_level(score),
            "computed_at": now,
        })

    if rows:
        stmt = pg_insert(FactSectorValuationDaily).values(rows)
        update_columns = {
            column: getattr(stmt.excluded, column)
            for column in rows[0]
            if column not in {"trade_date", "sector_code"}
        }
        stmt = stmt.on_conflict_do_update(
            index_elements=["trade_date", "sector_code"],
            set_=update_columns,
        )
        await db.execute(stmt)
        await db.flush()

    return {
        "rows": len(rows),
        "failed": 0,
        "detail": {
            "task": "sector_valuation",
            "trade_date": trade_date.isoformat(),
            "sectors": len(rows),
            "skipped_insufficient_members": skipped,
        },
        "quality_status": "ok",
    }


# ============================================================
# 区间回填
# ============================================================

async def backfill_sector_valuation(
    start: date, end: date, db: AsyncSession
) -> dict[str, Any]:
    """按交易日升序回填；按日 savepoint 隔离，单日失败不阻断后续日期。"""
    dates = (await db.execute(
        select(FactSectorDaily.trade_date).where(and_(
            FactSectorDaily.trade_date >= start,
            FactSectorDaily.trade_date <= end,
        )).distinct().order_by(FactSectorDaily.trade_date)
    )).scalars().all()
    total_rows = 0
    failed: list[dict] = []
    for index, day in enumerate(dates, start=1):
        try:
            async with db.begin_nested():
                result = await compute_sector_valuation(day, db)
            total_rows += int(result.get("rows") or 0)
        except Exception as exc:  # noqa: BLE001 —— 单日失败不阻断回填
            failed.append({
                "trade_date": day.isoformat(),
                "error": f"{type(exc).__name__}: {exc}",
            })
            logger.warning("板块估值回填失败 date=%s：%s", day, exc)
        if index % 20 == 0:
            await db.commit()
    await db.commit()
    return {
        "rows": total_rows,
        "failed": len(failed),
        "detail": {
            "task": "sector_valuation",
            "start": start.isoformat(),
            "end": end.isoformat(),
            "days": len(dates),
            "failed_dates": failed[:50],
        },
        "quality_status": "ok" if not failed else "stale",
    }


__all__ = [
    "aggregate_sector_valuation",
    "backfill_sector_valuation",
    "compute_sector_valuation",
    "effective_turnover",
    "market_amount_for",
    "weighted_average",
]
