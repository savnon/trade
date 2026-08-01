from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from trade_workbench.api.analytics import router as analytics_router
from trade_workbench.api.assistant import router as assistant_router
from trade_workbench.api.candidates import router as candidates_router
from trade_workbench.api.downloads import router as downloads_router
from trade_workbench.api.market import router as market_router
from trade_workbench.api.news import router as news_router
from trade_workbench.api.quant import router as quant_router
from trade_workbench.api.review import router as review_router
from trade_workbench.api.settings import router as settings_router
from trade_workbench.api.tasks import router as tasks_router
from trade_workbench.api.training import router as training_router
from trade_workbench.db.session import get_session
from trade_workbench.domain.schemas import DatabaseHealth


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    timestamp: datetime
    database: DatabaseHealth


app = FastAPI(
    title="A股短线研究工作台 API",
    version="0.1.0",
    description="为市场复盘、候选池与证据链提供版本化接口。",
)
app.include_router(market_router)
app.include_router(review_router)
app.include_router(candidates_router)
app.include_router(tasks_router)
app.include_router(news_router)
app.include_router(analytics_router)
app.include_router(training_router)
app.include_router(downloads_router)
app.include_router(settings_router)
app.include_router(assistant_router)
app.include_router(quant_router)
SessionDependency = Annotated[Session, Depends(get_session)]


def database_health(session: Session) -> DatabaseHealth:
    try:
        session.execute(text("SELECT 1"))
        return DatabaseHealth(status="ok", dialect=session.bind.dialect.name)
    except SQLAlchemyError:
        dialect = session.bind.dialect.name if session.bind is not None else "unknown"
        return DatabaseHealth(status="error", dialect=dialect)


@app.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
def health(session: SessionDependency) -> HealthResponse:
    database = database_health(session)
    return HealthResponse(
        status="ok" if database.status == "ok" else "degraded",
        service="trade-workbench-api",
        version=app.version,
        timestamp=datetime.now(UTC),
        database=database,
    )
