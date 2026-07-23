"""M2 市场复盘 API 端点。

DESIGN.md 8: /sectors/{date}, /market/snapshots/{date}（已有）, 涨停事件查询。
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.schemas import (
    LimitEventRead,
    MarketReviewResponse,
    MarketSnapshotRead,
    SectorSnapshotRead,
)
from trade_workbench.repositories.analysis import (
    LimitEventRepository,
    SectorRepository,
)
from trade_workbench.repositories.market import MarketRepository
from trade_workbench.services.market_review import (
    LimitDetector,
    SectorAnalyzer,
    SentimentCalculator,
)

router = APIRouter(prefix="/api/v1", tags=["market_review"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.get("/market/review/{trade_date}", response_model=MarketReviewResponse)
def market_review(trade_date: date, session: SessionDependency) -> MarketReviewResponse:
    """市场复盘聚合接口：快照 + 涨停事件 + 情绪 + 板块。"""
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
    snaps = SectorRepository(session).list_snapshots(trade_date)
    return [SectorSnapshotRead.model_validate(s) for s in snaps]


@router.post("/market/run-review/{trade_date}", response_model=MarketReviewResponse)
def run_market_review(trade_date: date, session: SessionDependency) -> MarketReviewResponse:
    """执行完整市场复盘（涨停检测+情绪计算+板块分析）。"""
    market_repo = MarketRepository(session)

    # 1. 涨停检测
    detector = LimitDetector(session)
    detection = detector.detect(trade_date)

    # 2. 持久化涨停事件
    for event in detection.limit_events:
        session.merge(event)
    session.commit()

    # 3. 情绪计算
    sentiment = SentimentCalculator()
    emotion, indicators = sentiment.calculate(
        limit_up=detection.stats["limit_up"],
        limit_down=detection.stats["limit_down"],
        broken=detection.stats["broken"],
        max_streak=detection.stats["max_streak"],
    )

    # 4. 板块分析
    analyzer = SectorAnalyzer(session)
    sector_snaps = analyzer.analyze(trade_date, detection.limit_events)
    for snap in sector_snaps:
        session.merge(snap)
    session.commit()

    # 5. 更新市场快照
    snapshot = market_repo.get_market_snapshot(trade_date)
    if snapshot:
        snapshot.limit_up_count = detection.stats["limit_up"]
        snapshot.limit_down_count = detection.stats["limit_down"]
        snapshot.broken_board_count = detection.stats["broken"]
        snapshot.max_streak = detection.stats["max_streak"]
        snapshot.emotion = emotion
        session.commit()

    return MarketReviewResponse(
        trade_date=trade_date,
        snapshot=MarketSnapshotRead.model_validate(snapshot) if snapshot else None,
        limit_events=[LimitEventRead.model_validate(e) for e in detection.limit_events],
        emotion=emotion,
        emotion_indicators=indicators,
        sectors=[SectorSnapshotRead.model_validate(s) for s in sector_snaps],
    )
