"""指数拥挤度 DB 集成测试（需要 GFNA_TEST_DB=1 与已迁移的 _test 库）。"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import func, inspect, select

from app.compass import index_crowding
from app.db.models import (
    DimIndexMember,
    DimSectorMember,
    FactMarketDaily,
    FactSectorValuationDaily,
    FactStockDaily,
    MarketIndex,
    SectorScore,
)

pytestmark = pytest.mark.asyncio

DAY = date(2026, 11, 28)
INDEX_A = "sh000300"
INDEX_B = "sz399006"
STOCKS_A = [f"96{value:04d}" for value in range(1, 7)]
STOCKS_B = [f"95{value:04d}" for value in range(1, 7)]
PE_A = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0]
PE_B = [20.0, 30.0, 40.0, 50.0, 60.0, 70.0]


async def _require_table(db) -> None:
    exists = await db.run_sync(
        lambda session: inspect(session.connection()).has_table("dim_index_member")
    )
    if not exists:
        pytest.skip("gfna_test 尚未迁移 dim_index_member")


async def _seed(db, monkeypatch) -> None:
    async def _noop(*args, **kwargs):
        return 0

    # 指数日线补齐会访问外部源，集成测试只验证本地计算口径
    monkeypatch.setattr(index_crowding, "_ensure_extra_index_daily", _noop)

    db.add(FactMarketDaily(trade_date=DAY, amount=1.0e12))
    for index_code, name, stocks, pe_values, cap, amount in (
        (INDEX_A, "沪深300", STOCKS_A, PE_A, 1.0e9, 1.0e8),
        (INDEX_B, "创业板指", STOCKS_B, PE_B, 2.0e9, 2.0e8),
    ):
        for stock in stocks:
            db.add(DimIndexMember(
                index_code=index_code,
                stock_code=stock,
                effective_from=date(2000, 1, 1),
                effective_to=None,
                index_name=name,
                source="test",
            ))
        for offset in range(21):
            db.add(MarketIndex(
                index_code=index_code,
                trade_date=DAY - timedelta(days=20 - offset),
                index_name=name,
                close=100.0 + offset,
                src="test",
            ))
        # 前 3 只归属情绪 4.0 的行业，后 3 只归属情绪 8.0 的行业
        for sector_code, sentiment in (
            (f"TST_IND_{index_code}_1", 4.0),
            (f"TST_IND_{index_code}_2", 8.0),
        ):
            db.add(SectorScore(
                trade_date=DAY,
                sector_code=sector_code,
                sector_name=sector_code,
                technical_score=6.0,
                sentiment_score=sentiment,
                news_score=6.0,
                composite_score=6.0,
            ))
        for stock_index, stock in enumerate(stocks):
            pe = pe_values[stock_index]
            member_sector = (
                f"TST_IND_{index_code}_1" if stock_index < 3
                else f"TST_IND_{index_code}_2"
            )
            db.add(DimSectorMember(
                sector_code=member_sector,
                stock_code=stock,
                effective_from=date(2000, 1, 1),
                effective_to=None,
                sector_name=member_sector,
                sector_type="industry",
                is_partial=False,
            ))
            db.add(FactStockDaily(
                code=stock,
                trade_date=DAY,
                close=10.0,
                pe_ttm=pe,
                pb=pe / 10.0,
                dv_ttm=float(stock_index),
                float_cap=cap,
                turnover_rate=1.0 + stock_index,
                amount=amount,
                is_suspended=False,
                src="test",
            ))
    await db.flush()


async def test_compute_index_crowding_uses_sector_metric(db_session, monkeypatch) -> None:
    await _require_table(db_session)
    await _seed(db_session, monkeypatch)

    result = await index_crowding.compute_index_crowding(DAY, db_session)
    assert result["rows"] == 2
    assert result["failed"] == 0

    row = (await db_session.execute(
        select(FactSectorValuationDaily).where(
            FactSectorValuationDaily.trade_date == DAY,
            FactSectorValuationDaily.sector_code == INDEX_A,
        )
    )).scalar_one()
    assert row.sector_type == "index"
    assert row.sector_name == "沪深300"
    assert row.member_count == 6
    assert float(row.pe_median) == pytest.approx(35.0)
    assert float(row.pb_median) == pytest.approx(3.5)
    assert float(row.dv_median) == pytest.approx(2.5)
    assert float(row.amount_share) == pytest.approx(6.0e8 / 1.0e12, abs=1e-9)
    assert float(row.turnover_raw) == pytest.approx(3.5)
    assert float(row.sentiment_raw) == pytest.approx(6.0)
    assert float(row.ret20) == pytest.approx(20.0, abs=0.01)
    assert row.main_net_inflow is None
    assert row.main_net_inflow_5d is None
    # 只有单日历史，250 日分位样本不足 → 拥挤分无法计算
    assert row.pe_percentile is None
    assert row.crowding_score is None
    assert row.crowding_level == "样本不足"

    # 重复跑幂等
    before = (await db_session.execute(
        select(func.count()).select_from(FactSectorValuationDaily).where(
            FactSectorValuationDaily.trade_date == DAY
        )
    )).scalar()
    await index_crowding.compute_index_crowding(DAY, db_session)
    after = (await db_session.execute(
        select(func.count()).select_from(FactSectorValuationDaily).where(
            FactSectorValuationDaily.trade_date == DAY
        )
    )).scalar()
    assert after == before


async def test_compute_skips_index_without_members(db_session, monkeypatch) -> None:
    await _require_table(db_session)
    await _seed(db_session, monkeypatch)
    await db_session.execute(
        DimIndexMember.__table__.delete().where(
            DimIndexMember.index_code == INDEX_B
        )
    )

    async def _noop_collect(*args, **kwargs):
        return {"rows": 0, "failed": 0, "detail": {}, "quality_status": "ok"}

    monkeypatch.setattr(index_crowding, "collect_index_members", _noop_collect)
    result = await index_crowding.compute_index_crowding(DAY, db_session)
    assert result["rows"] == 1
    skipped = result["detail"]["skipped"]
    assert skipped == [{"index": INDEX_B, "reason": "成分有效样本不足"}]
