from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.schemas import MarketSnapshotRead, SecurityRead
from trade_workbench.repositories.market import MarketRepository

router = APIRouter(prefix="/api/v1", tags=["market"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.get("/securities", response_model=list[SecurityRead])
def list_securities(
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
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


@router.get("/market/snapshots/{trade_date}", response_model=MarketSnapshotRead)
def get_market_snapshot(trade_date: date, session: SessionDependency) -> MarketSnapshotRead:
    snapshot = MarketRepository(session).get_market_snapshot(trade_date)
    if snapshot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="市场快照不存在")
    return MarketSnapshotRead.model_validate(snapshot)
