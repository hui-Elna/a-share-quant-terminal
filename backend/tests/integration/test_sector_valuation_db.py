"""板块估值/拥挤度 DB 集成测试。

需要 GFNA_TEST_DB=1 与已迁移的独立 _test 数据库。
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import delete, func, inspect, select, update

from app.compass.sector_valuation import (
    backfill_sector_valuation,
    compute_sector_valuation,
    market_amount_for,
)
from app.db.models import (
    DimSectorMember, FactMarketDaily, FactSectorDaily,
    FactSectorValuationDaily, FactStockDaily, SectorScore,
)

pytestmark = pytest.mark.asyncio

START = date(2026, 1, 1)
DAYS = 70
LAST = START + timedelta(days=DAYS - 1)
SECTOR_A = "TST_VAL_A"
SECTOR_B = "TST_VAL_B"
SECTOR_C = "TST_VAL_C"

# A 的前 6 只长期有效；第 7 只 extreme 成分在第 11 天移除，用来验证 SCD2
STOCKS_A = [f"99{i:04d}" for i in range(1, 8)]
STOCKS_B = [f"98{i:04d}" for i in range(1, 7)]
STOCKS_C = [f"97{i:04d}" for i in range(1, 5)]

PE_A = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0]
PE_B = [15.0, 25.0, 35.0, 45.0, 55.0, 65.0]
PE_C = [10.0, 20.0, 30.0, 40.0]


def _add_member(db, sector: str, stock: str, effective_to: date | None = None) -> None:
    db.add(DimSectorMember(
        sector_code=sector,
        stock_code=stock,
        effective_from=START,
        effective_to=effective_to,
        sector_name=f"测试板块{sector}",
        sector_type="industry",
        is_partial=False,
    ))


async def _require_table(db) -> None:
    exists = await db.run_sync(
        lambda session: inspect(session.connection()).has_table(
            "fact_sector_valuation_daily"
        )
    )
    if not exists:
        pytest.skip("gfna_test 尚未迁移 fact_sector_valuation_daily")


async def _seed(db) -> None:
    for sector in (SECTOR_A, SECTOR_B, SECTOR_C):
        for stock in {
            SECTOR_A: STOCKS_A,
            SECTOR_B: STOCKS_B,
            SECTOR_C: STOCKS_C,
        }[sector]:
            effective_to = (
                START + timedelta(days=10)
                if sector == SECTOR_A and stock == STOCKS_A[-1]
                else None
            )
            _add_member(db, sector, stock, effective_to)

    for index in range(DAYS):
        day = START + timedelta(days=index)
        db.add(FactMarketDaily(trade_date=day, amount=1.0e12))
        for sector in (SECTOR_A, SECTOR_B, SECTOR_C):
            db.add(FactSectorDaily(
                sector_code=sector,
                trade_date=day,
                sector_name=f"测试板块{sector}",
                sector_type="industry",
                close=100.0 + index,
                amount=1.0e9,
                turnover_rate=2.0,
                main_net_inflow=1.0e7,
                member_count=len(STOCKS_A if sector == SECTOR_A else STOCKS_B if sector == SECTOR_B else STOCKS_C),
            ))
            db.add(SectorScore(
                trade_date=day,
                sector_code=sector,
                sector_name=f"测试板块{sector}",
                technical_score=7.0,
                sentiment_score=5.0 + (index % 5),
                news_score=6.0,
                composite_score=6.0,
            ))

        for stock_index, stock in enumerate(STOCKS_A):
            pe = 9999.0 if stock_index == len(STOCKS_A) - 1 else PE_A[stock_index]
            db.add(FactStockDaily(
                code=stock,
                trade_date=day,
                close=10.0,
                pe_ttm=pe,
                pb=pe / 10.0,
                dv_ttm=float(stock_index),
                amount=1.0e8,
                is_suspended=False,
                src="test",
            ))
        for stock_index, stock in enumerate(STOCKS_B):
            db.add(FactStockDaily(
                code=stock,
                trade_date=day,
                close=10.0,
                pe_ttm=PE_B[stock_index],
                pb=PE_B[stock_index] / 10.0,
                dv_ttm=float(stock_index),
                amount=1.0e8,
                is_suspended=False,
                src="test",
            ))
        for stock_index, stock in enumerate(STOCKS_C):
            db.add(FactStockDaily(
                code=stock,
                trade_date=day,
                close=10.0,
                pe_ttm=PE_C[stock_index],
                pb=PE_C[stock_index] / 10.0,
                dv_ttm=float(stock_index),
                amount=1.0e8,
                is_suspended=False,
                src="test",
            ))
    await db.flush()


async def test_backfill_sector_valuation_aggregates_and_is_idempotent(db_session) -> None:
    await _require_table(db_session)
    await _seed(db_session)

    result = await backfill_sector_valuation(START, LAST, db_session)
    assert result["failed"] == 0
    assert result["rows"] == DAYS * 2  # C 只有 4 只成分，按规则跳过

    row = (await db_session.execute(
        select(FactSectorValuationDaily).where(
            FactSectorValuationDaily.trade_date == LAST,
            FactSectorValuationDaily.sector_code == SECTOR_A,
        )
    )).scalar_one()
    # 第 7 只 extreme 成分在第 11 天移除，最后一天只统计 6 只
    assert row.member_count == 6
    assert row.valid_pe_count == 6
    assert float(row.pe_median) == pytest.approx(35.0)
    assert float(row.pe_p25) == pytest.approx(22.5)
    assert float(row.pe_p75) == pytest.approx(47.5)
    assert float(row.pb_median) == pytest.approx(3.5)
    assert float(row.dv_median) == pytest.approx(2.5)
    assert float(row.loss_ratio) == pytest.approx(0.0)
    assert float(row.amount_share) == pytest.approx(0.001, abs=1e-6)
    assert row.pe_percentile is not None
    assert row.pe_cross_percentile is None  # 只有 2 个有效板块，横截面样本不足
    assert float(row.ret20) == pytest.approx(13.4228, abs=0.01)
    assert float(row.main_net_inflow_5d) == pytest.approx(5.0e7)
    assert row.crowding_level in {"过热", "偏热", "正常", "偏冷", "样本不足"}

    # C 只有 4 只成分，按 F13 跳过
    count_c = (await db_session.execute(
        select(func.count()).select_from(FactSectorValuationDaily).where(
            FactSectorValuationDaily.sector_code == SECTOR_C
        )
    )).scalar()
    assert count_c == 0

    before = (await db_session.execute(
        select(func.count()).select_from(FactSectorValuationDaily)
    )).scalar()
    await compute_sector_valuation(LAST, db_session)
    after = (await db_session.execute(
        select(func.count()).select_from(FactSectorValuationDaily)
    )).scalar()
    assert after == before


async def test_single_day_without_history_has_null_percentiles(db_session) -> None:
    await _require_table(db_session)
    await _seed(db_session)
    await db_session.execute(
        delete(FactSectorDaily).where(FactSectorDaily.trade_date < LAST)
    )
    await db_session.execute(
        delete(SectorScore).where(SectorScore.trade_date < LAST)
    )
    await db_session.execute(
        delete(FactMarketDaily).where(FactMarketDaily.trade_date < LAST)
    )
    await db_session.flush()
    result = await compute_sector_valuation(LAST, db_session)
    assert result["rows"] == 2
    row = (await db_session.execute(
        select(FactSectorValuationDaily).where(
            FactSectorValuationDaily.trade_date == LAST,
            FactSectorValuationDaily.sector_code == SECTOR_A,
        )
    )).scalar_one()
    assert row.pe_percentile is None
    assert row.pb_percentile is None
    assert row.dv_percentile is None
    assert row.amount_share_percentile is None
    assert row.turnover_percentile is None
    assert row.ret20_percentile is None
    assert row.sentiment_percentile is None
    assert row.crowding_score is None
    assert row.crowding_level == "样本不足"


async def test_market_amount_falls_back_to_stock_sum(db_session) -> None:
    """当日市场级成交额尚未落库时，用个股成交额合计兜底，避免拥挤分整列变空。"""
    await _require_table(db_session)
    await _seed(db_session)
    await db_session.execute(
        delete(FactMarketDaily).where(FactMarketDaily.trade_date == LAST)
    )
    await db_session.execute(
        update(FactSectorDaily)
        .where(FactSectorDaily.trade_date == LAST)
        .values(amount=None)
    )
    await db_session.flush()

    # A 7 只 + B 6 只 + C 4 只，每只 1e8
    assert await market_amount_for(db_session, LAST) == pytest.approx(1.7e9)

    result = await compute_sector_valuation(LAST, db_session)
    assert result["rows"] == 2
    row = (await db_session.execute(
        select(FactSectorValuationDaily).where(
            FactSectorValuationDaily.trade_date == LAST,
            FactSectorValuationDaily.sector_code == SECTOR_A,
        )
    )).scalar_one()
    # A 当日 6 只有效成分 × 1e8 / 17 只合计
    assert row.amount_share is not None
    assert float(row.amount_share) == pytest.approx(6.0e8 / 1.7e9, abs=1e-6)
    assert row.amount_share_percentile is not None
    assert row.crowding_score is not None
