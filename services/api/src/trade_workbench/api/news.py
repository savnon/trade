"""M4: 消息与 AI 研究 API 端点。"""
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from trade_workbench.db.session import get_session
from trade_workbench.domain.schemas import (
    AIAnalysisRead,
    EvidenceRead,
    NewsEventRead,
    NewsIngestRequest,
)
from trade_workbench.repositories.analysis import (
    AIAnalysisRepository,
    EvidenceRepository,
    NewsEventRepository,
)
from trade_workbench.services.news_ai import NewsIngestService

router = APIRouter(prefix="/api/v1", tags=["news_ai"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.get("/news/events", response_model=list[NewsEventRead])
def list_news_events(
    session: SessionDependency,
    code: Annotated[str | None, Query()] = None,
    event_type: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[NewsEventRead]:
    """查询新闻/公告事件列表。"""
    events = NewsEventRepository(session).list(
        code=code, event_type=event_type, limit=limit
    )
    return [NewsEventRead.model_validate(e) for e in events]


@router.get("/news/events/{event_id}", response_model=NewsEventRead)
def get_news_event(event_id: int, session: SessionDependency) -> NewsEventRead:
    """查询单条新闻事件。"""
    event = NewsEventRepository(session).get(event_id)
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="事件不存在")
    return NewsEventRead.model_validate(event)


@router.post("/news/ingest", response_model=list[NewsEventRead])
def ingest_news(body: NewsIngestRequest, session: SessionDependency) -> list[NewsEventRead]:
    """触发消息采集（当前为模拟数据）。"""
    service = NewsIngestService(session)
    results: list[NewsEventRead] = []
    now = datetime.now(UTC)
    codes = body.codes if body.codes else ["600519", "000001", "300750"]
    titles = [
        "政策利好推动板块上行",
        "公司发布业绩预告",
        "大股东减持公告",
        "回购股份方案",
    ]

    for i, code in enumerate(codes):
        title = f"{code} {titles[i % len(titles)]}"
        url = f"https://example.com/news/{code}/{now.strftime('%Y%m%d%H%M%S')}{i}"
        event = service.ingest_one(
            title=title,
            url=url,
            published_at=now - timedelta(hours=i + 1),
            source_name="模拟数据源",
            summary=f"关于 {code} 的模拟公告内容。",
        )
        results.append(NewsEventRead.model_validate(event))

    return results


@router.get("/evidence/{candidate_id}", response_model=list[EvidenceRead])
def list_evidence(candidate_id: int, session: SessionDependency) -> list[EvidenceRead]:
    """查询候选关联的证据列表。"""
    evidence = EvidenceRepository(session).list_by_candidate(candidate_id)
    return [EvidenceRead.model_validate(e) for e in evidence]


@router.get("/ai-analysis/{candidate_id}", response_model=AIAnalysisRead)
def get_ai_analysis(candidate_id: int, session: SessionDependency) -> AIAnalysisRead:
    """获取候选的 AI 研究输出。"""
    analysis = AIAnalysisRepository(session).get_by_candidate(candidate_id)
    if analysis is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="AI 分析不存在"
        )
    return AIAnalysisRead.model_validate(analysis)
