from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from trade_workbench.domain.models import (
    CandidateStatus,
    DownloadDataKind,
    DownloadTaskStatus,
    Exchange,
    LimitEventType,
    MarketEmotion,
    NewsEventType,
    PaperOrderSide,
    PaperOrderStatus,
    PaperOrderType,
    QuantBacktestStatus,
    SectorTier,
    SecurityStatus,
    SourceLevel,
    StrategyType,
    TaskStatus,
    TrainingMode,
    TrainingStatus,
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


class MarketMoverRead(BaseModel):
    security_code: str
    security_name: str
    sector: str | None
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    prev_close: Decimal | None
    change_pct: float
    amplitude_pct: float
    volume: Decimal
    amount: Decimal


class MarketBreadthRead(BaseModel):
    trade_date: date
    total: int
    up_count: int
    down_count: int
    flat_count: int
    above_5pct_count: int
    below_minus_5pct_count: int
    all_movers: list[MarketMoverRead]
    top_gainers: list[MarketMoverRead]
    top_losers: list[MarketMoverRead]
    top_amount: list[MarketMoverRead]


class OldDuckHeadCandidateRead(BaseModel):
    security_code: str
    security_name: str
    sector: str | None
    trade_date: date
    close: Decimal
    score: float
    stage: str
    head_date: date
    head_price: Decimal
    pullback_low: Decimal
    impulse_return_pct: float
    pullback_depth_pct: float
    distance_to_head_pct: float
    volume_ratio: float
    ma5: Decimal
    ma10: Decimal
    ma20: Decimal
    ma60: Decimal | None
    reasons: list[str]


class ComprehensiveStockRead(BaseModel):
    security_code: str
    security_name: str
    trade_date: date
    board: str
    sector_code: str
    close: Decimal
    change_pct: float
    volume: Decimal
    amount: Decimal


class ComprehensiveSectorRead(BaseModel):
    sector_code: str
    trade_date: date
    stock_count: int
    avg_change_pct: float
    up_count: int
    down_count: int
    strength_score: float
    stocks: list[ComprehensiveStockRead]


class ComprehensiveTrainingContext(BaseModel):
    trade_date: date
    previous_trade_date: date | None
    has_full_year_data: bool
    coverage_days: int
    security_count: int
    review: MarketReviewResponse | None
    limit_ladder: dict[str, list[LimitEventRead]]
    sector_ladder: list[ComprehensiveSectorRead]
    stock_pool: list[ComprehensiveStockRead]


class ReviewDateRead(BaseModel):
    trade_date: date
    bar_count: int
    has_snapshot: bool
    sector_count: int
    limit_event_count: int
    candidate_count: int
    news_count: int


class ReviewHistoryItem(BaseModel):
    trade_date: date
    bar_count: int
    limit_event_count: int
    sector_count: int
    candidate_count: int
    news_count: int
    emotion: MarketEmotion
    limit_up_count: int
    limit_down_count: int
    broken_board_count: int
    max_streak: int
    top_sectors: list[SectorSnapshotRead]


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


# ---- M6: Training ----


class BarRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    security_id: int
    period: str
    observed_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    amount: Decimal
    source: str


class TrainingSessionCreate(BaseModel):
    security_code: str
    trade_date: date
    initial_cash: Decimal = Decimal("100000")
    mode: TrainingMode = TrainingMode.REPLAY
    source_candidate_id: int | None = None


class TrainingStepRequest(BaseModel):
    step: int = 1
    period: str = "daily"


class PaperOrderCreate(BaseModel):
    side: PaperOrderSide
    quantity: int
    order_type: PaperOrderType = PaperOrderType.MARKET
    limit_price: Decimal | None = None
    reason: str = ""
    period: str = "daily"


class TrainingJournalCreate(BaseModel):
    entry_type: str = "review"
    content: str
    tags: list[str] = []


class TrainingFinishRequest(BaseModel):
    review_notes: str = ""
    tags: list[str] = []
    discipline_score: int | None = None


class TrainingBatchCreate(BaseModel):
    trade_date: date
    strategy_type: StrategyType | None = None
    initial_cash: Decimal = Decimal("100000")
    mode: TrainingMode = TrainingMode.REPLAY


class PaperOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    side: PaperOrderSide
    quantity: int
    order_type: PaperOrderType
    limit_price: Decimal | None
    status: PaperOrderStatus
    bar_index: int
    submitted_at: datetime
    reason: str
    rejection_reason: str


class PaperFillRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    order_id: int
    side: PaperOrderSide
    quantity: int
    price: Decimal
    fee: Decimal
    pnl: Decimal
    filled_at: datetime


class TrainingJournalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    bar_index: int
    entry_type: str
    content: str
    tags_json: str
    created_at: datetime


class TrainingSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_candidate_id: int | None
    security_code: str
    security_name: str
    trade_date: date
    mode: TrainingMode
    status: TrainingStatus
    initial_cash: Decimal
    cash: Decimal
    position_qty: int
    avg_cost: Decimal
    realized_pnl: Decimal
    current_bar_index: int
    review_notes: str
    tags_json: str
    discipline_score: int | None
    started_at: datetime
    finished_at: datetime | None


# ---- M7: Data Download ----


class DataDownloadTaskCreate(BaseModel):
    name: str = "最近一年数据下载"
    provider_name: str = "akshare"
    data_kind: DownloadDataKind = DownloadDataKind.ALL
    period: str = "daily"
    start_date: date | None = None
    end_date: date | None = None
    recent_year: bool = True
    codes: list[str] = []
    incremental: bool = True
    resume_enabled: bool = True
    force_refresh: bool = False


class DataDownloadTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    provider_name: str
    data_kind: DownloadDataKind
    period: str
    start_date: date
    end_date: date
    incremental: bool
    resume_enabled: bool
    force_refresh: bool
    status: DownloadTaskStatus
    total_items: int
    completed_items: int
    total_rows: int
    upserted_rows: int
    skipped_rows: int
    failed_items: int
    current_item: str | None
    checkpoint_json: str
    errors_json: str
    options_json: str
    created_at: datetime
    started_at: datetime | None
    updated_at: datetime
    finished_at: datetime | None
    progress: float
    rows_per_second: float


class DataDownloadTaskLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    level: str
    item: str | None
    message: str
    total_rows: int
    upserted_rows: int
    skipped_rows: int
    error: str | None
    created_at: datetime


class DataDownloadTaskDetail(DataDownloadTaskRead):
    logs: list[DataDownloadTaskLogRead]
    failed_codes: list[str]
    done_codes: list[str]


class DataCoverageRead(BaseModel):
    security_code: str
    security_name: str
    period: str
    first_bar: datetime | None
    last_bar: datetime | None
    rows: int


class TrainingSessionDetail(TrainingSessionRead):
    orders: list[PaperOrderRead]
    fills: list[PaperFillRead]
    journal_entries: list[TrainingJournalRead]


class TrainingReplayResponse(BaseModel):
    session: TrainingSessionRead
    period: str
    bars: list[BarRead]
    current_bar: BarRead | None
    visible_count: int
    position_market_value: Decimal
    floating_pnl: Decimal
    equity: Decimal
    progress: float


class TrainingStatsResponse(BaseModel):
    session_id: int
    security_code: str
    security_name: str
    trade_date: date
    mode: TrainingMode
    status: TrainingStatus
    total_return: float
    realized_pnl: Decimal
    max_drawdown: float
    trade_count: int
    win_rate: float
    profit_loss_ratio: float
    discipline_score: int | None


class TrainingBatchCreateResponse(BaseModel):
    created: list[TrainingSessionRead]
    skipped: list[dict[str, str]]


class EquityCurvePointRead(BaseModel):
    bar_index: int
    observed_at: datetime
    close: Decimal
    cash: Decimal
    position_qty: int
    market_value: Decimal
    equity: Decimal
    drawdown: float


class TradeMetricRead(BaseModel):
    sell_fill_id: int
    opened_bar_index: int
    closed_bar_index: int
    holding_bars: int
    quantity: int
    entry_price: Decimal
    exit_price: Decimal
    pnl: Decimal
    return_rate: float
    r_multiple: float


class TrainingAIReviewResponse(BaseModel):
    session_id: int
    summary: str
    repeated_errors: list[str]
    next_plan: list[str]
    execution_score: int


class TrainingMarketAttributionResponse(BaseModel):
    session_id: int
    market_emotion: MarketEmotion | None
    limit_up_count: int | None
    limit_down_count: int | None
    broken_board_count: int | None
    max_streak: int | None
    sector_code: str | None
    sector_tier: SectorTier | None
    sector_strength_score: float | None
    summary: str


class ComprehensiveTrainingSessionCreate(BaseModel):
    start_date: date
    initial_cash: Decimal = Decimal("100000")
    mode: str = "dragon"
    name: str = ""


class ComprehensiveTrainingStepRequest(BaseModel):
    step: int = 1


class ComprehensiveTrainingOrderCreate(BaseModel):
    side: PaperOrderSide
    security_code: str
    quantity: int
    reason: str = ""
    plan: str = ""
    risk: str = ""


class ComprehensiveTrainingJournalCreate(BaseModel):
    entry_type: str = "review"
    content: str
    tags: list[str] = []


class ComprehensiveTrainingFinishRequest(BaseModel):
    review_notes: str = ""
    tags: list[str] = []
    discipline_score: int | None = None


class ComprehensiveTrainingSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    start_date: date
    current_date: date
    mode: str
    status: TrainingStatus
    initial_cash: Decimal
    cash: Decimal
    realized_pnl: Decimal
    review_notes: str
    tags_json: str
    discipline_score: int | None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None


class ComprehensiveTrainingOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    trade_date: date
    security_code: str
    security_name: str
    side: PaperOrderSide
    quantity: int
    price: Decimal
    fee: Decimal
    pnl: Decimal
    reason: str
    plan: str
    risk: str
    created_at: datetime


class ComprehensiveTrainingJournalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    trade_date: date
    entry_type: str
    content: str
    tags_json: str
    created_at: datetime


class ComprehensiveTrainingPositionRead(BaseModel):
    security_code: str
    security_name: str
    quantity: int
    avg_cost: Decimal
    last_price: Decimal
    market_value: Decimal
    floating_pnl: Decimal
    return_rate: float


class ComprehensiveTrainingDetail(BaseModel):
    session: ComprehensiveTrainingSessionRead
    context: ComprehensiveTrainingContext
    positions: list[ComprehensiveTrainingPositionRead]
    orders: list[ComprehensiveTrainingOrderRead]
    journal_entries: list[ComprehensiveTrainingJournalRead]
    market_value: Decimal
    equity: Decimal
    total_return: float
    max_drawdown: float
    win_rate: float
    trade_count: int
    can_see_trade_date: date


class ComprehensiveTrainingAIReviewResponse(BaseModel):
    session_id: int
    summary: str
    repeated_errors: list[str]
    next_plan: list[str]
    execution_score: int


# ---- Quant backtest ----


class FactorDefinitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    category: str
    description: str
    direction: int
    enabled: bool
    version: str
    created_at: datetime
    updated_at: datetime


class QuantStrategyConfig(BaseModel):
    factors: dict[str, float] = {
        "momentum_5d": 0.16,
        "momentum_20d": 0.12,
        "ma5_bias": 0.1,
        "volume_ratio_5": 0.1,
        "amount_rank": 0.1,
        "sector_strength": 0.1,
        "low_volatility_20d": 0.08,
        "atr_14": 0.06,
        "ma20_slope": 0.08,
        "price_volume_corr_10d": 0.04,
        "liquidity_shock": 0.04,
        "intraday_strength": 0.02,
    }
    top_n: int = 5
    max_positions: int = 5
    max_position_pct: float = 0.2
    min_amount: Decimal = Decimal("50000000")
    min_price: Decimal = Decimal("3")
    max_price: Decimal = Decimal("200")
    holding_days: int = 5
    rebalance_interval: int = 1
    stop_loss_pct: float = 0.08
    take_profit_pct: float = 0.2
    fee_rate: float = 0.0003
    tax_rate: float = 0.0005
    slippage_rate: float = 0.0005
    exclude_st: bool = True


class QuantStrategyCreate(BaseModel):
    name: str
    description: str = ""
    universe: str = "all_a"
    config: QuantStrategyConfig = QuantStrategyConfig()
    enabled: bool = True


class QuantStrategyUpdate(BaseModel):
    name: str
    description: str = ""
    universe: str = "all_a"
    config: QuantStrategyConfig = QuantStrategyConfig()
    enabled: bool = True


class QuantStrategyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    universe: str
    config_json: str
    enabled: bool
    created_at: datetime
    updated_at: datetime


class QuantBacktestRunRequest(BaseModel):
    strategy_id: int | None = None
    name: str = "短线多因子回测"
    start_date: date
    end_date: date
    initial_cash: Decimal = Decimal("1000000")
    config: QuantStrategyConfig = QuantStrategyConfig()


class QuantStrategyAssistantRequest(BaseModel):
    prompt: str
    base_config: QuantStrategyConfig = QuantStrategyConfig()
    strategy_name: str = ""
    use_ai: bool = True


class QuantStrategyAssistantRule(BaseModel):
    kind: str
    label: str
    value: str


class QuantStrategyAssistantResponse(BaseModel):
    name: str
    description: str
    config: QuantStrategyConfig
    python_code: str
    rules: list[QuantStrategyAssistantRule]
    diagnostics: list[str]
    warnings: list[str]
    ai_used: bool = False


class QuantStrategyAssistantCapability(BaseModel):
    title: str
    items: list[str]


class QuantStrategyAssistantCapabilities(BaseModel):
    examples: list[str]
    capabilities: list[QuantStrategyAssistantCapability]
    supported_factors: list[str]


class QuantBacktestRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    strategy_id: int | None
    name: str
    start_date: date
    end_date: date
    initial_cash: Decimal
    config_json: str
    status: QuantBacktestStatus
    total_return: float
    annual_return: float
    max_drawdown: float
    sharpe: float
    win_rate: float
    turnover: float
    trade_count: int
    error_message: str
    started_at: datetime
    finished_at: datetime | None


class QuantBacktestTradeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    trade_date: date
    security_code: str
    security_name: str
    side: PaperOrderSide
    quantity: int
    price: Decimal
    fee: Decimal
    tax: Decimal
    pnl: Decimal
    reason: str
    holding_days: int
    created_at: datetime


class QuantBacktestEquityPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    trade_date: date
    cash: Decimal
    market_value: Decimal
    equity: Decimal
    drawdown: float
    position_count: int


class QuantBacktestBenchmarkPoint(BaseModel):
    trade_date: date
    strategy_return: float
    benchmark_return: float
    excess_return: float


class QuantBacktestMonthlyReturn(BaseModel):
    month: str
    return_rate: float
    trade_count: int
    win_rate: float


class QuantBacktestTradeStats(BaseModel):
    buy_count: int
    sell_count: int
    avg_pnl: Decimal
    avg_win: Decimal
    avg_loss: Decimal
    best_trade: Decimal
    worst_trade: Decimal
    profit_factor: float
    avg_holding_days: float
    max_consecutive_losses: int


class QuantBacktestRiskStats(BaseModel):
    volatility: float
    downside_volatility: float
    sortino: float
    calmar: float
    best_day: float
    worst_day: float
    positive_days: int
    negative_days: int
    avg_position_count: float
    max_position_count: int


class QuantBacktestExposure(BaseModel):
    date: date
    cash_ratio: float
    position_count: int


class QuantBacktestFactorContribution(BaseModel):
    code: str
    name: str
    weight: float
    avg_value: float
    contribution: float


class QuantBacktestDataQuality(BaseModel):
    trade_days: int
    securities_seen: int
    missing_price_trades: int
    start_date: date | None
    end_date: date | None
    benchmark_available: bool


class QuantBacktestAnalytics(BaseModel):
    benchmark: list[QuantBacktestBenchmarkPoint]
    monthly_returns: list[QuantBacktestMonthlyReturn]
    trade_stats: QuantBacktestTradeStats
    risk_stats: QuantBacktestRiskStats
    exposure: list[QuantBacktestExposure]
    factor_contributions: list[QuantBacktestFactorContribution]
    data_quality: QuantBacktestDataQuality


class QuantBacktestDetail(BaseModel):
    run: QuantBacktestRunRead
    equity: list[QuantBacktestEquityPointRead]
    trades: list[QuantBacktestTradeRead]
    analytics: QuantBacktestAnalytics
    diagnostics: list[str] = []


# ---- Settings ----


class AIModelConfigRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    provider: str
    base_url: str
    model: str
    api_key_masked: str | None
    has_api_key: bool
    temperature: float
    max_tokens: int
    timeout_seconds: int
    enabled: bool
    created_at: datetime
    updated_at: datetime


class AIModelConfigUpdate(BaseModel):
    provider: str = "openai-compatible"
    base_url: str = ""
    model: str = ""
    api_key: str | None = None
    clear_api_key: bool = False
    temperature: float = 0.2
    max_tokens: int = 2000
    timeout_seconds: int = 60
    enabled: bool = False


class AIModelConfigTestRequest(BaseModel):
    provider: str | None = None
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    timeout_seconds: int | None = None


class AIModelConfigTestResponse(BaseModel):
    success: bool
    provider: str
    model: str
    latency_ms: int
    response_preview: str
    error: str | None = None


class DatabaseSourceConfigRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    engine: str
    host: str
    port: int
    database: str
    username: str
    password_masked: str | None
    has_password: bool
    charset: str
    connect_timeout_seconds: int
    enabled: bool
    sqlalchemy_url_preview: str
    restart_required: bool
    created_at: datetime
    updated_at: datetime


class DatabaseSourceConfigUpdate(BaseModel):
    engine: str = "mysql8"
    host: str = "127.0.0.1"
    port: int = 3306
    database: str = "trade"
    username: str = "root"
    password: str | None = None
    clear_password: bool = False
    charset: str = "utf8mb4"
    connect_timeout_seconds: int = 5
    enabled: bool = False


class DatabaseSourceConfigTestRequest(BaseModel):
    engine: str | None = None
    host: str | None = None
    port: int | None = None
    database: str | None = None
    username: str | None = None
    password: str | None = None
    charset: str | None = None
    connect_timeout_seconds: int | None = None


class DatabaseSourceConfigTestResponse(BaseModel):
    success: bool
    engine: str
    host: str
    port: int
    database: str
    latency_ms: int
    server_version: str | None = None
    dialect: str | None = None
    error: str | None = None


class AssistantChatMessage(BaseModel):
    role: str
    content: str


class AssistantChatRequest(BaseModel):
    message: str
    page: str = ""
    path: str = ""
    history: list[AssistantChatMessage] = []


class AssistantChatResponse(BaseModel):
    answer: str
    model: str
    used_ai: bool
    fallback_reason: str | None = None
    data_sources: list[str] = []
