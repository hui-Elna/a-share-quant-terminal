"""板块拥挤度读取服务测试（需要 GFNA_TEST_DB=1 与已迁移的 _test 库）。"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import inspect

from app.compass import crowding as crowding_service
from app.compass.crowding import crowding_detail, list_crowding
from app.core.errors import NotFoundError
from app.db.models import (
    DimEtfSectorMap, FactEtfDaily, FactSectorDaily, FactSectorValuationDaily,
)

pytestmark = pytest.mark.asyncio

DAY = date(2026, 11, 28)
SECTOR_A = "TST_CROWD_A"
SECTOR_B = "TST_CROWD_B"
SECTOR_C = "TST_CROWD_C"
ETF = "TSTCETF"


async def _require_table(db) -> None:
    exists = await db.run_sync(
        lambda session: inspect(session.connection()).has_table(
            "fact_sector_valuation_daily"
        )
    )
    if not exists:
        pytest.skip("gfna_test 尚未迁移 fact_sector_valuation_daily")


def _row(
    sector: str,
    *,
    name: str,
    crowding: int | None,
    level: str,
    pe: float | None,
    pb: float | None,
    valid_pe: int,
    valid_pb: int,
) -> FactSectorValuationDaily:
    return FactSectorValuationDaily(
        trade_date=DAY,
        sector_code=sector,
        sector_name=name,
        sector_type="industry",
        member_count=10,
        valid_pe_count=valid_pe,
        valid_pb_count=valid_pb,
        pe_not_null_count=10,
        pe_median=pe,
        pe_p25=pe,
        pe_p75=pe,
        pb_median=pb,
        pb_p25=pb,
        pb_p75=pb,
        dv_median=1.0 if pe is not None else None,
        loss_ratio=0.1 if pe is not None else None,
        pe_percentile=80 if pe is not None else None,
        pe_cross_percentile=70 if pe is not None else None,
        pb_percentile=60 if pb is not None else None,
        pb_cross_percentile=50 if pb is not None else None,
        dv_percentile=40 if pe is not None else None,
        amount_share=0.01 if pe is not None else None,
        amount_share_percentile=90 if pe is not None else None,
        turnover_percentile=85 if pe is not None else None,
        ret20=12.0 if pe is not None else None,
        ret20_percentile=75 if pe is not None else None,
        sentiment_percentile=88 if pe is not None else None,
        crowding_score=crowding,
        crowding_level=level,
        main_net_inflow=-1.0e8 if pe is not None else None,
        main_net_inflow_5d=-2.0e8 if pe is not None else None,
    )


async def _seed(db) -> None:
    db.add_all([
        _row(SECTOR_A, name="拥挤板块", crowding=95, level="过热",
             pe=50.0, pb=5.0, valid_pe=8, valid_pb=9),
        _row(SECTOR_B, name="正常板块", crowding=50, level="正常",
             pe=20.0, pb=2.0, valid_pe=4, valid_pb=4),
        _row(SECTOR_C, name="样本不足板块", crowding=None, level="样本不足",
             pe=None, pb=None, valid_pe=0, valid_pb=0),
    ])
    db.add(FactSectorDaily(
        sector_code=SECTOR_A,
        trade_date=DAY,
        sector_name="拥挤板块",
        sector_type="industry",
        close=100.0,
        amount=1.0e9,
        turnover_rate=2.0,
        main_net_inflow=1.0e7,
        member_count=10,
    ))
    db.add(DimEtfSectorMap(
        sector_code=SECTOR_A,
        etf_code=ETF,
        etf_name="测试拥挤ETF",
        is_primary=True,
        valid_from=DAY - timedelta(days=10),
        source="test",
    ))
    db.add(FactEtfDaily(
        trade_date=DAY,
        etf_code=ETF,
        close=1.0,
        amount=1.0e8,
        aum=3.0e8,
        premium_rate=0.1,
        is_suspended=False,
    ))
    await db.flush()


async def test_crowding_list_without_decision_card(db_session, monkeypatch) -> None:
    await _require_table(db_session)
    await _seed(db_session)

    async def _current(_db) -> date:
        return DAY

    monkeypatch.setattr(crowding_service, "current_trade_date", _current)
    result = await list_crowding(db_session)
    assert result["trade_date"] == DAY.isoformat()
    assert result["count"] == 3
    assert [item["sector_code"] for item in result["items"]] == [
        SECTOR_A, SECTOR_B, SECTOR_C,
    ]
    assert result["items"][0]["etf_code"] == ETF
    assert result["items"][0]["etf_adv20"] == pytest.approx(1.0e8)
    assert result["summary"]["hot"] == 1
    assert result["summary"]["normal"] == 1
    assert result["summary"]["insufficient"] == 1
    assert result["summary"]["pe_coverage"] == pytest.approx(12 / 30)
    assert result["summary"]["amount_share_coverage"] == pytest.approx(2 / 3)
    assert result["summary"]["crowding_coverage"] == pytest.approx(2 / 3)
    assert result["quality_warnings"]


async def test_crowding_list_filters_search_and_pagination(db_session) -> None:
    await _require_table(db_session)
    await _seed(db_session)

    searched = await list_crowding(db_session, trade_date=DAY, search="拥挤")
    assert [item["sector_code"] for item in searched["items"]] == [SECTOR_A]

    concept = await list_crowding(db_session, trade_date=DAY, sector_type="concept")
    assert concept["items"] == []

    page = await list_crowding(db_session, trade_date=DAY, limit=1, offset=1)
    assert [item["sector_code"] for item in page["items"]] == [SECTOR_B]

    asc = await list_crowding(
        db_session, trade_date=DAY, sort="pe", order="asc"
    )
    assert [item["sector_code"] for item in asc["items"]][-1] == SECTOR_C


async def test_crowding_detail_returns_current_snapshot_only(db_session) -> None:
    await _require_table(db_session)
    await _seed(db_session)

    detail = await crowding_detail(db_session, SECTOR_A, trade_date=DAY)
    assert detail["sector"]["sector_code"] == SECTOR_A
    assert detail["trade_date"] == DAY.isoformat()
    assert "history" not in detail
    assert len(detail["definitions"]) == 6
    assert detail["stale"] is False

    with pytest.raises(NotFoundError):
        await crowding_detail(db_session, "NOT_EXISTS", trade_date=DAY)


async def test_crowding_is_current_only_and_does_not_fall_back(db_session) -> None:
    """当前交易日没有快照时返回空，不回退到上一交易日。"""
    await _require_table(db_session)
    await _seed(db_session)

    next_day = DAY + timedelta(days=1)
    listing = await list_crowding(db_session, trade_date=next_day)
    assert listing["trade_date"] == next_day.isoformat()
    assert listing["count"] == 0
    assert listing["items"] == []
    assert listing["empty_reason"] == "current_not_ready"
    assert listing["quality_warnings"]

    with pytest.raises(NotFoundError):
        await crowding_detail(db_session, SECTOR_A, trade_date=next_day)


async def test_index_rows_do_not_hijack_industry_date(db_session) -> None:
    """指数行只影响指数筛选，不能把行业视图带到没有行业快照的日期。"""
    await _require_table(db_session)
    await _seed(db_session)
    next_day = DAY + timedelta(days=1)
    index_row = _row(
        "TST_INDEX", name="测试指数", crowding=88, level="偏热",
        pe=18.0, pb=1.8, valid_pe=10, valid_pb=10,
    )
    index_row.sector_type = "index"
    index_row.trade_date = next_day
    db_session.add(index_row)
    await db_session.flush()

    industry = await list_crowding(
        db_session, trade_date=next_day, sector_type="industry"
    )
    assert industry["count"] == 0
    assert industry["empty_reason"] == "current_not_ready"

    index_list = await list_crowding(
        db_session, trade_date=next_day, sector_type="index"
    )
    assert [item["sector_code"] for item in index_list["items"]] == ["TST_INDEX"]

    previous = await list_crowding(db_session, trade_date=DAY, sector_type="industry")
    assert previous["count"] == 3


async def test_crowding_list_and_detail_support_index(db_session) -> None:
    """指数行与板块行同表展示，筛选与详情口径按 sector_type 切换。"""
    await _require_table(db_session)
    row = _row(
        "TST_INDEX", name="测试指数", crowding=88, level="偏热",
        pe=18.0, pb=1.8, valid_pe=10, valid_pb=10,
    )
    row.sector_type = "index"
    db_session.add(row)
    await db_session.flush()

    listing = await list_crowding(
        db_session, trade_date=DAY, sector_type="index"
    )
    assert [item["sector_code"] for item in listing["items"]] == ["TST_INDEX"]
    assert listing["items"][0]["sector_type"] == "index"

    industry = await list_crowding(
        db_session, trade_date=DAY, sector_type="industry"
    )
    assert industry["items"] == []

    detail = await crowding_detail(db_session, "TST_INDEX", trade_date=DAY)
    assert detail["sector"]["sector_type"] == "index"
    assert len(detail["definitions"]) == 6
    assert detail["definitions"][1]["note"].startswith("指数成分股")
