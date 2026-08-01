from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from trade_workbench.db.base import Base


class Exchange(StrEnum):
    SHANGHAI = "SSE"
    SHENZHEN = "SZSE"


class SecurityStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELISTED = "delisted"


class MarketEmotion(StrEnum):
    ICE = "ice"
    REPAIR = "repair"
    ADVANCE = "advance"
    CLIMAX = "climax"
    HIGH_VOLATILITY = "high_volatility"
    RETREAT = "retreat"
    UNKNOWN = "unknown"


class SectorTier(StrEnum):
    MAJOR = "major"           # 主线
    STRONG_BRANCH = "strong_branch"   # 强支线
    INTRADAY_PULSE = "intraday_pulse"  # 日内脉冲
    NOISE = "noise"           # 跟风噪音


class LimitEventType(StrEnum):
    FIRST_BOARD = "first_board"       # 首板
    SECOND_BOARD = "second_board"     # 二板
    NTH_BOARD = "nth_board"           # N板
    BROKEN_BOARD = "broken_board"     # 炸板
    LIMIT_UP = "limit_up"             # 涨停（未区分板数）


class CandidateStatus(StrEnum):
    ACTIVE = "active"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    ARCHIVED = "archived"


class StrategyType(StrEnum):
    FIRST_BOARD = "first_board"
    TWO_INTO_THREE = "two_into_three"
    DRAGON_LEADER = "dragon_leader"


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


class TrainingMode(StrEnum):
    REPLAY = "replay"
    BLIND = "blind"
    LIVE_PAPER = "live_paper"


class TrainingStatus(StrEnum):
    ACTIVE = "active"
    FINISHED = "finished"
    ARCHIVED = "archived"


class PaperOrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


class PaperOrderType(StrEnum):
    MARKET = "market"
    LIMIT = "limit"


class PaperOrderStatus(StrEnum):
    FILLED = "filled"
    REJECTED = "rejected"


class DownloadTaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class DownloadDataKind(StrEnum):
    SECURITIES = "securities"
    CALENDAR = "calendar"
    BARS = "bars"
    SNAPSHOTS = "snapshots"
    ALL = "all"


class QuantBacktestStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


class Security(Base):
    __tablename__ = "securities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(6), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(64))
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange, native_enum=False))
    board: Mapped[str] = mapped_column(String(32), default="main")
    sector: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[SecurityStatus] = mapped_column(
        Enum(SecurityStatus, native_enum=False), default=SecurityStatus.ACTIVE
    )
    listed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_risk_warning: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    bars: Mapped[list[Bar]] = relationship(back_populates="security")


class TradingCalendar(Base):
    __tablename__ = "trading_calendar"

    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    exchange: Mapped[Exchange] = mapped_column(
        Enum(Exchange, native_enum=False), primary_key=True
    )
    is_open: Mapped[bool] = mapped_column(Boolean)
    rule_version: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Bar(Base):
    __tablename__ = "bars"
    __table_args__ = (
        Index("ix_bars_security_period_time", "security_id", "period", "observed_at", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    security_id: Mapped[int] = mapped_column(ForeignKey("securities.id"), index=True)
    period: Mapped[str] = mapped_column(String(16))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    open: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    high: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    low: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    close: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    volume: Mapped[Decimal] = mapped_column(Numeric(24, 4))
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 4))
    source: Mapped[str] = mapped_column(String(64))

    security: Mapped[Security] = relationship(back_populates="bars")


class MarketSnapshot(Base):
    __tablename__ = "market_snapshots"

    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    limit_up_count: Mapped[int] = mapped_column(Integer)
    limit_down_count: Mapped[int] = mapped_column(Integer)
    broken_board_count: Mapped[int] = mapped_column(Integer)
    max_streak: Mapped[int] = mapped_column(Integer)
    emotion: Mapped[MarketEmotion] = mapped_column(
        Enum(MarketEmotion, native_enum=False), default=MarketEmotion.UNKNOWN
    )
    source: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ========================================================================
# M2: 短线研究对象 — LimitEvent / Sector / SectorSnapshot
# ========================================================================


class LimitEvent(Base):
    """涨停/跌停/炸板事件。"""

    __tablename__ = "limit_events"
    __table_args__ = (
        Index("ix_limit_events_code_date", "security_code", "trade_date", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    security_code: Mapped[str] = mapped_column(String(6), index=True)
    security_name: Mapped[str] = mapped_column(String(64))
    trade_date: Mapped[date] = mapped_column(Date)
    event_type: Mapped[LimitEventType] = mapped_column(
        Enum(LimitEventType, native_enum=False)
    )
    board_count: Mapped[int] = mapped_column(Integer, default=0)
    first_touch_time: Mapped[str | None] = mapped_column(String(8), nullable=True)
    last_seal_time: Mapped[str | None] = mapped_column(String(8), nullable=True)
    open_count: Mapped[int] = mapped_column(Integer, default=0)
    seal_duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    seal_amount: Mapped[Decimal | None] = mapped_column(Numeric(24, 4), nullable=True)
    is_tradable: Mapped[bool] = mapped_column(Boolean, default=True)
    sector_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Sector(Base):
    """板块定义。"""

    __tablename__ = "sectors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(64))
    sector_type: Mapped[str] = mapped_column(String(32), default="concept")
    constituents_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SectorSnapshot(Base):
    """板块日内快照。"""

    __tablename__ = "sector_snapshots"
    __table_args__ = (
        Index("ix_sector_snapshots_code_date", "sector_code", "trade_date", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sector_code: Mapped[str] = mapped_column(String(64), index=True)
    trade_date: Mapped[date] = mapped_column(Date)
    limit_up_count: Mapped[int] = mapped_column(Integer, default=0)
    max_board: Mapped[int] = mapped_column(Integer, default=0)
    centerpiece_code: Mapped[str | None] = mapped_column(String(6), nullable=True)
    tier: Mapped[SectorTier] = mapped_column(
        Enum(SectorTier, native_enum=False), default=SectorTier.NOISE
    )
    echelon_gap: Mapped[bool] = mapped_column(Boolean, default=False)
    diffusion_speed: Mapped[float] = mapped_column(Float, default=0.0)
    strength_score: Mapped[float] = mapped_column(Float, default=0.0)
    source: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ========================================================================
# M3: 策略与候选 — StrategyDefinition / Candidate / TradePlan / StrategyRun
# ========================================================================


class StrategyDefinition(Base):
    """策略定义（版本化）。"""

    __tablename__ = "strategy_definitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    strategy_type: Mapped[StrategyType] = mapped_column(
        Enum(StrategyType, native_enum=False)
    )
    version: Mapped[str] = mapped_column(String(32))
    rules_json: Mapped[str] = mapped_column(Text)
    risk_vetos_json: Mapped[str] = mapped_column(Text, default="[]")
    weight_json: Mapped[str] = mapped_column(Text, default="{}")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FactorDefinition(Base):
    """Versioned quant factor definition."""

    __tablename__ = "factor_definitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(32), default="alpha")
    description: Mapped[str] = mapped_column(Text, default="")
    direction: Mapped[int] = mapped_column(Integer, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[str] = mapped_column(String(32), default="1.0.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FactorValue(Base):
    """Daily factor value for one security."""

    __tablename__ = "factor_values"
    __table_args__ = (
        Index("ix_factor_values_code_date", "factor_code", "trade_date"),
        Index(
            "ix_factor_values_factor_security_date",
            "factor_code",
            "security_code",
            "trade_date",
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    factor_code: Mapped[str] = mapped_column(String(64), index=True)
    security_code: Mapped[str] = mapped_column(String(6), index=True)
    trade_date: Mapped[date] = mapped_column(Date, index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    version: Mapped[str] = mapped_column(String(32), default="1.0.0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class QuantStrategy(Base):
    """User configurable quant strategy."""

    __tablename__ = "quant_strategies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    universe: Mapped[str] = mapped_column(String(32), default="all_a")
    config_json: Mapped[str] = mapped_column(Text, default="{}")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class QuantBacktestRun(Base):
    """Persisted backtest run and metrics."""

    __tablename__ = "quant_backtest_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    strategy_id: Mapped[int | None] = mapped_column(
        ForeignKey("quant_strategies.id"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(128))
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date] = mapped_column(Date, index=True)
    initial_cash: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    config_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[QuantBacktestStatus] = mapped_column(
        Enum(QuantBacktestStatus, native_enum=False), default=QuantBacktestStatus.PENDING
    )
    total_return: Mapped[float] = mapped_column(Float, default=0.0)
    annual_return: Mapped[float] = mapped_column(Float, default=0.0)
    max_drawdown: Mapped[float] = mapped_column(Float, default=0.0)
    sharpe: Mapped[float] = mapped_column(Float, default=0.0)
    win_rate: Mapped[float] = mapped_column(Float, default=0.0)
    turnover: Mapped[float] = mapped_column(Float, default=0.0)
    trade_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    trades: Mapped[list[QuantBacktestTrade]] = relationship(back_populates="run")
    equity_points: Mapped[list[QuantBacktestEquityPoint]] = relationship(back_populates="run")


class QuantBacktestTrade(Base):
    __tablename__ = "quant_backtest_trades"
    __table_args__ = (
        Index("ix_quant_backtest_trades_run_date", "run_id", "trade_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("quant_backtest_runs.id"), index=True)
    trade_date: Mapped[date] = mapped_column(Date, index=True)
    security_code: Mapped[str] = mapped_column(String(6), index=True)
    security_name: Mapped[str] = mapped_column(String(64))
    side: Mapped[PaperOrderSide] = mapped_column(Enum(PaperOrderSide, native_enum=False))
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    fee: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    tax: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    pnl: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    reason: Mapped[str] = mapped_column(Text, default="")
    holding_days: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    run: Mapped[QuantBacktestRun] = relationship(back_populates="trades")


class QuantBacktestEquityPoint(Base):
    __tablename__ = "quant_backtest_equity_points"
    __table_args__ = (
        Index("ix_quant_backtest_equity_points_run_date", "run_id", "trade_date", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("quant_backtest_runs.id"), index=True)
    trade_date: Mapped[date] = mapped_column(Date, index=True)
    cash: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    market_value: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    equity: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    drawdown: Mapped[float] = mapped_column(Float, default=0.0)
    position_count: Mapped[int] = mapped_column(Integer, default=0)

    run: Mapped[QuantBacktestRun] = relationship(back_populates="equity_points")


class Candidate(Base):
    """策略候选。"""

    __tablename__ = "candidates"
    __table_args__ = (
        Index("ix_candidates_date_strategy", "trade_date", "strategy_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    strategy_run_id: Mapped[int] = mapped_column(ForeignKey("strategy_runs.id"), index=True)
    security_code: Mapped[str] = mapped_column(String(6), index=True)
    security_name: Mapped[str] = mapped_column(String(64))
    trade_date: Mapped[date] = mapped_column(Date)
    strategy_type: Mapped[StrategyType] = mapped_column(
        Enum(StrategyType, native_enum=False)
    )
    status: Mapped[CandidateStatus] = mapped_column(
        Enum(CandidateStatus, native_enum=False), default=CandidateStatus.ACTIVE
    )
    rank: Mapped[int] = mapped_column(Integer, default=0)
    inclusion_reason: Mapped[str] = mapped_column(Text, default="")
    elimination_reason: Mapped[str] = mapped_column(Text, default="")
    rule_version: Mapped[str] = mapped_column(String(32))
    score_json: Mapped[str] = mapped_column(Text, default="{}")
    veto_json: Mapped[str] = mapped_column(Text, default="[]")
    snapshot_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TradePlan(Base):
    """次日观察计划。"""

    __tablename__ = "trade_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id"), unique=True, index=True)
    confirm_conditions: Mapped[str] = mapped_column(Text, default="")
    invalidation_conditions: Mapped[str] = mapped_column(Text, default="")
    watch_prices_json: Mapped[str] = mapped_column(Text, default="[]")
    risk_notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StrategyRun(Base):
    """策略运行记录。"""

    __tablename__ = "strategy_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    strategy_type: Mapped[StrategyType] = mapped_column(
        Enum(StrategyType, native_enum=False)
    )
    trade_date: Mapped[date] = mapped_column(Date)
    status: Mapped[TaskStatus] = mapped_column(
        Enum(TaskStatus, native_enum=False), default=TaskStatus.PENDING
    )
    input_snapshot_json: Mapped[str] = mapped_column(Text, default="{}")
    output_candidate_ids: Mapped[str] = mapped_column(Text, default="[]")
    rule_version: Mapped[str] = mapped_column(String(32))
    code_version: Mapped[str] = mapped_column(String(32), default="0.1.0")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    candidates: Mapped[list[Candidate]] = relationship(back_populates="strategy_run")


Candidate.strategy_run = relationship("StrategyRun", back_populates="candidates")


# ========================================================================
# 采集任务日志
# ========================================================================


class IngestTaskLog(Base):
    """采集任务日志（持久化）。"""

    __tablename__ = "ingest_task_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_type: Mapped[str] = mapped_column(String(64), index=True)
    provider_name: Mapped[str] = mapped_column(String(64))
    status: Mapped[TaskStatus] = mapped_column(
        Enum(TaskStatus, native_enum=False), default=TaskStatus.PENDING
    )
    total: Mapped[int] = mapped_column(Integer, default=0)
    upserted: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    errors_json: Mapped[str] = mapped_column(Text, default="[]")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ========================================================================
# M4: 信息与证据 — Source / NewsEvent / Evidence / AIAnalysis
# ========================================================================


class SourceLevel(StrEnum):
    OFFICIAL = "official"       # 交易所/公司公告
    AUTHORIZED = "authorized"   # 授权新闻源
    RESEARCH = "research"       # 研报
    AGGREGATOR = "aggregator"   # 聚合转载


class NewsEventType(StrEnum):
    POLICY = "policy"           # 政策
    ORDER = "order"             # 订单
    EARNINGS = "earnings"       # 业绩
    MA = "ma"                    # 并购
    BUYBACK = "buyback"         # 回购
    REDUCTION = "reduction"     # 减持
    REGULATION = "regulation"   # 监管
    CLARIFICATION = "clarification"  # 澄清
    OTHER = "other"


class Source(Base):
    """信息来源。"""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    level: Mapped[SourceLevel] = mapped_column(
        Enum(SourceLevel, native_enum=False), default=SourceLevel.AGGREGATOR
    )
    credibility: Mapped[float] = mapped_column(Float, default=0.5)
    license_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NewsEvent(Base):
    """公告/新闻/研报事件。"""

    __tablename__ = "news_events"
    __table_args__ = (
        Index("ix_news_events_published", "published_at"),
        Index("ix_news_events_type", "event_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(512))
    url: Mapped[str] = mapped_column(String(1024), index=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source_name: Mapped[str] = mapped_column(String(128), index=True)
    source_level: Mapped[SourceLevel] = mapped_column(
        Enum(SourceLevel, native_enum=False), default=SourceLevel.AGGREGATOR
    )
    event_type: Mapped[NewsEventType] = mapped_column(
        Enum(NewsEventType, native_enum=False), default=NewsEventType.OTHER
    )
    summary: Mapped[str] = mapped_column(Text, default="")
    related_codes_json: Mapped[str] = mapped_column(Text, default="[]")
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    duplicate_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("news_events.id"), nullable=True
    )
    entities_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Evidence(Base):
    """证据 — 关联候选的事实引用。"""

    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id"), index=True)
    news_event_id: Mapped[int | None] = mapped_column(
        ForeignKey("news_events.id"), nullable=True
    )
    stance: Mapped[str] = mapped_column(String(16))  # support / counter / unknown
    fact: Mapped[str] = mapped_column(Text)
    source_name: Mapped[str] = mapped_column(String(128))
    source_level: Mapped[SourceLevel] = mapped_column(
        Enum(SourceLevel, native_enum=False), default=SourceLevel.AGGREGATOR
    )
    cited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AIAnalysis(Base):
    """AI 研究输出 — 固定结构。"""

    __tablename__ = "ai_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id"), index=True)
    model_version: Mapped[str] = mapped_column(String(64))
    prompt_version: Mapped[str] = mapped_column(String(32))
    evidence_ids_json: Mapped[str] = mapped_column(Text, default="[]")
    support_reasons: Mapped[str] = mapped_column(Text, default="")
    counter_risks: Mapped[str] = mapped_column(Text, default="")
    unknowns: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    fallback_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AIModelConfig(Base):
    """Persistent AI model connection settings."""

    __tablename__ = "ai_model_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), default="openai-compatible")
    base_url: Mapped[str] = mapped_column(String(512), default="")
    model: Mapped[str] = mapped_column(String(128), default="")
    api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    temperature: Mapped[float] = mapped_column(Float, default=0.2)
    max_tokens: Mapped[int] = mapped_column(Integer, default=2000)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=60)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DatabaseSourceConfig(Base):
    """Persistent external database source settings."""

    __tablename__ = "database_source_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    engine: Mapped[str] = mapped_column(String(32), default="mysql8")
    host: Mapped[str] = mapped_column(String(128), default="127.0.0.1")
    port: Mapped[int] = mapped_column(Integer, default=3306)
    database: Mapped[str] = mapped_column(String(128), default="trade")
    username: Mapped[str] = mapped_column(String(128), default="root")
    password: Mapped[str | None] = mapped_column(Text, nullable=True)
    charset: Mapped[str] = mapped_column(String(32), default="utf8mb4")
    connect_timeout_seconds: Mapped[int] = mapped_column(Integer, default=5)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ========================================================================
# M5: 回写与统计 — Outcome
# ========================================================================


class Outcome(Base):
    """候选 T+1/T+3/T+5 表现回写。"""

    __tablename__ = "outcomes"
    __table_args__ = (
        Index("ix_outcomes_candidate_check", "candidate_id", "t_label", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id"), index=True)
    check_date: Mapped[date] = mapped_column(Date)
    t_label: Mapped[str] = mapped_column(String(8))  # T+1, T+3, T+5
    open_return: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    high_return: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    close_return: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    is_tradable: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ========================================================================
# M6: 训练闭环 - 回放 / 模拟交易 / 复盘
# ========================================================================


class TrainingSession(Base):
    """历史行情回放训练会话。"""

    __tablename__ = "training_sessions"
    __table_args__ = (
        Index("ix_training_sessions_code_date", "security_code", "trade_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_candidate_id: Mapped[int | None] = mapped_column(
        ForeignKey("candidates.id"), nullable=True, index=True
    )
    security_code: Mapped[str] = mapped_column(String(6), index=True)
    security_name: Mapped[str] = mapped_column(String(64))
    trade_date: Mapped[date] = mapped_column(Date)
    mode: Mapped[TrainingMode] = mapped_column(
        Enum(TrainingMode, native_enum=False), default=TrainingMode.REPLAY
    )
    status: Mapped[TrainingStatus] = mapped_column(
        Enum(TrainingStatus, native_enum=False), default=TrainingStatus.ACTIVE
    )
    initial_cash: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    cash: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    position_qty: Mapped[int] = mapped_column(Integer, default=0)
    avg_cost: Mapped[Decimal] = mapped_column(Numeric(18, 8), default=Decimal("0"))
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    current_bar_index: Mapped[int] = mapped_column(Integer, default=0)
    review_notes: Mapped[str] = mapped_column(Text, default="")
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    discipline_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    orders: Mapped[list[PaperOrder]] = relationship(back_populates="session")
    fills: Mapped[list[PaperFill]] = relationship(back_populates="session")
    journal_entries: Mapped[list[TrainingJournalEntry]] = relationship(back_populates="session")


class ComprehensiveTrainingSession(Base):
    """Market-wide short-term replay session."""

    __tablename__ = "comprehensive_training_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    start_date: Mapped[date] = mapped_column(Date, index=True)
    current_date: Mapped[date] = mapped_column(Date, index=True)
    mode: Mapped[str] = mapped_column(String(32), default="dragon")
    status: Mapped[TrainingStatus] = mapped_column(
        Enum(TrainingStatus, native_enum=False), default=TrainingStatus.ACTIVE
    )
    initial_cash: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    cash: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    review_notes: Mapped[str] = mapped_column(Text, default="")
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    discipline_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    orders: Mapped[list[ComprehensiveTrainingOrder]] = relationship(back_populates="session")
    journal_entries: Mapped[list[ComprehensiveTrainingJournalEntry]] = relationship(
        back_populates="session"
    )


class ComprehensiveTrainingOrder(Base):
    __tablename__ = "comprehensive_training_orders"
    __table_args__ = (
        Index("ix_comprehensive_orders_session_date", "session_id", "trade_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("comprehensive_training_sessions.id"), index=True
    )
    trade_date: Mapped[date] = mapped_column(Date, index=True)
    security_code: Mapped[str] = mapped_column(String(6), index=True)
    security_name: Mapped[str] = mapped_column(String(64))
    side: Mapped[PaperOrderSide] = mapped_column(Enum(PaperOrderSide, native_enum=False))
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    fee: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    pnl: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    reason: Mapped[str] = mapped_column(Text, default="")
    plan: Mapped[str] = mapped_column(Text, default="")
    risk: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    session: Mapped[ComprehensiveTrainingSession] = relationship(back_populates="orders")


class ComprehensiveTrainingJournalEntry(Base):
    __tablename__ = "comprehensive_training_journal_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("comprehensive_training_sessions.id"), index=True
    )
    trade_date: Mapped[date] = mapped_column(Date, index=True)
    entry_type: Mapped[str] = mapped_column(String(24), default="review")
    content: Mapped[str] = mapped_column(Text)
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    session: Mapped[ComprehensiveTrainingSession] = relationship(back_populates="journal_entries")


class DataDownloadTask(Base):
    """数据下载任务，支持区间、增量、断点和状态监控。"""

    __tablename__ = "data_download_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    provider_name: Mapped[str] = mapped_column(String(64), default="akshare")
    data_kind: Mapped[DownloadDataKind] = mapped_column(
        Enum(DownloadDataKind, native_enum=False), default=DownloadDataKind.ALL
    )
    period: Mapped[str] = mapped_column(String(16), default="daily")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    incremental: Mapped[bool] = mapped_column(Boolean, default=True)
    resume_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    force_refresh: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[DownloadTaskStatus] = mapped_column(
        Enum(DownloadTaskStatus, native_enum=False), default=DownloadTaskStatus.PENDING
    )
    total_items: Mapped[int] = mapped_column(Integer, default=0)
    completed_items: Mapped[int] = mapped_column(Integer, default=0)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    upserted_rows: Mapped[int] = mapped_column(Integer, default=0)
    skipped_rows: Mapped[int] = mapped_column(Integer, default=0)
    failed_items: Mapped[int] = mapped_column(Integer, default=0)
    current_item: Mapped[str | None] = mapped_column(String(64), nullable=True)
    checkpoint_json: Mapped[str] = mapped_column(Text, default="{}")
    errors_json: Mapped[str] = mapped_column(Text, default="[]")
    options_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DataDownloadTaskLog(Base):
    __tablename__ = "data_download_task_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("data_download_tasks.id"), index=True)
    level: Mapped[str] = mapped_column(String(16), default="info")
    item: Mapped[str | None] = mapped_column(String(128), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    upserted_rows: Mapped[int] = mapped_column(Integer, default=0)
    skipped_rows: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PaperOrder(Base):
    """训练会话中的模拟订单。"""

    __tablename__ = "paper_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("training_sessions.id"), index=True)
    side: Mapped[PaperOrderSide] = mapped_column(Enum(PaperOrderSide, native_enum=False))
    quantity: Mapped[int] = mapped_column(Integer)
    order_type: Mapped[PaperOrderType] = mapped_column(
        Enum(PaperOrderType, native_enum=False), default=PaperOrderType.MARKET
    )
    limit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    status: Mapped[PaperOrderStatus] = mapped_column(
        Enum(PaperOrderStatus, native_enum=False), default=PaperOrderStatus.FILLED
    )
    bar_index: Mapped[int] = mapped_column(Integer)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text, default="")
    rejection_reason: Mapped[str] = mapped_column(Text, default="")

    session: Mapped[TrainingSession] = relationship(back_populates="orders")
    fills: Mapped[list[PaperFill]] = relationship(back_populates="order")


class PaperFill(Base):
    """训练会话中的模拟成交。"""

    __tablename__ = "paper_fills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("training_sessions.id"), index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("paper_orders.id"), index=True)
    side: Mapped[PaperOrderSide] = mapped_column(Enum(PaperOrderSide, native_enum=False))
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    fee: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    pnl: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    filled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    session: Mapped[TrainingSession] = relationship(back_populates="fills")
    order: Mapped[PaperOrder] = relationship(back_populates="fills")


class TrainingJournalEntry(Base):
    """训练计划、情绪、错误与复盘记录。"""

    __tablename__ = "training_journal_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("training_sessions.id"), index=True)
    bar_index: Mapped[int] = mapped_column(Integer, default=0)
    entry_type: Mapped[str] = mapped_column(String(24), default="review")
    content: Mapped[str] = mapped_column(Text)
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    session: Mapped[TrainingSession] = relationship(back_populates="journal_entries")
