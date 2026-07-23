"""采集任务日志 API。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.schemas import IngestTaskLogRead
from trade_workbench.repositories.analysis import TaskLogRepository

router = APIRouter(prefix="/api/v1", tags=["tasks"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.get("/ingest/tasks", response_model=list[IngestTaskLogRead])
def list_ingest_tasks(
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[IngestTaskLogRead]:
    """查询最近采集任务日志。"""
    logs = TaskLogRepository(session).list_recent(limit=limit)
    return [IngestTaskLogRead.model_validate(log) for log in logs]
