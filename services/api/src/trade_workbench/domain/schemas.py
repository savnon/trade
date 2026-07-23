from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from trade_workbench.domain.models import (
    CandidateStatus,
    Exchange,
    LimitEventType,
    MarketEmotion,
    NewsEventType,
    SectorTier,
    SecurityStatus,
    SourceLevel,
    StrategyType,
    TaskStatus,
)


class SecurityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    exchange: Exchange
    board: str
    status: SecurityStatus
    listed_on: date | None
    is_risk_warning: bool
    source: str
    observed_at: datetime


class MarketSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    limit_up_count: int
    limit_down_count: int
    broken_board_count: int
    max_streak: int
    emotion: MarketEmotion
    source: str
    observed_at: datetime


class DatabaseHealth(BaseModel):
    status: str
    dialect: str


# ---- M2: 短线研究 ----

class LimitEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    security_code: str
    security_name: str
    trade_date: date
    event_type: LimitEventType
    board_count: int
    first_touch_time: str | None
    last_seal_time: str | None
    open_count: int
    seal_duration_min: int | None
    seal_amount: Decimal | None
    is_tradable: bool
    sector_code: str | None
    source: str


class SectorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    sector_type: str
    version: str


class SectorSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sector_code: str
    trade_date: date
    limit_up_count: int
    max_board: int
    centerpiece_code: str | None
    tier: SectorTier
    echelon_gap: bool
    diffusion_speed: float
    strength_score: float


class MarketReviewResponse(BaseModel):
    """市场复盘聚合响应。"""
    trade_date: date
    snapshot: MarketSnapshotRead | None
    limit_events: list[LimitEventRead]
    emotion: MarketEmotion
    emotion_indicators: dict
    sectors: list[SectorSnapshotRead]


# ---- M3: 策略候选 ----

class StrategyDefinitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    strategy_type: StrategyType
    version: str
    is_active: bool


class CandidateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    security_code: str
    security_name: str
    trade_date: date
    strategy_type: StrategyType
    status: CandidateStatus
    rank: int
    inclusion_reason: str
    elimination_reason: str
    rule_version: str
    score_json: str
    veto_json: str


class CandidateDetailRead(CandidateRead):
    snapshot_json: str
    plan: "TradePlanRead | None" = None


class TradePlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    confirm_conditions: str
    invalidation_conditions: str
    watch_prices_json: str
    risk_notes: str


class StrategyRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    strategy_type: StrategyType
    trade_date: date
    status: TaskStatus
    rule_version: str
    started_at: datetime | None
    finished_at: datetime | None
    error_message: str | None


class StrategyRunRequest(BaseModel):
    strategy_type: StrategyType
    trade_date: date


class IngestTaskLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_type: str
    provider_name: str
    status: TaskStatus
    total: int
    upserted: int
    skipped: int
    errors_json: str
    started_at: datetime
    finished_at: datetime | None


# ---- M4: 信息与证据 ----


class SourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    level: SourceLevel
    credibility: float
    license_note: str | None


class NewsEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    url: str
    published_at: datetime
    scraped_at: datetime
    source_name: str
    source_level: SourceLevel
    event_type: NewsEventType
    summary: str
    related_codes_json: str
    is_duplicate: bool


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    candidate_id: int
    news_event_id: int | None
    stance: str
    fact: str
    source_name: str
    source_level: SourceLevel
    cited_at: datetime


class AIAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    candidate_id: int
    model_version: str
    prompt_version: str
    evidence_ids_json: str
    support_reasons: str
    counter_risks: str
    unknowns: str
    confidence: float
    is_available: bool
    fallback_reason: str | None


class NewsIngestRequest(BaseModel):
    codes: list[str] = []
    days: int = 3


# ---- M5: 回写与统计 ----


class OutcomeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    candidate_id: int
    check_date: date
    t_label: str
    open_return: Decimal | None
    high_return: Decimal | None
    close_return: Decimal | None
    is_tradable: bool


class OutcomeWritebackRequest(BaseModel):
    candidate_id: int
    check_date: date


class StrategyStatsResponse(BaseModel):
    strategy_type: str
    sample_size: int
    win_rate: float
    avg_profit: float
    avg_loss: float
    profit_loss_ratio: float
    max_drawdown: float
    tradable_rate: float
