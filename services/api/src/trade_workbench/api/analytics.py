"""M5: 表现回写与统计 API 端点。"""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.schemas import (
    OutcomeRead,
    OutcomeWritebackRequest,
    StrategyStatsResponse,
)
from trade_workbench.services.outcome_stats import OutcomeService, StatisticsService

router = APIRouter(prefix="/api/v1", tags=["analytics"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.get("/outcomes/{candidate_id}", response_model=list[OutcomeRead])
def list_outcomes(candidate_id: int, session: SessionDependency) -> list[OutcomeRead]:
    """查询候选的 T+1/T+3/T+5 表现。"""
    service = OutcomeService(session)
    outcomes = service.list_by_candidate(candidate_id)
    return [OutcomeRead.model_validate(o) for o in outcomes]


@router.post("/outcomes/writeback", response_model=list[OutcomeRead])
def writeback_outcomes(
    body: OutcomeWritebackRequest, session: SessionDependency
) -> list[OutcomeRead]:
    """回写候选表现（T+1/T+3/T+5）。"""
    service = OutcomeService(session)
    outcomes = service.writeback(body.candidate_id, body.check_date)
    return [OutcomeRead.model_validate(o) for o in outcomes]


@router.get("/analytics/strategies", response_model=list[StrategyStatsResponse])
def strategy_stats(
    session: SessionDependency,
    strategy_type: Annotated[str | None, Query()] = None,
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
) -> list[StrategyStatsResponse]:
    """策略统计：胜率、盈亏比、最大回撤、可成交率。"""
    service = StatisticsService(session)
    stats = service.compute_stats(strategy_type, start_date, end_date)
    return [StrategyStatsResponse(**s) for s in stats]
