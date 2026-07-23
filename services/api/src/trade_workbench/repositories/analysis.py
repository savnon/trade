"""市场复盘、候选、任务、消息、证据和表现数据的 Repository。"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from trade_workbench.domain.models import (
    AIAnalysis,
    Candidate,
    Evidence,
    IngestTaskLog,
    LimitEvent,
    NewsEvent,
    Outcome,
    SectorSnapshot,
    StrategyRun,
    TradePlan,
)


class LimitEventRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_by_date(self, trade_date: date) -> list[LimitEvent]:
        return list(
            self.session.scalars(
                select(LimitEvent).where(LimitEvent.trade_date == trade_date)
            )
        )


class SectorRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_snapshots(self, trade_date: date) -> list[SectorSnapshot]:
        return list(
            self.session.scalars(
                select(SectorSnapshot)
                .where(SectorSnapshot.trade_date == trade_date)
                .order_by(SectorSnapshot.strength_score.desc())
            )
        )


class CandidateRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_by_date(
        self,
        trade_date: date,
        strategy_type: str | None = None,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Candidate]:
        stmt = select(Candidate).where(Candidate.trade_date == trade_date)
        if strategy_type:
            stmt = stmt.where(Candidate.strategy_type == strategy_type)
        if status:
            stmt = stmt.where(Candidate.status == status)
        stmt = stmt.order_by(Candidate.rank).offset(offset).limit(limit)
        return list(self.session.scalars(stmt))

    def get(self, candidate_id: int) -> Candidate | None:
        return self.session.get(Candidate, candidate_id)

    def get_plan(self, candidate_id: int) -> TradePlan | None:
        return self.session.scalar(
            select(TradePlan).where(TradePlan.candidate_id == candidate_id)
        )


class StrategyRunRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, run_id: int) -> StrategyRun | None:
        return self.session.get(StrategyRun, run_id)

    def list_recent(self, limit: int = 20) -> list[StrategyRun]:
        return list(
            self.session.scalars(
                select(StrategyRun)
                .order_by(StrategyRun.started_at.desc())
                .limit(limit)
            )
        )


class TaskLogRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, log: IngestTaskLog) -> None:
        self.session.add(log)

    def list_recent(self, limit: int = 50) -> list[IngestTaskLog]:
        return list(
            self.session.scalars(
                select(IngestTaskLog)
                .order_by(IngestTaskLog.started_at.desc())
                .limit(limit)
            )
        )


class NewsEventRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(
        self,
        code: str | None = None,
        event_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[NewsEvent]:
        stmt = select(NewsEvent).where(NewsEvent.is_duplicate.is_(False))
        if event_type:
            stmt = stmt.where(NewsEvent.event_type == event_type)
        if code:
            stmt = stmt.where(NewsEvent.related_codes_json.contains(code))
        stmt = stmt.order_by(NewsEvent.published_at.desc()).offset(offset).limit(limit)
        return list(self.session.scalars(stmt))

    def get(self, event_id: int) -> NewsEvent | None:
        return self.session.get(NewsEvent, event_id)

    def find_by_url(self, url: str) -> NewsEvent | None:
        return self.session.scalar(
            select(NewsEvent).where(NewsEvent.url == url)
        )

    def add(self, event: NewsEvent) -> None:
        self.session.add(event)

    def find_similar(self, _title: str, hours: int = 24) -> list[NewsEvent]:
        """Find potential duplicates by title similarity within time window."""
        cutoff = datetime.now(UTC) - timedelta(hours=hours)
        return list(
            self.session.scalars(
                select(NewsEvent)
                .where(NewsEvent.published_at >= cutoff)
                .order_by(NewsEvent.published_at.desc())
                .limit(100)
            )
        )


class EvidenceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_by_candidate(self, candidate_id: int) -> list[Evidence]:
        return list(
            self.session.scalars(
                select(Evidence)
                .where(Evidence.candidate_id == candidate_id)
                .order_by(Evidence.cited_at.desc())
            )
        )

    def add(self, evidence: Evidence) -> None:
        self.session.add(evidence)


class AIAnalysisRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_candidate(self, candidate_id: int) -> AIAnalysis | None:
        return self.session.scalar(
            select(AIAnalysis)
            .where(AIAnalysis.candidate_id == candidate_id)
            .order_by(AIAnalysis.created_at.desc())
        )

    def add(self, analysis: AIAnalysis) -> None:
        self.session.add(analysis)


class OutcomeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_by_candidate(self, candidate_id: int) -> list[Outcome]:
        return list(
            self.session.scalars(
                select(Outcome)
                .where(Outcome.candidate_id == candidate_id)
                .order_by(Outcome.t_label)
            )
        )

    def add(self, outcome: Outcome) -> None:
        self.session.add(outcome)

    def list_all(
        self,
        strategy_type: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[tuple[Outcome, Candidate]]:
        """List outcomes joined with candidates for statistics."""
        stmt = select(Outcome, Candidate).join(
            Candidate, Outcome.candidate_id == Candidate.id
        )
        if strategy_type:
            stmt = stmt.where(Candidate.strategy_type == strategy_type)
        if start_date:
            stmt = stmt.where(Outcome.check_date >= start_date)
        if end_date:
            stmt = stmt.where(Outcome.check_date <= end_date)
        return list(self.session.execute(stmt).all())
