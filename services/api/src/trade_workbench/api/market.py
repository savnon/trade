from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.models import Bar, Security
from trade_workbench.domain.schemas import (
    BarRead,
    MarketBreadthRead,
    MarketMoverRead,
    MarketSnapshotRead,
    OldDuckHeadCandidateRead,
    SecurityRead,
)
from trade_workbench.ingest.service import IngestService
from trade_workbench.providers.akshare import AkShareProvider
from trade_workbench.repositories.market import MarketRepository

router = APIRouter(prefix="/api/v1", tags=["market"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.get("/securities", response_model=list[SecurityRead])
def list_securities(
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=6000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SecurityRead]:
    securities = MarketRepository(session).list_securities(limit=limit, offset=offset)
    return [SecurityRead.model_validate(security) for security in securities]


@router.get("/securities/{code}", response_model=SecurityRead)
def get_security(code: str, session: SessionDependency) -> SecurityRead:
    security = MarketRepository(session).get_security(code)
    if security is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="证券不存在")
    return SecurityRead.model_validate(security)


@router.get("/securities/{code}/bars", response_model=list[BarRead])
def get_security_bars(
    code: str,
    session: SessionDependency,
    period: str = "daily",
    end_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=600)] = 260,
) -> list[BarRead]:
    security = MarketRepository(session).get_security(code)
    if security is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="证券不存在")

    bars = _query_security_bars(session, security.id, period, end_date, limit)
    if not bars and end_date is not None:
        start = end_date - timedelta(days=365)
        IngestService(session).ingest_bars(AkShareProvider(), code, start, end_date, period=period)
        bars = _query_security_bars(session, security.id, period, end_date, limit)

    return [BarRead.model_validate(bar) for bar in bars]


@router.get("/market/movers/{trade_date}", response_model=MarketBreadthRead)
def get_market_movers(
    trade_date: date,
    session: SessionDependency,
    limit: Annotated[int, Query(ge=5, le=100)] = 30,
) -> MarketBreadthRead:
    start_at = datetime.combine(trade_date, time.min)
    end_at = datetime.combine(trade_date + timedelta(days=1), time.min)
    rows = session.execute(
        select(Bar, Security)
        .join(Security, Security.id == Bar.security_id)
        .where(Bar.period == "daily")
        .where(Bar.observed_at >= start_at)
        .where(Bar.observed_at < end_at)
    ).all()

    movers: list[MarketMoverRead] = []
    for bar, security in rows:
        prev_close = session.scalar(
            select(Bar.close)
            .where(Bar.security_id == security.id)
            .where(Bar.period == "daily")
            .where(Bar.observed_at < start_at)
            .order_by(desc(Bar.observed_at))
            .limit(1)
        )
        base = Decimal(prev_close) if prev_close is not None else Decimal(bar.open)
        change_pct = float(((Decimal(bar.close) - base) / base) * Decimal("100")) if base else 0.0
        amplitude_pct = (
            float(((Decimal(bar.high) - Decimal(bar.low)) / base) * Decimal("100")) if base else 0.0
        )
        movers.append(
            MarketMoverRead(
                security_code=security.code,
                security_name=security.name,
                sector=security.sector,
                trade_date=trade_date,
                open=bar.open,
                high=bar.high,
                low=bar.low,
                close=bar.close,
                prev_close=prev_close,
                change_pct=change_pct,
                amplitude_pct=amplitude_pct,
                volume=bar.volume,
                amount=bar.amount,
            )
        )

    up_count = sum(1 for item in movers if item.change_pct > 0)
    down_count = sum(1 for item in movers if item.change_pct < 0)
    flat_count = len(movers) - up_count - down_count
    return MarketBreadthRead(
        trade_date=trade_date,
        total=len(movers),
        up_count=up_count,
        down_count=down_count,
        flat_count=flat_count,
        above_5pct_count=sum(1 for item in movers if item.change_pct >= 5),
        below_minus_5pct_count=sum(1 for item in movers if item.change_pct <= -5),
        all_movers=sorted(movers, key=lambda item: item.security_code),
        top_gainers=sorted(movers, key=lambda item: item.change_pct, reverse=True)[:limit],
        top_losers=sorted(movers, key=lambda item: item.change_pct)[:limit],
        top_amount=sorted(movers, key=lambda item: item.amount, reverse=True)[:limit],
    )


@router.get("/market/patterns/old-duck-head", response_model=list[OldDuckHeadCandidateRead])
def scan_old_duck_head(
    session: SessionDependency,
    trade_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    lookback: Annotated[int, Query(ge=90, le=260)] = 160,
) -> list[OldDuckHeadCandidateRead]:
    final_date = trade_date or _latest_bar_date(session)
    if final_date is None:
        return []

    start_at = datetime.combine(final_date - timedelta(days=lookback * 2), time.min)
    end_at = datetime.combine(final_date + timedelta(days=1), time.min)
    rows = session.execute(
        select(Bar, Security)
        .join(Security, Security.id == Bar.security_id)
        .where(Bar.period == "daily")
        .where(Bar.observed_at >= start_at)
        .where(Bar.observed_at < end_at)
        .order_by(Bar.security_id.asc(), Bar.observed_at.asc())
    ).all()

    grouped: dict[int, tuple[Security, list[Bar]]] = {}
    for bar, security in rows:
        if security.id not in grouped:
            grouped[security.id] = (security, [])
        grouped[security.id][1].append(bar)

    candidates = [
        item
        for security, bars in grouped.values()
        if (item := _old_duck_head_candidate(security, bars[-lookback:], final_date)) is not None
    ]
    return sorted(candidates, key=lambda item: item.score, reverse=True)[:limit]


def _query_security_bars(
    session: Session,
    security_id: int,
    period: str,
    end_date: date | None,
    limit: int,
) -> list[Bar]:
    statement = (
        select(Bar)
        .where(Bar.security_id == security_id, Bar.period == period)
        .order_by(desc(Bar.observed_at))
        .limit(limit)
    )
    if end_date is not None:
        next_day = datetime.combine(end_date + timedelta(days=1), time.min)
        statement = statement.where(Bar.observed_at < next_day)

    bars = list(session.scalars(statement))
    bars.reverse()
    return bars


def _latest_bar_date(session: Session) -> date | None:
    statement = (
        select(Bar.observed_at)
        .where(Bar.period == "daily")
        .order_by(desc(Bar.observed_at))
        .limit(1)
    )
    value = session.scalar(statement)
    return value.date() if value else None


def _old_duck_head_candidate(
    security: Security,
    bars: list[Bar],
    trade_date: date,
) -> OldDuckHeadCandidateRead | None:
    if security.is_risk_warning or "ST" in security.name.upper():
        return None
    if len(bars) < 80 or bars[-1].observed_at.date() != trade_date:
        return None

    closes = [float(bar.close) for bar in bars]
    highs = [float(bar.high) for bar in bars]
    lows = [float(bar.low) for bar in bars]
    volumes = [float(bar.volume) for bar in bars]
    amounts = [float(bar.amount) for bar in bars]
    n = len(bars)

    ma5 = _ma(closes, 5)
    ma10 = _ma(closes, 10)
    ma20 = _ma(closes, 20)
    ma60 = _ma(closes, 60) if n >= 60 else None
    close = closes[-1]
    if close <= ma20 or ma5 < ma10 * 0.985 or ma10 < ma20 * 0.985:
        return None
    if ma60 is not None and ma20 < ma60 * 0.98:
        return None

    head_start = max(35, n - 60)
    head_end = n - 8
    if head_end <= head_start:
        return None
    head_idx = max(range(head_start, head_end), key=lambda idx: highs[idx])
    head_price = highs[head_idx]
    base_start = max(0, head_idx - 35)
    base_lows = lows[base_start:head_idx]
    if not base_lows:
        return None
    base_low = min(base_lows)
    impulse_return = ((head_price - base_low) / base_low) * 100 if base_low else 0
    if impulse_return < 18:
        return None

    pullback_lows = lows[head_idx + 1 :]
    if len(pullback_lows) < 5:
        return None
    pullback_low = min(pullback_lows)
    pullback_depth = ((head_price - pullback_low) / head_price) * 100 if head_price else 0
    if pullback_depth > 22 or pullback_low < ma20 * 0.9:
        return None

    distance_to_head = ((close - head_price) / head_price) * 100 if head_price else 0
    if distance_to_head < -9 or distance_to_head > 12:
        return None

    pullback_vol = _avg(volumes[head_idx + 1 : -1]) or 1
    impulse_vol = _avg(volumes[max(base_start, head_idx - 5) : head_idx + 1])
    current_vol = volumes[-1]
    volume_ratio = max(impulse_vol / pullback_vol, current_vol / pullback_vol)
    if volume_ratio < 1.08:
        return None
    if _avg(amounts[-5:]) < 30_000_000:
        return None

    recent_high = max(highs[-8:-1]) if n >= 9 else head_price
    stage = "突破鸭嘴" if close >= recent_high * 0.995 else "贴近鸭嘴"
    score = 0.0
    score += min(30, impulse_return)
    score += max(0, 24 - pullback_depth)
    score += max(0, 18 - abs(distance_to_head))
    score += min(18, volume_ratio * 6)
    if stage == "突破鸭嘴":
        score += 10
    if ma60 is not None and ma20 > ma60:
        score += 6

    reasons = [
        f"前期上攻 {impulse_return:.1f}%，满足鸭颈放量上行条件",
        f"冲高后回撤 {pullback_depth:.1f}%，未明显破坏中期结构",
        f"当前价距离鸭头 {distance_to_head:.1f}%，处于{stage}",
        f"量能相对整理期 {volume_ratio:.2f} 倍",
    ]
    return OldDuckHeadCandidateRead(
        security_code=security.code,
        security_name=security.name,
        sector=security.sector,
        trade_date=trade_date,
        close=bars[-1].close,
        score=round(score, 2),
        stage=stage,
        head_date=bars[head_idx].observed_at.date(),
        head_price=Decimal(str(round(head_price, 4))),
        pullback_low=Decimal(str(round(pullback_low, 4))),
        impulse_return_pct=round(impulse_return, 2),
        pullback_depth_pct=round(pullback_depth, 2),
        distance_to_head_pct=round(distance_to_head, 2),
        volume_ratio=round(volume_ratio, 2),
        ma5=Decimal(str(round(ma5, 4))),
        ma10=Decimal(str(round(ma10, 4))),
        ma20=Decimal(str(round(ma20, 4))),
        ma60=Decimal(str(round(ma60, 4))) if ma60 is not None else None,
        reasons=reasons,
    )


def _ma(values: list[float], period: int) -> float:
    return _avg(values[-period:])


def _avg(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


@router.get("/market/snapshots/{trade_date}", response_model=MarketSnapshotRead)
def get_market_snapshot(trade_date: date, session: SessionDependency) -> MarketSnapshotRead:
    snapshot = MarketRepository(session).get_market_snapshot(trade_date)
    if snapshot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="市场快照不存在")
    return MarketSnapshotRead.model_validate(snapshot)
