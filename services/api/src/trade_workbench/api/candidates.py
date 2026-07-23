"""M3 候选池 API 端点。

DESIGN.md 8: /candidates/{date}, /candidates/{id}, /strategy-runs, /tasks/{id}。
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.schemas import (
    CandidateDetailRead,
    CandidateRead,
    StrategyRunRead,
    StrategyRunRequest,
    TradePlanRead,
)
from trade_workbench.repositories.analysis import CandidateRepository, StrategyRunRepository
from trade_workbench.services.strategy_engine import StrategyEngine

router = APIRouter(prefix="/api/v1", tags=["candidates"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.get("/candidates/{trade_date}", response_model=list[CandidateRead])
def list_candidates(
    trade_date: date,
    session: SessionDependency,
    strategy_type: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[CandidateRead]:
    """查询指定交易日候选列表，可按策略和状态筛选。"""
    repo = CandidateRepository(session)
    candidates = repo.list_by_date(trade_date, strategy_type, status_filter, limit, offset)
    return [CandidateRead.model_validate(c) for c in candidates]


@router.get("/candidates/detail/{candidate_id}", response_model=CandidateDetailRead)
def get_candidate_detail(candidate_id: int, session: SessionDependency) -> CandidateDetailRead:
    """候选详情，含评分、证据和次日计划。"""
    repo = CandidateRepository(session)
    candidate = repo.get(candidate_id)
    if candidate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="候选不存在")

    plan = repo.get_plan(candidate_id)
    plan_read = TradePlanRead.model_validate(plan) if plan else None

    return CandidateDetailRead(
        id=candidate.id,
        security_code=candidate.security_code,
        security_name=candidate.security_name,
        trade_date=candidate.trade_date,
        strategy_type=candidate.strategy_type,
        status=candidate.status,
        rank=candidate.rank,
        inclusion_reason=candidate.inclusion_reason,
        elimination_reason=candidate.elimination_reason,
        rule_version=candidate.rule_version,
        score_json=candidate.score_json,
        veto_json=candidate.veto_json,
        snapshot_json=candidate.snapshot_json,
        plan=plan_read,
    )


@router.post("/strategy-runs", response_model=StrategyRunRead)
def trigger_strategy_run(
    body: StrategyRunRequest,
    session: SessionDependency,
) -> StrategyRunRead:
    """触发策略运行，返回任务信息。"""
    engine = StrategyEngine(session)
    result = engine.run(body.strategy_type, body.trade_date)
    return StrategyRunRead.model_validate(result.run)


@router.get("/tasks/{task_id}", response_model=StrategyRunRead)
def get_task_status(task_id: int, session: SessionDependency) -> StrategyRunRead:
    """查询策略运行任务状态。"""
    run = StrategyRunRepository(session).get(task_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    return StrategyRunRead.model_validate(run)
