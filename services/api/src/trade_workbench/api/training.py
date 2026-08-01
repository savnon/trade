from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trade_workbench.api.review import market_review
from trade_workbench.db.session import get_session
from trade_workbench.domain.models import (
    Bar,
    ComprehensiveTrainingJournalEntry,
    ComprehensiveTrainingOrder,
    ComprehensiveTrainingSession,
    LimitEvent,
    PaperOrderSide,
    Security,
    TrainingMode,
    TrainingStatus,
)
from trade_workbench.domain.schemas import (
    BarRead,
    ComprehensiveSectorRead,
    ComprehensiveStockRead,
    ComprehensiveTrainingAIReviewResponse,
    ComprehensiveTrainingContext,
    ComprehensiveTrainingDetail,
    ComprehensiveTrainingFinishRequest,
    ComprehensiveTrainingJournalCreate,
    ComprehensiveTrainingJournalRead,
    ComprehensiveTrainingOrderCreate,
    ComprehensiveTrainingOrderRead,
    ComprehensiveTrainingPositionRead,
    ComprehensiveTrainingSessionCreate,
    ComprehensiveTrainingSessionRead,
    ComprehensiveTrainingStepRequest,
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
COMPREHENSIVE_FEE_RATE = Decimal("0.0003")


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


def _money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(Decimal("0.0001"))


def _available_trade_dates(session: Session) -> list[date]:
    rows = session.scalars(
        select(func.date(Bar.observed_at))
        .where(Bar.period == "daily")
        .group_by(func.date(Bar.observed_at))
        .order_by(func.date(Bar.observed_at).asc())
    ).all()
    return [_as_date(item) for item in rows]


def _bar_for_date(session: Session, security_id: int, trade_date: date) -> Bar | None:
    return session.scalar(
        select(Bar)
        .where(Bar.security_id == security_id)
        .where(Bar.period == "daily")
        .where(Bar.observed_at >= trade_date)
        .where(Bar.observed_at < trade_date + timedelta(days=1))
        .limit(1)
    )


def _require_comprehensive_session(
    session: Session,
    session_id: int,
) -> ComprehensiveTrainingSession:
    training = session.get(ComprehensiveTrainingSession, session_id)
    if training is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="综合训练会话不存在")
    return training


def _require_active_comprehensive_session(
    session: Session,
    session_id: int,
) -> ComprehensiveTrainingSession:
    training = _require_comprehensive_session(session, session_id)
    if training.status != TrainingStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="训练已经结束")
    return training


def _ordered_comprehensive_orders(
    session: Session,
    training: ComprehensiveTrainingSession,
) -> list[ComprehensiveTrainingOrder]:
    return list(
        session.scalars(
            select(ComprehensiveTrainingOrder)
            .where(ComprehensiveTrainingOrder.session_id == training.id)
            .order_by(
                ComprehensiveTrainingOrder.trade_date.asc(),
                ComprehensiveTrainingOrder.id.asc(),
            )
        )
    )


def _comprehensive_positions(
    session: Session,
    training: ComprehensiveTrainingSession,
    until_date: date | None = None,
) -> list[ComprehensiveTrainingPositionRead]:
    cutoff = until_date or training.current_date
    lots: dict[str, dict[str, Decimal | int | str]] = {}
    orders = [
        order
        for order in _ordered_comprehensive_orders(session, training)
        if order.trade_date <= cutoff
    ]
    for order in orders:
        item = lots.setdefault(
            order.security_code,
            {
                "name": order.security_name,
                "quantity": 0,
                "cost": Decimal("0"),
                "avg_cost": Decimal("0"),
            },
        )
        quantity = int(item["quantity"])
        avg_cost = Decimal(item["avg_cost"])
        price = Decimal(order.price)
        if order.side == PaperOrderSide.BUY:
            buy_cost = price * Decimal(order.quantity) + Decimal(order.fee)
            next_quantity = quantity + order.quantity
            item["quantity"] = next_quantity
            item["cost"] = Decimal(item["cost"]) + buy_cost
            item["avg_cost"] = (
                _money(Decimal(item["cost"]) / Decimal(next_quantity))
                if next_quantity > 0
                else Decimal("0")
            )
            continue

        sell_quantity = min(quantity, order.quantity)
        next_quantity = quantity - sell_quantity
        item["quantity"] = next_quantity
        item["cost"] = max(Decimal("0"), Decimal(item["cost"]) - avg_cost * sell_quantity)
        item["avg_cost"] = (
            _money(Decimal(item["cost"]) / Decimal(next_quantity))
            if next_quantity > 0
            else Decimal("0")
        )

    positions: list[ComprehensiveTrainingPositionRead] = []
    for code, item in lots.items():
        quantity = int(item["quantity"])
        if quantity <= 0:
            continue
        security = session.scalar(select(Security).where(Security.code == code))
        last_price = Decimal("0")
        if security is not None:
            bar = session.scalar(
                select(Bar)
                .where(Bar.security_id == security.id)
                .where(Bar.period == "daily")
                .where(func.date(Bar.observed_at) <= cutoff.isoformat())
                .order_by(Bar.observed_at.desc())
                .limit(1)
            )
            if bar is not None:
                last_price = Decimal(bar.close)
        avg_cost = Decimal(item["avg_cost"])
        market_value = _money(last_price * quantity)
        floating_pnl = _money((last_price - avg_cost) * quantity)
        return_rate = float((last_price - avg_cost) / avg_cost) if avg_cost else 0.0
        positions.append(
            ComprehensiveTrainingPositionRead(
                security_code=code,
                security_name=str(item["name"]),
                quantity=quantity,
                avg_cost=avg_cost,
                last_price=last_price,
                market_value=market_value,
                floating_pnl=floating_pnl,
                return_rate=return_rate,
            )
        )
    positions.sort(key=lambda item: item.market_value, reverse=True)
    return positions


def _comprehensive_equity(
    training: ComprehensiveTrainingSession,
    positions: list[ComprehensiveTrainingPositionRead],
) -> Decimal:
    return _money(Decimal(training.cash) + sum(Decimal(item.market_value) for item in positions))


def _comprehensive_max_drawdown(
    session: Session,
    training: ComprehensiveTrainingSession,
) -> float:
    dates = [
        item
        for item in _available_trade_dates(session)
        if training.start_date <= item <= training.current_date
    ]
    if not dates:
        return 0.0
    cash = Decimal(training.initial_cash)
    orders = _ordered_comprehensive_orders(session, training)
    order_index = 0
    peak = Decimal(training.initial_cash)
    max_drawdown = Decimal("0")
    for item_date in dates:
        while order_index < len(orders) and orders[order_index].trade_date <= item_date:
            order = orders[order_index]
            notional = Decimal(order.price) * Decimal(order.quantity)
            if order.side == PaperOrderSide.BUY:
                cash -= notional + Decimal(order.fee)
            else:
                cash += notional - Decimal(order.fee)
            order_index += 1
        positions = _comprehensive_positions(session, training, item_date)
        equity = _money(cash + sum(Decimal(item.market_value) for item in positions))
        if equity > peak:
            peak = equity
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak)
    return float(max_drawdown)


def _comprehensive_detail(
    session: Session,
    training: ComprehensiveTrainingSession,
) -> ComprehensiveTrainingDetail:
    context = comprehensive_training_context(training.current_date, session, limit=800)
    positions = _comprehensive_positions(session, training)
    orders = list(
        session.scalars(
            select(ComprehensiveTrainingOrder)
            .where(ComprehensiveTrainingOrder.session_id == training.id)
            .order_by(
                ComprehensiveTrainingOrder.trade_date.desc(),
                ComprehensiveTrainingOrder.id.desc(),
            )
        )
    )
    journal_entries = list(
        session.scalars(
            select(ComprehensiveTrainingJournalEntry)
            .where(ComprehensiveTrainingJournalEntry.session_id == training.id)
            .order_by(
                ComprehensiveTrainingJournalEntry.trade_date.desc(),
                ComprehensiveTrainingJournalEntry.id.desc(),
            )
        )
    )
    market_value = _money(sum(Decimal(item.market_value) for item in positions))
    equity = _comprehensive_equity(training, positions)
    initial_cash = Decimal(training.initial_cash)
    sell_orders = [order for order in orders if order.side == PaperOrderSide.SELL]
    win_rate = (
        sum(1 for order in sell_orders if Decimal(order.pnl) > 0) / len(sell_orders)
        if sell_orders
        else 0.0
    )
    can_see_trade_date = context.previous_trade_date or training.current_date
    return ComprehensiveTrainingDetail(
        session=ComprehensiveTrainingSessionRead.model_validate(training),
        context=context,
        positions=positions,
        orders=[ComprehensiveTrainingOrderRead.model_validate(order) for order in orders],
        journal_entries=[
            ComprehensiveTrainingJournalRead.model_validate(entry)
            for entry in journal_entries
        ],
        market_value=market_value,
        equity=equity,
        total_return=float((equity - initial_cash) / initial_cash) if initial_cash else 0.0,
        max_drawdown=_comprehensive_max_drawdown(session, training),
        win_rate=win_rate,
        trade_count=len(orders),
        can_see_trade_date=can_see_trade_date,
    )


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


@router.post(
    "/comprehensive/sessions",
    response_model=ComprehensiveTrainingDetail,
)
def create_comprehensive_session(
    body: ComprehensiveTrainingSessionCreate,
    session: SessionDependency,
) -> ComprehensiveTrainingDetail:
    dates = _available_trade_dates(session)
    if body.start_date not in dates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="起始日期没有全市场日线数据，不能创建综合训练",
        )
    if _previous_trade_date(session, body.start_date) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="起始日期没有前一交易日信息，不能创建综合训练",
        )
    now = datetime.now(UTC)
    created = ComprehensiveTrainingSession(
        name=body.name or f"{body.start_date} 综合训练",
        start_date=body.start_date,
        current_date=body.start_date,
        mode=body.mode,
        status=TrainingStatus.ACTIVE,
        initial_cash=body.initial_cash,
        cash=body.initial_cash,
        realized_pnl=Decimal("0"),
        review_notes="",
        tags_json="[]",
        created_at=now,
        updated_at=now,
    )
    session.add(created)
    session.commit()
    session.refresh(created)
    return _comprehensive_detail(session, created)


@router.get(
    "/comprehensive/sessions",
    response_model=list[ComprehensiveTrainingSessionRead],
)
def list_comprehensive_sessions(
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ComprehensiveTrainingSessionRead]:
    statement = (
        select(ComprehensiveTrainingSession)
        .order_by(ComprehensiveTrainingSession.updated_at.desc())
        .limit(limit)
    )
    return [
        ComprehensiveTrainingSessionRead.model_validate(item)
        for item in session.scalars(statement)
    ]


@router.get(
    "/comprehensive/sessions/{session_id}",
    response_model=ComprehensiveTrainingDetail,
)
def get_comprehensive_session(
    session_id: int,
    session: SessionDependency,
) -> ComprehensiveTrainingDetail:
    return _comprehensive_detail(session, _require_comprehensive_session(session, session_id))


@router.post(
    "/comprehensive/sessions/{session_id}/step",
    response_model=ComprehensiveTrainingDetail,
)
def step_comprehensive_session(
    session_id: int,
    body: ComprehensiveTrainingStepRequest,
    session: SessionDependency,
) -> ComprehensiveTrainingDetail:
    training = _require_active_comprehensive_session(session, session_id)
    dates = _available_trade_dates(session)
    if training.current_date not in dates:
        dates.append(training.current_date)
        dates.sort()
    current_index = dates.index(training.current_date)
    next_index = max(0, min(current_index + body.step, len(dates) - 1))
    latest_order_date = session.scalar(
        select(func.max(ComprehensiveTrainingOrder.trade_date)).where(
            ComprehensiveTrainingOrder.session_id == training.id
        )
    )
    if latest_order_date is not None and dates[next_index] < latest_order_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="已有更晚交易记录，不能回退到该成交日之前",
        )
    training.current_date = dates[next_index]
    training.updated_at = datetime.now(UTC)
    session.commit()
    session.refresh(training)
    return _comprehensive_detail(session, training)


@router.post(
    "/comprehensive/sessions/{session_id}/orders",
    response_model=ComprehensiveTrainingDetail,
)
def place_comprehensive_order(
    session_id: int,
    body: ComprehensiveTrainingOrderCreate,
    session: SessionDependency,
) -> ComprehensiveTrainingDetail:
    training = _require_active_comprehensive_session(session, session_id)
    if body.quantity <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="下单数量必须大于 0")
    if body.quantity % 100 != 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A股训练数量必须是 100 股的整数倍",
        )
    if body.side == PaperOrderSide.BUY and (
        len(body.reason.strip()) < 4
        or len(body.plan.strip()) < 4
        or len(body.risk.strip()) < 4
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="买入前必须写完整买入理由、交易计划和风险条件",
        )
    if body.side == PaperOrderSide.SELL and len(body.reason.strip()) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="卖出前必须写清卖出理由",
        )

    security = session.scalar(select(Security).where(Security.code == body.security_code))
    if security is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="证券不存在")
    bar = _bar_for_date(session, security.id, training.current_date)
    if bar is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前训练日没有该股票日K，不能按收盘价成交",
        )

    price = Decimal(bar.close)
    fee = _money(price * Decimal(body.quantity) * COMPREHENSIVE_FEE_RATE)
    positions = _comprehensive_positions(session, training)
    current_position = next(
        (item for item in positions if item.security_code == security.code),
        None,
    )
    pnl = Decimal("0")
    notional = price * Decimal(body.quantity)
    if body.side == PaperOrderSide.BUY:
        total_cost = _money(notional + fee)
        if Decimal(training.cash) < total_cost:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="现金不足")
        training.cash = _money(Decimal(training.cash) - total_cost)
    else:
        if current_position is None or current_position.quantity < body.quantity:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="持仓不足")
        pnl = _money((price - Decimal(current_position.avg_cost)) * Decimal(body.quantity) - fee)
        training.cash = _money(Decimal(training.cash) + notional - fee)
        training.realized_pnl = _money(Decimal(training.realized_pnl) + pnl)

    now = datetime.now(UTC)
    order = ComprehensiveTrainingOrder(
        session_id=training.id,
        trade_date=training.current_date,
        security_code=security.code,
        security_name=security.name,
        side=body.side,
        quantity=body.quantity,
        price=price,
        fee=fee,
        pnl=pnl,
        reason=body.reason.strip(),
        plan=body.plan.strip(),
        risk=body.risk.strip(),
        created_at=now,
    )
    session.add(order)
    training.updated_at = now
    session.commit()
    session.refresh(training)
    return _comprehensive_detail(session, training)


@router.post(
    "/comprehensive/sessions/{session_id}/journal",
    response_model=ComprehensiveTrainingDetail,
)
def add_comprehensive_journal(
    session_id: int,
    body: ComprehensiveTrainingJournalCreate,
    session: SessionDependency,
) -> ComprehensiveTrainingDetail:
    training = _require_comprehensive_session(session, session_id)
    if not body.content.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="日志内容不能为空")
    now = datetime.now(UTC)
    session.add(
        ComprehensiveTrainingJournalEntry(
            session_id=training.id,
            trade_date=training.current_date,
            entry_type=body.entry_type,
            content=body.content.strip(),
            tags_json=json.dumps(body.tags, ensure_ascii=False),
            created_at=now,
        )
    )
    training.updated_at = now
    session.commit()
    session.refresh(training)
    return _comprehensive_detail(session, training)


@router.post(
    "/comprehensive/sessions/{session_id}/finish",
    response_model=ComprehensiveTrainingDetail,
)
def finish_comprehensive_session(
    session_id: int,
    body: ComprehensiveTrainingFinishRequest,
    session: SessionDependency,
) -> ComprehensiveTrainingDetail:
    training = _require_active_comprehensive_session(session, session_id)
    if body.discipline_score is not None and not 0 <= body.discipline_score <= 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="纪律评分必须在 0 到 100",
        )
    training.status = TrainingStatus.FINISHED
    training.review_notes = body.review_notes
    training.tags_json = json.dumps(body.tags, ensure_ascii=False)
    training.discipline_score = body.discipline_score
    training.finished_at = datetime.now(UTC)
    training.updated_at = training.finished_at
    session.commit()
    session.refresh(training)
    return _comprehensive_detail(session, training)


@router.get(
    "/comprehensive/sessions/{session_id}/ai-review",
    response_model=ComprehensiveTrainingAIReviewResponse,
)
def comprehensive_ai_review(
    session_id: int,
    session: SessionDependency,
) -> ComprehensiveTrainingAIReviewResponse:
    training = _require_comprehensive_session(session, session_id)
    detail = _comprehensive_detail(session, training)
    repeated_errors: list[str] = []
    if detail.trade_count == 0:
        repeated_errors.append("没有完成交易，无法评估选股和执行质量")
    if detail.max_drawdown > 0.05:
        repeated_errors.append("训练最大回撤偏大，需要降低单笔仓位或提前止损")
    if detail.win_rate < 0.4 and detail.trade_count >= 4:
        repeated_errors.append("卖出成交胜率偏低，需要复查买入确认条件")
    if not any(order.reason.strip() for order in detail.orders):
        repeated_errors.append("成交缺少买卖理由，训练样本难以复盘")
    if not repeated_errors:
        repeated_errors.append("未发现明显重复错误，下一轮应扩大样本继续验证")

    next_plan = [
        "每次买入前写清楚板块地位、买入理由、失效条件",
        "只在当前训练日推进后检查结果，避免提前看未来走势",
        "同一模式至少完成 20 笔后再判断策略是否有效",
    ]
    score = detail.session.discipline_score
    if score is None:
        score = max(
            0,
            min(100, 72 + int(detail.total_return * 100) - int(detail.max_drawdown * 200)),
        )
        if not any(order.reason.strip() for order in detail.orders):
            score -= 15
    return ComprehensiveTrainingAIReviewResponse(
        session_id=training.id,
        summary=(
            f"{training.name}：收益 {detail.total_return:.2%}，"
            f"成交 {detail.trade_count} 笔，胜率 {detail.win_rate:.2%}，"
            f"最大回撤 {detail.max_drawdown:.2%}。"
        ),
        repeated_errors=repeated_errors,
        next_plan=next_plan,
        execution_score=max(0, min(100, score)),
    )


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


@router.delete("/sessions")
def delete_all_training_sessions(session: SessionDependency) -> dict[str, int]:
    deleted = _service(session).delete_all_sessions()
    return {"deleted": deleted}


@router.delete("/sessions/{session_id}")
def delete_training_session(session_id: int, session: SessionDependency) -> dict[str, bool]:
    deleted = _service(session).delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="训练会话不存在")
    return {"deleted": True}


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
