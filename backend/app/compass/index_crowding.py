"""指数拥挤度：成分采集、日线补齐、估值/拥挤度快照与回填。

口径与板块拥挤度保持一致：
- 估值 = 成分股 PE/PB/股息率按自由流通市值聚合；
- 情绪 = 成分股所属行业板块的 SectorScore.sentiment_score 按自由流通市值加权
  （个股 sentiment_score 目前为常量，无法用于分位）；
- 换手 = 成分股 turnover_rate 按自由流通市值加权（缺失时用成交量×收盘价/流通市值推导）；
- 成交占比 = 成分股成交额合计 / 全市场成交额；
- 20 日涨幅 = 指数收盘价；
- 250 日分位、60 个有效样本、0.30/0.30/0.20/0.20 拥挤分权重，与板块行完全一致。

已知边界：首版只保存最新指数成分并向前沿用，历史分位使用当前成分回溯，
存在幸存者偏差；指数行不提供主力资金流与 ETF 映射，对应列显示为空。
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.compass.constants import MIN_MEMBERS, SENTIMENT_MIN_SAMPLES, SENTIMENT_WINDOW
from app.compass.sector_valuation import (
    _crowding_level,
    _crowding_score,
    _cross_percentile,
    _f,
    _percentile_rank,
    aggregate_sector_valuation,
    effective_turnover,
    weighted_average,
)
from app.core import config
from app.core.errors import ProviderError
from app.core.logging import get_logger
from app.db.models import (
    DimIndexMember,
    DimSectorMember,
    FactMarketDaily,
    FactSectorValuationDaily,
    FactStockDaily,
    MarketIndex,
    SectorScore,
)
from app.ingest.akshare_normalize import _normalize_csi_index
from app.ingest.base import upsert_rows

logger = get_logger(__name__)

#: 指数拥挤度目标池：已在本系统日线表中的主流宽基/策略指数。
#: ``provider`` 指定成分首选源；中证官网口径更完整（沪深300/中证500 等），
#: 失败时自动回退另一源。
INDEX_CROWDING_MAP: dict[str, dict[str, str]] = {
    "sh000300": {"name": "沪深300", "symbol": "000300", "provider": "csindex"},
    "sh000905": {"name": "中证500", "symbol": "000905", "provider": "csindex"},
    "sh000001": {"name": "上证指数", "symbol": "000001"},
    "sz399006": {"name": "创业板指", "symbol": "399006"},
    "sh000688": {"name": "科创50", "symbol": "000688", "provider": "csindex"},
    "sh000922": {"name": "中证红利", "symbol": "000922", "provider": "csindex"},
    "sz399673": {"name": "创业板50", "symbol": "399673"},
    "H30269": {"name": "红利低波50", "symbol": "H30269", "provider": "csindex"},
    "930955": {"name": "红利低波100", "symbol": "930955", "provider": "csindex"},
}

#: 红利低波100 不在常规 style_indices 中，由指数拥挤度任务补齐日线。
EXTRA_DAILY_INDEXES = {"930955": "红利低波100"}

#: 东财指数 K 线的 secid（中证自编指数用市场号 2）。
EM_INDEX_SECIDS = {"930955": "2.930955"}
EM_INDEX_KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"

INITIAL_MEMBER_FROM = date(2000, 1, 1)
LOOKBACK_DAYS = 400
WINDOW_DAYS = SENTIMENT_WINDOW
MIN_PERCENTILE_SAMPLES = max(60, SENTIMENT_MIN_SAMPLES)


def _with_current(history: list[float], current: float | None) -> list[float]:
    if current is None:
        return history[-WINDOW_DAYS:]
    return (history + [current])[-WINDOW_DAYS:]


def index_return_20(closes: list[Any]) -> float | None:
    values = [value for value in (_f(item) for item in closes) if value is not None]
    if len(values) < 21:
        return None
    base = values[-21]
    if base is None or base <= 0:
        return None
    return round((values[-1] / base - 1) * 100, 4)


def parse_constituents(frame: Any) -> list[str]:
    """解析指数成分代码；兼容新浪 ``品种代码`` 与中证 ``成分券代码`` 列。"""
    if frame is None or getattr(frame, "empty", True):
        return []
    codes: set[str] = set()
    for row in frame.to_dict("records"):
        raw = (
            row.get("品种代码") or row.get("成分券代码")
            or row.get("代码") or row.get("symbol")
        )
        if raw is None:
            continue
        text = str(raw).strip()
        if text.endswith(".0"):
            text = text[:-2]
        digits = "".join(ch for ch in text if ch.isdigit())
        if len(digits) == 6:
            codes.add(digits)
    return sorted(codes)


async def _fetch_constituents(
    symbol: str, preferred: str = "sina"
) -> tuple[list[str], str]:
    """按首选源抓取成分，失败回退另一源；返回 (代码列表, 数据源)。"""
    import akshare as ak

    providers = {
        "sina": ak.index_stock_cons,
        "csindex": ak.index_stock_cons_csindex,
    }
    order = [preferred, *[name for name in providers if name != preferred]]
    last_error = "空表"
    for source in order:
        fetcher = providers[source]
        for attempt in range(1, 3):
            try:
                frame = await asyncio.to_thread(fetcher, symbol=symbol)
                codes = parse_constituents(frame)
                if len(codes) >= MIN_MEMBERS:
                    return codes, source
                last_error = f"{source} 成分不足: {len(codes)}"
            except Exception as exc:  # noqa: BLE001 —— 外部源偶发连接重置
                last_error = f"{source} {type(exc).__name__}: {exc}"
            if attempt < 2:
                await asyncio.sleep(attempt)
    raise ProviderError(f"指数 {symbol} 成分获取失败: {last_error}")


async def collect_index_members(
    trade_date: date, db: AsyncSession
) -> dict[str, Any]:
    """采集当前成分并写 SCD2；单个指数失败不影响其他指数。"""
    fetched: dict[str, tuple[list[str], str]] = {}
    failed: list[dict] = []
    for code, meta in INDEX_CROWDING_MAP.items():
        try:
            fetched[code] = await _fetch_constituents(
                meta["symbol"], meta.get("provider", "sina")
            )
        except Exception as exc:  # noqa: BLE001
            failed.append({"index": code, "error": f"{type(exc).__name__}: {exc}"})
            logger.warning("指数成分获取失败 %s：%s", code, exc)

    added = 0
    closed = 0
    for code, (codes, source) in fetched.items():
        name = INDEX_CROWDING_MAP[code]["name"]
        active = set((await db.execute(
            select(DimIndexMember.stock_code).where(and_(
                DimIndexMember.index_code == code,
                DimIndexMember.effective_to.is_(None),
            ))
        )).scalars().all())
        new_codes = set(codes)
        removed = active - new_codes
        if removed:
            closed += len(removed)
            await db.execute(
                update(DimIndexMember)
                .where(and_(
                    DimIndexMember.index_code == code,
                    DimIndexMember.stock_code.in_(removed),
                    DimIndexMember.effective_to.is_(None),
                ))
                .values(effective_to=trade_date)
            )
        new = new_codes - active
        if new:
            effective_from = INITIAL_MEMBER_FROM if not active else trade_date
            rows = [
                {
                    "index_code": code,
                    "stock_code": stock_code,
                    "effective_from": effective_from,
                    "effective_to": None,
                    "index_name": name,
                    "source": source,
                }
                for stock_code in sorted(new)
            ]
            added += await upsert_rows(
                db, DimIndexMember, rows,
                ["index_code", "stock_code", "effective_from"],
            )
    await db.flush()
    return {
        "rows": added + closed,
        "failed": len(failed),
        "detail": {
            "task": "index_members",
            "trade_date": trade_date.isoformat(),
            "indices": len(fetched),
            "added": added,
            "closed": closed,
            "failed_indices": failed,
        },
        "quality_status": "ok" if not failed else "stale",
    }


async def _fetch_em_index_daily(
    code: str, name: str, start: date, end: date
) -> list[dict]:
    """东财指数日线；中证官网不可达时的主通道（只需收盘价也能算 20 日涨幅）。"""
    import requests

    def _call() -> dict:
        response = requests.get(
            EM_INDEX_KLINE_URL,
            params={
                "secid": EM_INDEX_SECIDS[code],
                "fields1": "f1,f2,f3,f4,f5,f6",
                "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
                "klt": "101",
                "fqt": "0",
                "beg": start.strftime("%Y%m%d"),
                "end": end.strftime("%Y%m%d"),
            },
            headers={
                "User-Agent": config.HTTP_USER_AGENT,
                "Referer": "https://quote.eastmoney.com/",
            },
            timeout=config.FETCH_TIMEOUT_SEC,
        )
        response.raise_for_status()
        return response.json()

    payload = await asyncio.to_thread(_call)
    data = (payload or {}).get("data") or {}
    rows: list[dict] = []
    previous_close: float | None = None
    for line in data.get("klines") or []:
        parts = str(line).split(",")
        if len(parts) < 9:
            continue
        close = _f(parts[2])
        rows.append({
            "index_code": code,
            "trade_date": date.fromisoformat(parts[0]),
            "index_name": data.get("name") or name,
            "open": _f(parts[1]),
            "close": close,
            "high": _f(parts[3]),
            "low": _f(parts[4]),
            "volume": int(float(parts[5])) if _f(parts[5]) is not None else None,
            "amount": _f(parts[6]),
            "pct_chg": _f(parts[8]),
            "pre_close": previous_close,
            "src": "eastmoney",
        })
        previous_close = close
    return rows


async def _ensure_extra_index_daily(
    db: AsyncSession, start: date, end: date
) -> int:
    """补齐 930955 等不在常规链路中的指数日线；失败不影响已有指数。"""
    written = 0
    for code, name in EXTRA_DAILY_INDEXES.items():
        latest = (await db.execute(
            select(func.max(MarketIndex.trade_date)).where(
                MarketIndex.index_code == code
            )
        )).scalar()
        if latest is not None and latest >= end:
            continue
        # 首次补齐或日更断层时，一次拉够 250 日分位所需的历史，避免每天只补一根。
        fetch_start = (
            latest + timedelta(days=1)
            if latest is not None
            else max(start, end - timedelta(days=LOOKBACK_DAYS))
        )
        rows: list[dict] = []
        if code in EM_INDEX_SECIDS:
            try:
                rows = await _fetch_em_index_daily(code, name, fetch_start, end)
            except Exception as exc:  # noqa: BLE001
                logger.warning("东财指数日线失败 %s：%s，回退中证", code, exc)
        if not rows:
            try:
                import akshare as ak

                raw = await asyncio.to_thread(
                    ak.stock_zh_index_hist_csindex,
                    symbol=code,
                    start_date=fetch_start.strftime("%Y%m%d"),
                    end_date=end.strftime("%Y%m%d"),
                )
                frame = _normalize_csi_index(raw, code, name)
                if frame.empty:
                    logger.warning("指数日线为空 %s %s~%s", code, fetch_start, end)
                    continue
                rows = frame.to_dict("records")
                for row in rows:
                    row["src"] = "csindex"
            except Exception as exc:  # noqa: BLE001
                logger.warning("指数日线补齐失败 %s：%s", code, exc)
                continue
        written += await upsert_rows(
            db, MarketIndex, rows, ["index_code", "trade_date"]
        )
    return written


async def _load_members(
    db: AsyncSession, trade_date: date, codes: list[str]
) -> dict[str, list[str]]:
    rows = (await db.execute(
        select(DimIndexMember.index_code, DimIndexMember.stock_code).where(and_(
            DimIndexMember.index_code.in_(codes),
            DimIndexMember.effective_from <= trade_date,
            or_(
                DimIndexMember.effective_to.is_(None),
                DimIndexMember.effective_to > trade_date,
            ),
        ))
    )).all()
    grouped: dict[str, list[str]] = defaultdict(list)
    for code, stock_code in rows:
        grouped[code].append(stock_code)
    return grouped


async def _load_stock_metrics(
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


async def _load_member_sentiment(
    db: AsyncSession, trade_date: date, codes: list[str]
) -> dict[str, float]:
    """成分股情绪：取所属行业板块当日的 SectorScore.sentiment_score。

    与板块拥挤度使用同一情绪源（个股 ``fact_stock_score_daily.sentiment_score``
    当前为常量 5.0，直接聚合会得到无意义的 100 分位）。一只股票若属于多个行业，
    取这些行业情绪分的等权平均；行业情绪缺失时不回退常量。
    """
    if not codes:
        return {}
    member_rows = (await db.execute(
        select(DimSectorMember.stock_code, DimSectorMember.sector_code).where(and_(
            DimSectorMember.stock_code.in_(codes),
            DimSectorMember.sector_type == "industry",
            DimSectorMember.effective_from <= trade_date,
            or_(
                DimSectorMember.effective_to.is_(None),
                DimSectorMember.effective_to > trade_date,
            ),
        ))
    )).all()
    sector_codes = sorted({row[1] for row in member_rows})
    if not sector_codes:
        return {}
    scores = {
        sector_code: value
        for sector_code, raw in (await db.execute(
            select(SectorScore.sector_code, SectorScore.sentiment_score).where(and_(
                SectorScore.sector_code.in_(sector_codes),
                SectorScore.trade_date == trade_date,
            ))
        )).all()
        if (value := _f(raw)) is not None
    }
    grouped: dict[str, list[float]] = defaultdict(list)
    for stock_code, sector_code in member_rows:
        value = scores.get(sector_code)
        if value is not None:
            grouped[stock_code].append(value)
    return {
        stock_code: round(sum(values) / len(values), 4)
        for stock_code, values in grouped.items()
    }


async def _load_history(
    db: AsyncSession, trade_date: date, codes: list[str]
) -> dict[str, dict[str, list[float]]]:
    start = trade_date - timedelta(days=LOOKBACK_DAYS)
    rows = (await db.execute(
        select(
            FactSectorValuationDaily.sector_code,
            FactSectorValuationDaily.pe_median,
            FactSectorValuationDaily.pb_median,
            FactSectorValuationDaily.dv_median,
            FactSectorValuationDaily.amount_share,
            FactSectorValuationDaily.turnover_raw,
            FactSectorValuationDaily.ret20,
            FactSectorValuationDaily.sentiment_raw,
        ).where(and_(
            FactSectorValuationDaily.sector_type == "index",
            FactSectorValuationDaily.sector_code.in_(codes),
            FactSectorValuationDaily.trade_date < trade_date,
            FactSectorValuationDaily.trade_date >= start,
        )).order_by(FactSectorValuationDaily.trade_date)
    )).all()
    history: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: {
            "pe": [], "pb": [], "dv": [], "amount_share": [],
            "turnover": [], "ret20": [], "sentiment": [],
        }
    )
    for code, pe, pb, dv, amount_share, turnover, ret20, sentiment in rows:
        for key, raw in (
            ("pe", pe), ("pb", pb), ("dv", dv), ("amount_share", amount_share),
            ("turnover", turnover), ("ret20", ret20), ("sentiment", sentiment),
        ):
            value = _f(raw)
            if value is not None:
                history[code][key].append(value)
    return history


async def compute_index_crowding(
    trade_date: date,
    db: AsyncSession,
    *,
    bootstrap_members: bool = True,
    ensure_extra_daily: bool = True,
) -> dict[str, Any]:
    """计算指定交易日的指数拥挤度并 upsert 到统一估值表。"""
    if ensure_extra_daily:
        await _ensure_extra_index_daily(db, trade_date, trade_date)
    codes = list(INDEX_CROWDING_MAP)
    # 只需 20 日涨幅所需的近端收盘价；避免回填时逐日拉取指数全历史。
    index_rows = (await db.execute(
        select(
            MarketIndex.index_code,
            MarketIndex.trade_date,
            MarketIndex.close,
        ).where(and_(
            MarketIndex.index_code.in_(codes),
            MarketIndex.trade_date <= trade_date,
            MarketIndex.trade_date >= trade_date - timedelta(days=60),
        )).order_by(MarketIndex.trade_date)
    )).all()
    by_index: dict[str, list] = defaultdict(list)
    for row in index_rows:
        by_index[row.index_code].append(row)
    current = {
        code: rows[-1]
        for code, rows in by_index.items()
        if rows and rows[-1].trade_date == trade_date
    }
    if not current:
        return {
            "rows": 0,
            "failed": 0,
            "detail": {"task": "index_crowding", "skipped": "no_index_daily"},
            "quality_status": "ok",
        }

    members = await _load_members(db, trade_date, list(current))
    # 首次运行/新增指数时自举成分，避免指数拥挤度因周更任务尚未执行而长期为空。
    # 历史回填由 backfill 统一自举一次，避免逐日重复访问外部源。
    if bootstrap_members and any(not members.get(code) for code in current):
        collected = await collect_index_members(trade_date, db)
        if collected.get("rows"):
            logger.info("指数成分自举完成 rows=%s", collected.get("rows"))
        members = await _load_members(db, trade_date, list(current))
    stock_codes = sorted({code for values in members.values() for code in values})
    stocks = await _load_stock_metrics(db, trade_date, stock_codes)
    sentiments = await _load_member_sentiment(db, trade_date, stock_codes)
    market_amount = _f((await db.execute(
        select(FactMarketDaily.amount).where(
            FactMarketDaily.trade_date == trade_date
        )
    )).scalar())
    history = await _load_history(db, trade_date, list(current))

    candidates: list[dict] = []
    skipped: list[dict] = []
    for code, index_row in current.items():
        member_codes = members.get(code, [])
        member_stocks = [
            stocks[stock_code]
            for stock_code in member_codes
            if stock_code in stocks
        ]
        agg = aggregate_sector_valuation(member_stocks)
        if agg["member_count"] < MIN_MEMBERS:
            skipped.append({"index": code, "reason": "成分有效样本不足"})
            continue

        amount_sum = sum(
            value for value in (
                _f(stock.get("amount")) for stock in member_stocks
            ) if value is not None
        )
        amount_share = (
            round(amount_sum / market_amount, 6)
            if amount_sum and market_amount and market_amount > 0
            else None
        )
        turnover_raw = weighted_average([
            (effective_turnover(stock), stock.get("float_cap"))
            for stock in member_stocks
        ])
        sentiment_raw = weighted_average([
            (sentiments.get(stock_code), stocks[stock_code].get("float_cap"))
            for stock_code in member_codes
            if stock_code in stocks
        ])
        closes = [row.close for row in by_index[code] if row.close is not None]
        ret20 = index_return_20([_f(value) for value in closes])
        pe_history = history[code]["pe"]
        pb_history = history[code]["pb"]
        dv_history = history[code]["dv"]
        amount_history = history[code]["amount_share"]
        turnover_history = history[code]["turnover"]
        ret20_history = history[code]["ret20"]
        sentiment_history = history[code]["sentiment"]
        pe = _f(agg["pe_median"])
        pb = _f(agg["pb_median"])
        dv = _f(agg["dv_median"])
        candidates.append({
            "trade_date": trade_date,
            "sector_code": code,
            "sector_name": INDEX_CROWDING_MAP[code]["name"],
            "sector_type": "index",
            "member_count": agg["member_count"],
            "valid_pe_count": agg["valid_pe_count"],
            "valid_pb_count": agg["valid_pb_count"],
            "pe_not_null_count": agg["pe_not_null_count"],
            "pe_median": pe,
            "pe_p25": agg["pe_p25"],
            "pe_p75": agg["pe_p75"],
            "pb_median": pb,
            "pb_p25": agg["pb_p25"],
            "pb_p75": agg["pb_p75"],
            "dv_median": dv,
            "loss_ratio": agg["loss_ratio"],
            "pe_percentile": _percentile_rank(
                _with_current(pe_history, pe), pe
            ),
            "pb_percentile": _percentile_rank(
                _with_current(pb_history, pb), pb
            ),
            "dv_percentile": _percentile_rank(
                _with_current(dv_history, dv), dv
            ),
            "amount_share": amount_share,
            "amount_share_percentile": _percentile_rank(
                _with_current(amount_history, amount_share), amount_share
            ),
            "turnover_raw": turnover_raw,
            "turnover_percentile": _percentile_rank(
                _with_current(turnover_history, turnover_raw), turnover_raw
            ),
            "ret20": ret20,
            "ret20_percentile": _percentile_rank(
                _with_current(ret20_history, ret20), ret20
            ),
            "sentiment_raw": sentiment_raw,
            "sentiment_percentile": _percentile_rank(
                _with_current(sentiment_history, sentiment_raw), sentiment_raw
            ),
            "main_net_inflow": None,
            "main_net_inflow_5d": None,
            "computed_at": datetime.now(timezone.utc),
        })

    pe_values = [item["pe_median"] for item in candidates]
    pb_values = [item["pb_median"] for item in candidates]
    rows: list[dict] = []
    for item in candidates:
        score = _crowding_score({
            "sentiment": (item["sentiment_percentile"], 0.30),
            "amount_share": (item["amount_share_percentile"], 0.30),
            "turnover": (item["turnover_percentile"], 0.20),
            "ret20": (item["ret20_percentile"], 0.20),
        })
        rows.append({
            **item,
            "pe_cross_percentile": _cross_percentile(pe_values, item["pe_median"]),
            "pb_cross_percentile": _cross_percentile(pb_values, item["pb_median"]),
            "crowding_score": score,
            "crowding_level": _crowding_level(score),
        })

    if rows:
        from sqlalchemy.dialects.postgresql import insert as pg_insert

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
            "task": "index_crowding",
            "trade_date": trade_date.isoformat(),
            "indices": len(rows),
            "skipped": skipped,
        },
        "quality_status": "ok",
    }


async def backfill_index_crowding(
    start: date, end: date, db: AsyncSession
) -> dict[str, Any]:
    """按交易日升序回填；单日 savepoint 隔离，失败不阻断后续日期。"""
    await _ensure_extra_index_daily(db, start, end)
    existing = await _load_members(db, end, list(INDEX_CROWDING_MAP))
    if any(not existing.get(code) for code in INDEX_CROWDING_MAP):
        try:
            await collect_index_members(end, db)
        except Exception:  # noqa: BLE001 —— 成分自举失败时仍可回填已有指数
            logger.warning("回填前指数成分自举失败，缺失指数将跳过", exc_info=True)
    dates = (await db.execute(
        select(FactStockDaily.trade_date).where(and_(
            FactStockDaily.trade_date >= start,
            FactStockDaily.trade_date <= end,
        )).distinct().order_by(FactStockDaily.trade_date)
    )).scalars().all()
    total_rows = 0
    failed: list[dict] = []
    for index, day in enumerate(dates, start=1):
        try:
            async with db.begin_nested():
                result = await compute_index_crowding(
                    day, db, bootstrap_members=False, ensure_extra_daily=False
                )
            total_rows += int(result.get("rows") or 0)
        except Exception as exc:  # noqa: BLE001
            failed.append({
                "trade_date": day.isoformat(),
                "error": f"{type(exc).__name__}: {exc}",
            })
            logger.warning("指数拥挤度回填失败 date=%s：%s", day, exc)
        if index % 20 == 0:
            await db.commit()
    await db.commit()
    return {
        "rows": total_rows,
        "failed": len(failed),
        "detail": {
            "task": "index_crowding",
            "start": start.isoformat(),
            "end": end.isoformat(),
            "days": len(dates),
            "failed_dates": failed[:50],
        },
        "quality_status": "ok" if not failed else "stale",
    }


__all__ = [
    "INDEX_CROWDING_MAP",
    "backfill_index_crowding",
    "collect_index_members",
    "compute_index_crowding",
    "effective_turnover",
    "index_return_20",
    "parse_constituents",
    "weighted_average",
]
