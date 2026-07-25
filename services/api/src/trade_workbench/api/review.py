"""M2 市场复盘 API 端点。

DESIGN.md 8: /sectors/{date}, /market/snapshots/{date}（已有）, 涨停事件查询。
"""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.models import (
    Bar,
    Candidate,
    LimitEvent,
    LimitEventType,
    MarketSnapshot,
    NewsEvent,
    SectorSnapshot,
    Security,
)
from trade_workbench.domain.schemas import (
    LimitEventRead,
    MarketReviewResponse,
    MarketSnapshotRead,
    ReviewDateRead,
    ReviewHistoryItem,
    SectorSnapshotRead,
)
from trade_workbench.providers.akshare import AkShareProvider
from trade_workbench.repositories.analysis import (
    LimitEventRepository,
    SectorRepository,
)
from trade_workbench.repositories.market import MarketRepository
from trade_workbench.services.market_review import (
    LimitDetectionResult,
    LimitDetector,
    SectorAnalyzer,
    SentimentCalculator,
)

router = APIRouter(prefix="/api/v1", tags=["market_review"])
SessionDependency = Annotated[Session, Depends(get_session)]


def _as_date(value: object) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _available_bar_dates(session: Session, limit: int) -> list[tuple[date, int]]:
    rows = session.execute(
        select(func.date(Bar.observed_at), func.count(Bar.id))
        .where(Bar.period == "daily")
        .group_by(func.date(Bar.observed_at))
        .order_by(func.date(Bar.observed_at).desc())
        .limit(limit)
    ).all()
    return [(_as_date(day), int(count)) for day, count in rows]


def _count_for_date(session: Session, model: type, trade_date: date) -> int:
    return int(
        session.scalar(
            select(func.count()).select_from(model).where(model.trade_date == trade_date)
        )
        or 0
    )


def _news_count_for_date(session: Session, trade_date: date) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(NewsEvent)
            .where(NewsEvent.published_at >= trade_date)
            .where(NewsEvent.published_at < trade_date + timedelta(days=1))
        )
        or 0
    )


def _sector_code(security: Security) -> str:
    return security.sector or ""


def _upsert_limit_events(session: Session, events: list[LimitEvent]) -> None:
    for event in events:
        existing = session.scalar(
            select(LimitEvent).where(
                LimitEvent.security_code == event.security_code,
                LimitEvent.trade_date == event.trade_date,
            )
        )
        if existing:
            existing.security_name = event.security_name
            existing.event_type = event.event_type
            existing.board_count = event.board_count
            existing.first_touch_time = event.first_touch_time
            existing.last_seal_time = event.last_seal_time
            existing.open_count = event.open_count
            existing.seal_amount = event.seal_amount
            existing.is_tradable = event.is_tradable
            existing.sector_code = event.sector_code
            existing.source = event.source
            existing.observed_at = event.observed_at
        else:
            session.add(event)


def _upsert_sector_snapshots(session: Session, snapshots: list[SectorSnapshot]) -> None:
    for snap in snapshots:
        existing = session.scalar(
            select(SectorSnapshot).where(
                SectorSnapshot.sector_code == snap.sector_code,
                SectorSnapshot.trade_date == snap.trade_date,
            )
        )
        if existing:
            existing.limit_up_count = snap.limit_up_count
            existing.max_board = snap.max_board
            existing.centerpiece_code = snap.centerpiece_code
            existing.tier = snap.tier
            existing.echelon_gap = snap.echelon_gap
            existing.diffusion_speed = snap.diffusion_speed
            existing.strength_score = snap.strength_score
            existing.source = snap.source
            existing.observed_at = snap.observed_at
        else:
            session.add(snap)


def _detect_akshare_limit_events(session: Session, trade_date: date) -> LimitDetectionResult:
    now = datetime.now(UTC)
    try:
        pool = AkShareProvider().fetch_limit_up_pool(trade_date)
    except Exception:
        pool = []

    events: list[LimitEvent] = []
    for item in pool:
        board_count = int(item["board_count"])
        if board_count <= 1:
            event_type = LimitEventType.FIRST_BOARD
        elif board_count == 2:
            event_type = LimitEventType.SECOND_BOARD
        else:
            event_type = LimitEventType.NTH_BOARD

        security = session.scalar(select(Security).where(Security.code == item["code"]))
        if security is not None and item.get("sector") and not security.sector:
            security.sector = str(item["sector"])

        events.append(
            LimitEvent(
                security_code=item["code"],
                security_name=item["name"],
                trade_date=trade_date,
                event_type=event_type,
                board_count=board_count,
                first_touch_time=item.get("first_touch_time"),
                last_seal_time=item.get("last_seal_time"),
                open_count=int(item.get("open_count") or 0),
                seal_amount=item.get("seal_amount"),
                is_tradable=True,
                sector_code=item.get("sector") or (security.sector if security else None),
                source="akshare_zt_pool",
                observed_at=now,
            )
        )
    return LimitDetectionResult(
        limit_events=events,
        stats={
            "limit_up": len(events),
            "limit_down": 0,
            "broken": 0,
            "max_streak": max([event.board_count for event in events], default=0),
        },
    )


def _ensure_market_review(session: Session, trade_date: date) -> MarketReviewResponse:
    market_repo = MarketRepository(session)

    detector = LimitDetector(session)
    detection = _detect_akshare_limit_events(session, trade_date)
    if not detection.limit_events:
        detection = detector.detect(trade_date)

    session.execute(
        delete(LimitEvent).where(
            LimitEvent.trade_date == trade_date,
            LimitEvent.source == "active_mover_review",
        )
    )
    if detection.limit_events:
        session.execute(
            delete(SectorSnapshot).where(SectorSnapshot.trade_date == trade_date)
        )

    _upsert_limit_events(session, detection.limit_events)
    session.commit()

    sentiment = SentimentCalculator()
    emotion, indicators = sentiment.calculate(
        limit_up=detection.stats["limit_up"],
        limit_down=detection.stats["limit_down"],
        broken=detection.stats["broken"],
        max_streak=detection.stats["max_streak"],
    )

    analyzer = SectorAnalyzer(session)
    sector_snaps = analyzer.analyze(trade_date, detection.limit_events)
    _upsert_sector_snapshots(session, sector_snaps)

    snapshot = market_repo.get_market_snapshot(trade_date)
    if snapshot is None:
        snapshot = MarketSnapshot(
            trade_date=trade_date,
            limit_up_count=detection.stats["limit_up"],
            limit_down_count=detection.stats["limit_down"],
            broken_board_count=detection.stats["broken"],
            max_streak=detection.stats["max_streak"],
            emotion=emotion,
            source="market_review",
            observed_at=datetime.now(UTC),
        )
        session.add(snapshot)
    else:
        snapshot.limit_up_count = detection.stats["limit_up"]
        snapshot.limit_down_count = detection.stats["limit_down"]
        snapshot.broken_board_count = detection.stats["broken"]
        snapshot.max_streak = detection.stats["max_streak"]
        snapshot.emotion = emotion
        snapshot.source = "market_review"
        snapshot.observed_at = datetime.now(UTC)
    session.commit()

    return MarketReviewResponse(
        trade_date=trade_date,
        snapshot=MarketSnapshotRead.model_validate(snapshot),
        limit_events=[LimitEventRead.model_validate(e) for e in detection.limit_events],
        emotion=emotion,
        emotion_indicators=indicators,
        sectors=[SectorSnapshotRead.model_validate(s) for s in sector_snaps],
    )


@router.get("/market/review/{trade_date}", response_model=MarketReviewResponse)
def market_review(trade_date: date, session: SessionDependency) -> MarketReviewResponse:
    """市场复盘聚合接口：快照 + 涨停事件 + 情绪 + 板块。"""
    bar_count = int(
        session.scalar(
            select(func.count())
            .select_from(Bar)
            .where(Bar.period == "daily")
            .where(Bar.observed_at >= trade_date)
            .where(Bar.observed_at < trade_date + timedelta(days=1))
        )
        or 0
    )
    if bar_count and (
        MarketRepository(session).get_market_snapshot(trade_date) is None
        or not LimitEventRepository(session).list_by_date(trade_date)
        or not SectorRepository(session).list_snapshots(trade_date)
    ):
        return _ensure_market_review(session, trade_date)

    market_repo = MarketRepository(session)
    limit_repo = LimitEventRepository(session)
    sector_repo = SectorRepository(session)

    snapshot = market_repo.get_market_snapshot(trade_date)

    # 涨停事件
    limit_events = limit_repo.list_by_date(trade_date)
    limit_event_reads = [LimitEventRead.model_validate(e) for e in limit_events]

    # 情绪计算
    sentiment = SentimentCalculator()
    emotion, indicators = sentiment.calculate(
        limit_up=snapshot.limit_up_count if snapshot else 0,
        limit_down=snapshot.limit_down_count if snapshot else 0,
        broken=snapshot.broken_board_count if snapshot else 0,
        max_streak=snapshot.max_streak if snapshot else 0,
    )

    # 板块快照
    sector_snaps = sector_repo.list_snapshots(trade_date)
    sector_reads = [SectorSnapshotRead.model_validate(s) for s in sector_snaps]

    snapshot_read = MarketSnapshotRead.model_validate(snapshot) if snapshot else None

    return MarketReviewResponse(
        trade_date=trade_date,
        snapshot=snapshot_read,
        limit_events=limit_event_reads,
        emotion=emotion,
        emotion_indicators=indicators,
        sectors=sector_reads,
    )


@router.get("/market/limit-events/{trade_date}", response_model=list[LimitEventRead])
def list_limit_events(
    trade_date: date,
    session: SessionDependency,
) -> list[LimitEventRead]:
    """查询指定日期涨停事件列表。"""
    events = LimitEventRepository(session).list_by_date(trade_date)
    return [LimitEventRead.model_validate(e) for e in events]


@router.get("/sectors/{trade_date}", response_model=list[SectorSnapshotRead])
def list_sectors(trade_date: date, session: SessionDependency) -> list[SectorSnapshotRead]:
    """查询指定日期板块状态和梯队。"""
    if not SectorRepository(session).list_snapshots(trade_date):
        _ensure_market_review(session, trade_date)
    snaps = SectorRepository(session).list_snapshots(trade_date)
    return [SectorSnapshotRead.model_validate(s) for s in snaps]


@router.post("/market/run-review/{trade_date}", response_model=MarketReviewResponse)
def run_market_review(trade_date: date, session: SessionDependency) -> MarketReviewResponse:
    """执行完整市场复盘（涨停检测+情绪计算+板块分析）。"""
    return _ensure_market_review(session, trade_date)


@router.get("/review/dates", response_model=list[ReviewDateRead])
def review_dates(
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=500)] = 120,
) -> list[ReviewDateRead]:
    """Return recent local trade dates that have downloaded daily bars."""
    dates = _available_bar_dates(session, limit)
    return [
        ReviewDateRead(
            trade_date=trade_date,
            bar_count=bar_count,
            has_snapshot=session.get(MarketSnapshot, trade_date) is not None,
            sector_count=_count_for_date(session, SectorSnapshot, trade_date),
            limit_event_count=_count_for_date(session, LimitEvent, trade_date),
            candidate_count=_count_for_date(session, Candidate, trade_date),
            news_count=_news_count_for_date(session, trade_date),
        )
        for trade_date, bar_count in dates
    ]


@router.get("/review/history", response_model=list[ReviewHistoryItem])
def review_history(
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=200)] = 60,
) -> list[ReviewHistoryItem]:
    """Return calendar-style market review history from local daily data."""
    items: list[ReviewHistoryItem] = []
    for trade_date, bar_count in _available_bar_dates(session, limit):
        response = _ensure_market_review(session, trade_date)
        snapshot = response.snapshot
        items.append(
            ReviewHistoryItem(
                trade_date=trade_date,
                bar_count=bar_count,
                limit_event_count=len(response.limit_events),
                sector_count=len(response.sectors),
                candidate_count=_count_for_date(session, Candidate, trade_date),
                news_count=_news_count_for_date(session, trade_date),
                emotion=response.emotion,
                limit_up_count=snapshot.limit_up_count if snapshot else 0,
                limit_down_count=snapshot.limit_down_count if snapshot else 0,
                broken_board_count=snapshot.broken_board_count if snapshot else 0,
                max_streak=snapshot.max_streak if snapshot else 0,
                top_sectors=response.sectors[:5],
            )
        )
    return items
