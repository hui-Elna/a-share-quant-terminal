"""板块拥挤度读取：列表、详情与 ETF 信息合并。

只读 ``fact_sector_valuation_daily``，不依赖决策卡；无卡片时仍可返回数据。
"""
from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import and_, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.models import (
    DimEtfSectorMap, FactEtfDaily, FactSectorDaily, FactSectorValuationDaily,
)
from app.services.freshness import get_freshness_items

CROWDING_DATASETS = [
    "sector_valuation", "stock_daily", "valuation",
    "sector_daily", "sector_members", "etf_daily",
]

SORT_FIELDS = {
    "crowding": "crowding_score",
    "pe": "pe_median",
    "pb": "pb_median",
    "dv": "dv_median",
    "amount_share": "amount_share",
    "ret20": "ret20",
    "sentiment": "sentiment_percentile",
    "inflow": "main_net_inflow_5d",
}

DEFINITIONS = [
    {"key": "pe_median", "label": "中位 PE_TTM", "note": "仅统计 PE>0 的成分股，按当日有效成分计算"},
    {"key": "pb_median", "label": "中位 PB", "note": "仅统计 PB>0 的成分股"},
    {"key": "dv_median", "label": "中位股息率", "note": "含 0 股息成分；越高通常越便宜"},
    {"key": "pe_percentile", "label": "PE 历史分位", "note": "行业内最近 250 个交易日，<60 个样本显示为空"},
    {"key": "pe_cross_percentile", "label": "PE 横截面分位", "note": "当日全部板块之间的相对位置"},
    {"key": "crowding_score", "label": "交易拥挤分", "note": "情绪/成交占比/换手/20日涨幅加权，不含估值"},
]


def _f(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _sort_value(row: FactSectorValuationDaily, key: str) -> float | None:
    column = SORT_FIELDS.get(key, "crowding_score")
    return _f(getattr(row, column, None))


def _sorted_rows(
    rows: list[FactSectorValuationDaily], key: str, order: str
) -> list[FactSectorValuationDaily]:
    valid = [row for row in rows if _sort_value(row, key) is not None]
    missing = [row for row in rows if _sort_value(row, key) is None]
    valid.sort(key=lambda row: _sort_value(row, key) or 0.0, reverse=(order == "desc"))
    missing.sort(key=lambda row: row.sector_code)
    return valid + missing


async def latest_valuation_date(db: AsyncSession) -> date | None:
    return (await db.execute(
        select(func.max(FactSectorValuationDaily.trade_date))
    )).scalar()


async def latest_sector_date(db: AsyncSession) -> date | None:
    return (await db.execute(
        select(func.max(FactSectorDaily.trade_date))
    )).scalar()


async def _load_etf_info(
    db: AsyncSession, trade_date: date, sector_codes: list[str]
) -> dict[str, dict]:
    if not sector_codes:
        return {}
    mappings = (await db.execute(
        select(
            DimEtfSectorMap.sector_code,
            DimEtfSectorMap.etf_code,
            DimEtfSectorMap.etf_name,
        ).where(and_(
            DimEtfSectorMap.sector_code.in_(sector_codes),
            DimEtfSectorMap.is_primary.is_(True),
            DimEtfSectorMap.valid_from <= trade_date,
            or_(
                DimEtfSectorMap.valid_to.is_(None),
                DimEtfSectorMap.valid_to > trade_date,
            ),
        ))
    )).all()
    if not mappings:
        return {}

    etf_codes = sorted({row[1] for row in mappings})
    daily_rows = (await db.execute(
        select(
            FactEtfDaily.etf_code,
            FactEtfDaily.premium_rate,
            FactEtfDaily.aum,
            FactEtfDaily.is_suspended,
        ).where(and_(
            FactEtfDaily.trade_date == trade_date,
            FactEtfDaily.etf_code.in_(etf_codes),
        ))
    )).all()
    daily_map = {
        row[0]: {
            "premium_rate": _f(row[1]),
            "aum": _f(row[2]),
            "is_suspended": bool(row[3]),
        }
        for row in daily_rows
    }

    dates = (await db.execute(
        select(FactEtfDaily.trade_date)
        .where(and_(
            FactEtfDaily.trade_date <= trade_date,
            FactEtfDaily.etf_code.in_(etf_codes),
        ))
        .distinct()
        .order_by(desc(FactEtfDaily.trade_date))
        .limit(20)
    )).scalars().all()
    adv20: dict[str, float] = {}
    if dates:
        amount_rows = (await db.execute(
            select(FactEtfDaily.etf_code, FactEtfDaily.amount).where(and_(
                FactEtfDaily.trade_date.in_(dates),
                FactEtfDaily.etf_code.in_(etf_codes),
            ))
        )).all()
        grouped: dict[str, list[float]] = {}
        for etf_code, amount in amount_rows:
            value = _f(amount)
            if value is not None:
                grouped.setdefault(etf_code, []).append(value)
        adv20 = {
            etf_code: sum(values) / len(values)
            for etf_code, values in grouped.items() if values
        }

    result: dict[str, dict] = {}
    for sector_code, etf_code, etf_name in mappings:
        daily = daily_map.get(etf_code, {})
        result[sector_code] = {
            "etf_code": etf_code,
            "etf_name": etf_name,
            "etf_premium_rate": daily.get("premium_rate"),
            "etf_aum": daily.get("aum"),
            "etf_adv20": adv20.get(etf_code),
        }
    return result


def _serialize(row: FactSectorValuationDaily, etf: dict | None) -> dict:
    payload = {
        "sector_code": row.sector_code,
        "sector_name": row.sector_name,
        "sector_type": row.sector_type,
        "member_count": row.member_count,
        "valid_pe_count": row.valid_pe_count,
        "valid_pb_count": row.valid_pb_count,
        "pe_median": _f(row.pe_median),
        "pe_p25": _f(row.pe_p25),
        "pe_p75": _f(row.pe_p75),
        "pe_percentile": row.pe_percentile,
        "pe_cross_percentile": row.pe_cross_percentile,
        "pb_median": _f(row.pb_median),
        "pb_p25": _f(row.pb_p25),
        "pb_p75": _f(row.pb_p75),
        "pb_percentile": row.pb_percentile,
        "pb_cross_percentile": row.pb_cross_percentile,
        "dv_median": _f(row.dv_median),
        "dv_percentile": row.dv_percentile,
        "loss_ratio": _f(row.loss_ratio),
        "amount_share": _f(row.amount_share),
        "amount_share_percentile": row.amount_share_percentile,
        "turnover_percentile": row.turnover_percentile,
        "ret20": _f(row.ret20),
        "ret20_percentile": row.ret20_percentile,
        "sentiment_percentile": row.sentiment_percentile,
        "crowding_score": row.crowding_score,
        "crowding_level": row.crowding_level,
        "main_net_inflow": _f(row.main_net_inflow),
        "main_net_inflow_5d": _f(row.main_net_inflow_5d),
        "etf_code": (etf or {}).get("etf_code"),
        "etf_name": (etf or {}).get("etf_name"),
        "etf_premium_rate": (etf or {}).get("etf_premium_rate"),
        "etf_aum": (etf or {}).get("etf_aum"),
        "etf_adv20": (etf or {}).get("etf_adv20"),
    }
    return payload


def _summary(rows: list[FactSectorValuationDaily]) -> dict:
    counts = {"过热": 0, "偏热": 0, "正常": 0, "偏冷": 0, "样本不足": 0}
    for row in rows:
        counts[row.crowding_level or "样本不足"] = counts.get(
            row.crowding_level or "样本不足", 0
        ) + 1
    member_sum = sum(int(row.member_count or 0) for row in rows)
    pe_sum = sum(int(row.valid_pe_count or 0) for row in rows)
    pb_sum = sum(int(row.valid_pb_count or 0) for row in rows)
    return {
        "total": len(rows),
        "hot": counts.get("过热", 0),
        "warm": counts.get("偏热", 0),
        "normal": counts.get("正常", 0),
        "cold": counts.get("偏冷", 0),
        "insufficient": counts.get("样本不足", 0),
        "pe_coverage": (pe_sum / member_sum) if member_sum else None,
        "pb_coverage": (pb_sum / member_sum) if member_sum else None,
    }


def _quality_warnings(summary: dict, stale: bool) -> list[str]:
    warnings: list[str] = []
    pe_coverage = summary.get("pe_coverage")
    pb_coverage = summary.get("pb_coverage")
    if pe_coverage is not None and pe_coverage < 0.5:
        warnings.append("PE 样本覆盖不足 50%，估值结论仅供参考")
    if pb_coverage is not None and pb_coverage < 0.5:
        warnings.append("PB 样本覆盖不足 50%，估值结论仅供参考")
    if stale:
        warnings.append("板块估值数据落后最新交易日，请检查 sector_valuation 任务")
    return warnings


async def list_crowding(
    db: AsyncSession,
    *,
    trade_date: date | None = None,
    sector_type: str = "all",
    sort: str = "crowding",
    order: str = "desc",
    limit: int = 100,
    offset: int = 0,
    search: str | None = None,
) -> dict:
    resolved = trade_date or await latest_valuation_date(db)
    if resolved is None:
        return {
            "trade_date": None,
            "count": 0,
            "items": [],
            "summary": _summary([]),
            "quality_warnings": ["还没有板块估值快照，请先运行 sector_valuation 任务"],
            "freshness": await get_freshness_items(db, CROWDING_DATASETS),
            "empty_reason": "no_sector_valuation",
        }

    latest = await latest_sector_date(db)
    stale = bool(latest and resolved < latest)
    stmt = select(FactSectorValuationDaily).where(
        FactSectorValuationDaily.trade_date == resolved
    )
    if sector_type in {"industry", "concept"}:
        stmt = stmt.where(FactSectorValuationDaily.sector_type == sector_type)
    if search:
        stmt = stmt.where(FactSectorValuationDaily.sector_name.ilike(f"%{search}%"))
    rows = list((await db.execute(stmt)).scalars().all())
    ordered = _sorted_rows(rows, sort, order)
    summary = _summary(rows)
    etf_info = await _load_etf_info(
        db, resolved, [row.sector_code for row in ordered[offset:offset + limit]]
    )
    items = [
        _serialize(row, etf_info.get(row.sector_code))
        for row in ordered[offset:offset + limit]
    ]
    return {
        "trade_date": resolved.isoformat(),
        "stale": stale,
        "count": len(ordered),
        "items": items,
        "summary": summary,
        "quality_warnings": _quality_warnings(summary, stale),
        "freshness": await get_freshness_items(db, CROWDING_DATASETS),
    }


async def crowding_detail(
    db: AsyncSession, sector_code: str, *, trade_date: date | None = None
) -> dict:
    resolved = trade_date or await latest_valuation_date(db)
    if resolved is None:
        raise NotFoundError(f"板块估值不存在: {sector_code}")

    row = (await db.execute(
        select(FactSectorValuationDaily).where(and_(
            FactSectorValuationDaily.sector_code == sector_code,
            FactSectorValuationDaily.trade_date <= resolved,
        )).order_by(FactSectorValuationDaily.trade_date.desc()).limit(1)
    )).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"板块估值不存在: {sector_code}")

    latest = await latest_sector_date(db)
    stale = bool(latest and row.trade_date < latest)
    etf = (await _load_etf_info(db, row.trade_date, [sector_code])).get(sector_code)
    history_rows = list((await db.execute(
        select(
            FactSectorValuationDaily.trade_date,
            FactSectorValuationDaily.pe_median,
            FactSectorValuationDaily.pb_median,
            FactSectorValuationDaily.dv_median,
            FactSectorValuationDaily.crowding_score,
            FactSectorValuationDaily.sentiment_percentile,
            FactSectorValuationDaily.amount_share,
        ).where(and_(
            FactSectorValuationDaily.sector_code == sector_code,
            FactSectorValuationDaily.trade_date <= row.trade_date,
        )).order_by(FactSectorValuationDaily.trade_date.desc()).limit(250)
    )).all())
    history_rows.reverse()
    return {
        "trade_date": row.trade_date.isoformat(),
        "stale": stale,
        "sector": _serialize(row, etf),
        "history": {
            "dates": [item[0].isoformat() for item in history_rows],
            "pe_median": [_f(item[1]) for item in history_rows],
            "pb_median": [_f(item[2]) for item in history_rows],
            "dv_median": [_f(item[3]) for item in history_rows],
            "crowding_score": [item[4] for item in history_rows],
            "sentiment_percentile": [item[5] for item in history_rows],
            "amount_share": [_f(item[6]) for item in history_rows],
        },
        "definitions": DEFINITIONS,
        "freshness": await get_freshness_items(db, CROWDING_DATASETS),
    }


__all__ = [
    "CROWDING_DATASETS",
    "crowding_detail",
    "latest_valuation_date",
    "list_crowding",
]
