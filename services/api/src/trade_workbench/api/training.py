from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trade_workbench.api.review import market_review
from trade_workbench.db.session import get_session
from trade_workbench.domain.models import Bar, LimitEvent, Security, TrainingMode, TrainingStatus
from trade_workbench.domain.schemas import (
    BarRead,
    ComprehensiveSectorRead,
    ComprehensiveStockRead,
    ComprehensiveTrainingContext,
    EquityCurvePointRead,
    OutcomeRead,
    PaperFillRead,
    PaperOrderCreate,
    PaperOrderRead,
    TradeMetricRead,
    TrainingAIReviewResponse,
    TrainingBatchCreate,
    TrainingBatchCreateResponse,
    TrainingFinishRequest,
    TrainingJournalCreate,
    TrainingJournalRead,
    TrainingMarketAttributionResponse,
    TrainingReplayResponse,
    TrainingSessionCreate,
    TrainingSessionDetail,
    TrainingSessionRead,
    TrainingStatsResponse,
    TrainingStepRequest,
)
from trade_workbench.services.training import TrainingError, TrainingService

router = APIRouter(prefix="/api/v1/training", tags=["training"])
SessionDependency = Annotated[Session, Depends(get_session)]


def _as_date(value: object) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _sector_code(security: Security) -> str:
    return security.sector or ""


def _previous_trade_date(session: Session, trade_date: date) -> date | None:
    value = session.scalar(
        select(func.max(func.date(Bar.observed_at)))
        .where(Bar.period == "daily")
        .where(func.date(Bar.observed_at) < trade_date.isoformat())
    )
    return _as_date(value) if value else None


def _coverage_days(session: Session) -> int:
    return int(
        session.scalar(
            select(func.count(func.distinct(func.date(Bar.observed_at)))).where(
                Bar.period == "daily"
            )
        )
        or 0
    )


def _active_security_count(session: Session) -> int:
    return int(
        session.scalar(
            select(func.count()).select_from(Security).where(Security.status == "active")
        )
        or 0
    )


def _stock_rows(
    session: Session,
    trade_date: date,
    q: str | None = None,
    limit: int = 200,
) -> list[ComprehensiveStockRead]:
    current_rows = (
        select(Bar, Security)
        .join(Security, Bar.security_id == Security.id)
        .where(Bar.period == "daily")
        .where(Bar.observed_at >= trade_date)
        .where(Bar.observed_at < trade_date + timedelta(days=1))
        .where(Security.status == "active")
    )
    if q:
        like = f"%{q.strip()}%"
        current_rows = current_rows.where(
            (Security.code.like(like)) | (Security.name.like(like))
        )

    rows = session.execute(current_rows).all()
    result: list[ComprehensiveStockRead] = []
    for bar, security in rows:
        prev_close = session.scalar(
            select(Bar.close)
            .where(Bar.security_id == security.id)
            .where(Bar.period == "daily")
            .where(Bar.observed_at < trade_date)
            .order_by(Bar.observed_at.desc())
            .limit(1)
        )
        change_pct = 0.0
        if prev_close and Decimal(prev_close) != Decimal("0"):
            change_pct = float(
                (Decimal(bar.close) - Decimal(prev_close)) / Decimal(prev_close) * 100
            )
        result.append(
            ComprehensiveStockRead(
                security_code=security.code,
                security_name=security.name,
                trade_date=trade_date,
                board=security.board,
                sector_code=_sector_code(security),
                close=bar.close,
                change_pct=round(change_pct, 2),
                volume=bar.volume,
                amount=bar.amount,
            )
        )
    result.sort(key=lambda item: (item.change_pct, float(item.amount)), reverse=True)
    return result[:limit]


def _sector_ladder(stocks: list[ComprehensiveStockRead]) -> list[ComprehensiveSectorRead]:
    groups: dict[str, list[ComprehensiveStockRead]] = {}
    for stock in stocks:
        if not stock.sector_code:
            continue
        groups.setdefault(stock.sector_code, []).append(stock)

    sectors: list[ComprehensiveSectorRead] = []
    for sector_code, items in groups.items():
        avg = sum(item.change_pct for item in items) / len(items)
        up_count = sum(1 for item in items if item.change_pct > 0)
        down_count = sum(1 for item in items if item.change_pct < 0)
        strength = avg * 8 + up_count * 2 + len(items)
        sectors.append(
            ComprehensiveSectorRead(
                sector_code=sector_code,
                trade_date=items[0].trade_date,
                stock_count=len(items),
                avg_change_pct=round(avg, 2),
                up_count=up_count,
                down_count=down_count,
                strength_score=round(strength, 2),
                stocks=sorted(items, key=lambda item: item.change_pct, reverse=True)[:20],
            )
        )
    sectors.sort(key=lambda item: item.strength_score, reverse=True)
    return sectors


def _stock_from_event(session: Session, event: LimitEvent) -> ComprehensiveStockRead:
    security = session.scalar(select(Security).where(Security.code == event.security_code))
    bar = None
    if security is not None:
        bar = session.scalar(
            select(Bar)
            .where(Bar.security_id == security.id)
            .where(Bar.period == "daily")
            .where(Bar.observed_at >= event.trade_date)
            .where(Bar.observed_at < event.trade_date + timedelta(days=1))
            .limit(1)
        )
    return ComprehensiveStockRead(
        security_code=event.security_code,
        security_name=event.security_name,
        trade_date=event.trade_date,
        board=security.board if security else "unknown",
        sector_code=event.sector_code or (security.sector if security else "") or "",
        close=bar.close if bar else Decimal("0"),
        change_pct=10.0 if event.board_count > 0 else 0.0,
        volume=bar.volume if bar else Decimal("0"),
        amount=bar.amount if bar else Decimal("0"),
    )


def _sector_ladder_from_limit_events(
    session: Session,
    events: list[LimitEvent],
) -> list[ComprehensiveSectorRead]:
    groups: dict[str, list[LimitEvent]] = {}
    for event in events:
        if not event.sector_code:
            continue
        groups.setdefault(event.sector_code, []).append(event)

    sectors: list[ComprehensiveSectorRead] = []
    for sector_code, items in groups.items():
        stocks = [_stock_from_event(session, event) for event in items]
        max_board = max((event.board_count for event in items), default=0)
        strength = len(items) * 8 + max_board * 12
        sectors.append(
            ComprehensiveSectorRead(
                sector_code=sector_code,
                trade_date=items[0].trade_date,
                stock_count=len(items),
                avg_change_pct=10.0,
                up_count=len(items),
                down_count=0,
                strength_score=round(strength, 2),
                stocks=sorted(
                    stocks,
                    key=lambda stock: (
                        next(
                            (
                                event.board_count
                                for event in items
                                if event.security_code == stock.security_code
                            ),
                            0,
                        ),
                        float(stock.amount),
                    ),
                    reverse=True,
                )[:30],
            )
        )
    sectors.sort(key=lambda item: item.strength_score, reverse=True)
    return sectors


def _service(session: Session) -> TrainingService:
    return TrainingService(session)


def _raise_training_error(error: TrainingError) -> None:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error


@router.get("/comprehensive/context/{trade_date}", response_model=ComprehensiveTrainingContext)
def comprehensive_training_context(
    trade_date: date,
    session: SessionDependency,
    limit: Annotated[int, Query(ge=20, le=1000)] = 300,
) -> ComprehensiveTrainingContext:
    previous = _previous_trade_date(session, trade_date)
    if previous is None:
        return ComprehensiveTrainingContext(
            trade_date=trade_date,
            previous_trade_date=None,
            has_full_year_data=False,
            coverage_days=_coverage_days(session),
            security_count=0,
            review=None,
            limit_ladder={},
            sector_ladder=[],
            stock_pool=[],
        )

    review = market_review(previous, session)
    ladder: dict[str, list] = {}
    for event in review.limit_events:
        key = f"{max(1, event.board_count)}板"
        ladder.setdefault(key, []).append(event)

    events = session.scalars(
        select(LimitEvent)
        .where(LimitEvent.trade_date == previous)
        .where(LimitEvent.source == "akshare_zt_pool")
        .order_by(LimitEvent.board_count.desc(), LimitEvent.security_code.asc())
    ).all()
    stocks = _stock_rows(session, previous, limit=limit)
    security_count = int(
        session.scalar(
            select(func.count(func.distinct(Bar.security_id)))
            .where(Bar.period == "daily")
            .where(Bar.observed_at >= previous)
            .where(Bar.observed_at < previous + timedelta(days=1))
        )
        or 0
    )
    active_count = _active_security_count(session)
    coverage_days = _coverage_days(session)
    has_full_year_data = (
        coverage_days >= 240
        and security_count >= max(3000, int(active_count * 0.8))
    )
    sector_ladder = _sector_ladder_from_limit_events(session, list(events)) or _sector_ladder(
        stocks
    )

    return ComprehensiveTrainingContext(
        trade_date=trade_date,
        previous_trade_date=previous,
        has_full_year_data=has_full_year_data,
        coverage_days=coverage_days,
        security_count=security_count,
        review=review,
        limit_ladder=ladder,
        sector_ladder=sector_ladder,
        stock_pool=stocks[:limit],
    )


@router.get("/comprehensive/stocks/{trade_date}", response_model=list[ComprehensiveStockRead])
def comprehensive_training_stocks(
    trade_date: date,
    session: SessionDependency,
    q: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> list[ComprehensiveStockRead]:
    return _stock_rows(session, trade_date, q=q, limit=limit)


@router.post("/sessions", response_model=TrainingSessionRead)
def create_training_session(
    body: TrainingSessionCreate,
    session: SessionDependency,
) -> TrainingSessionRead:
    try:
        created = _service(session).create_session(
            body.security_code,
            body.trade_date,
            body.initial_cash,
            body.mode,
            body.source_candidate_id,
        )
    except TrainingError as error:
        _raise_training_error(error)
    return TrainingSessionRead.model_validate(created)


@router.post("/sessions/from-candidates", response_model=TrainingBatchCreateResponse)
def create_training_sessions_from_candidates(
    body: TrainingBatchCreate,
    session: SessionDependency,
) -> TrainingBatchCreateResponse:
    created, skipped = _service(session).create_sessions_from_candidates(
        trade_date=body.trade_date,
        strategy_type=body.strategy_type,
        initial_cash=body.initial_cash,
        mode=body.mode,
    )
    return TrainingBatchCreateResponse(
        created=[TrainingSessionRead.model_validate(item) for item in created],
        skipped=skipped,
    )


@router.get("/sessions", response_model=list[TrainingSessionRead])
def list_training_sessions(
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    security_code: Annotated[str | None, Query()] = None,
    trade_date: Annotated[date | None, Query()] = None,
    mode: Annotated[TrainingMode | None, Query()] = None,
    status_filter: Annotated[TrainingStatus | None, Query(alias="status")] = None,
    tag: Annotated[str | None, Query()] = None,
    min_return: Annotated[float | None, Query()] = None,
    max_return: Annotated[float | None, Query()] = None,
) -> list[TrainingSessionRead]:
    sessions = _service(session).list_sessions(
        limit=limit,
        offset=offset,
        security_code=security_code,
        trade_date=trade_date,
        mode=mode,
        status=status_filter,
        tag=tag,
        min_return=min_return,
        max_return=max_return,
    )
    return [TrainingSessionRead.model_validate(item) for item in sessions]


@router.get("/sessions/{session_id}", response_model=TrainingSessionDetail)
def get_training_session(session_id: int, session: SessionDependency) -> TrainingSessionDetail:
    training = _service(session).get_session(session_id)
    if training is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="训练会话不存在")
    return TrainingSessionDetail(
        **TrainingSessionRead.model_validate(training).model_dump(),
        orders=[PaperOrderRead.model_validate(order) for order in training.orders],
        fills=[PaperFillRead.model_validate(fill) for fill in training.fills],
        journal_entries=[
            TrainingJournalRead.model_validate(entry) for entry in training.journal_entries
        ],
    )


@router.get("/sessions/{session_id}/replay", response_model=TrainingReplayResponse)
def get_training_replay(
    session_id: int,
    session: SessionDependency,
    period: Annotated[str, Query()] = "daily",
) -> TrainingReplayResponse:
    try:
        replay = _service(session).replay(session_id, period)
    except TrainingError as error:
        _raise_training_error(error)
    return TrainingReplayResponse(
        session=TrainingSessionRead.model_validate(replay.session),
        period=period,
        bars=[BarRead.model_validate(bar) for bar in replay.bars],
        current_bar=BarRead.model_validate(replay.current_bar) if replay.current_bar else None,
        visible_count=replay.visible_count,
        position_market_value=replay.position_market_value,
        floating_pnl=replay.floating_pnl,
        equity=replay.equity,
        progress=replay.progress,
    )


@router.get("/sessions/{session_id}/equity-curve", response_model=list[EquityCurvePointRead])
def get_training_equity_curve(
    session_id: int,
    session: SessionDependency,
) -> list[EquityCurvePointRead]:
    try:
        points = _service(session).equity_curve(session_id)
    except TrainingError as error:
        _raise_training_error(error)
    return [EquityCurvePointRead(**point.__dict__) for point in points]


@router.get("/sessions/{session_id}/trade-metrics", response_model=list[TradeMetricRead])
def get_training_trade_metrics(
    session_id: int,
    session: SessionDependency,
) -> list[TradeMetricRead]:
    try:
        metrics = _service(session).trade_metrics(session_id)
    except TrainingError as error:
        _raise_training_error(error)
    return [TradeMetricRead(**metric.__dict__) for metric in metrics]


@router.get("/sessions/{session_id}/ai-review", response_model=TrainingAIReviewResponse)
def get_training_ai_review(
    session_id: int,
    session: SessionDependency,
) -> TrainingAIReviewResponse:
    try:
        review = _service(session).ai_review(session_id)
    except TrainingError as error:
        _raise_training_error(error)
    return TrainingAIReviewResponse(**review.__dict__)


@router.post("/sessions/{session_id}/writeback-candidate", response_model=OutcomeRead)
def writeback_training_to_candidate(
    session_id: int,
    session: SessionDependency,
) -> OutcomeRead:
    try:
        outcome = _service(session).writeback_to_candidate(session_id)
    except TrainingError as error:
        _raise_training_error(error)
    return OutcomeRead.model_validate(outcome)


@router.get(
    "/sessions/{session_id}/market-attribution",
    response_model=TrainingMarketAttributionResponse,
)
def get_training_market_attribution(
    session_id: int,
    session: SessionDependency,
) -> TrainingMarketAttributionResponse:
    try:
        attribution = _service(session).market_attribution(session_id)
    except TrainingError as error:
        _raise_training_error(error)
    return TrainingMarketAttributionResponse(**attribution)


@router.post("/sessions/{session_id}/step", response_model=TrainingReplayResponse)
def step_training_replay(
    session_id: int,
    body: TrainingStepRequest,
    session: SessionDependency,
) -> TrainingReplayResponse:
    try:
        service = _service(session)
        service.step(session_id, body.step, body.period)
        replay = service.replay(session_id, body.period)
    except TrainingError as error:
        _raise_training_error(error)
    return TrainingReplayResponse(
        session=TrainingSessionRead.model_validate(replay.session),
        period=body.period,
        bars=[BarRead.model_validate(bar) for bar in replay.bars],
        current_bar=BarRead.model_validate(replay.current_bar) if replay.current_bar else None,
        visible_count=replay.visible_count,
        position_market_value=replay.position_market_value,
        floating_pnl=replay.floating_pnl,
        equity=replay.equity,
        progress=replay.progress,
    )


@router.post("/sessions/{session_id}/orders", response_model=PaperOrderRead)
def place_training_order(
    session_id: int,
    body: PaperOrderCreate,
    session: SessionDependency,
) -> PaperOrderRead:
    try:
        order = _service(session).place_order(
            session_id=session_id,
            side=body.side,
            quantity=body.quantity,
            order_type=body.order_type,
            limit_price=body.limit_price,
            reason=body.reason,
            period=body.period,
        )
    except TrainingError as error:
        _raise_training_error(error)
    return PaperOrderRead.model_validate(order)


@router.post("/sessions/{session_id}/journal", response_model=TrainingJournalRead)
def add_training_journal(
    session_id: int,
    body: TrainingJournalCreate,
    session: SessionDependency,
) -> TrainingJournalRead:
    try:
        entry = _service(session).add_journal(
            session_id=session_id,
            entry_type=body.entry_type,
            content=body.content,
            tags=body.tags,
        )
    except TrainingError as error:
        _raise_training_error(error)
    return TrainingJournalRead.model_validate(entry)


@router.post("/sessions/{session_id}/finish", response_model=TrainingSessionRead)
def finish_training_session(
    session_id: int,
    body: TrainingFinishRequest,
    session: SessionDependency,
) -> TrainingSessionRead:
    try:
        training = _service(session).finish(
            session_id=session_id,
            review_notes=body.review_notes,
            tags=body.tags,
            discipline_score=body.discipline_score,
        )
    except TrainingError as error:
        _raise_training_error(error)
    return TrainingSessionRead.model_validate(training)


@router.get("/stats", response_model=list[TrainingStatsResponse])
def list_training_stats(
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    security_code: Annotated[str | None, Query()] = None,
    trade_date: Annotated[date | None, Query()] = None,
    mode: Annotated[TrainingMode | None, Query()] = None,
    status_filter: Annotated[TrainingStatus | None, Query(alias="status")] = None,
    tag: Annotated[str | None, Query()] = None,
    min_return: Annotated[float | None, Query()] = None,
    max_return: Annotated[float | None, Query()] = None,
) -> list[TrainingStatsResponse]:
    stats = _service(session).stats(
        limit=limit,
        security_code=security_code,
        trade_date=trade_date,
        mode=mode,
        status=status_filter,
        tag=tag,
        min_return=min_return,
        max_return=max_return,
    )
    return [TrainingStatsResponse(**item.__dict__) for item in stats]
