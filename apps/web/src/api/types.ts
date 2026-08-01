// ---- Enums (mirror backend) ----

export type MarketEmotion =
  | 'ice'
  | 'repair'
  | 'advance'
  | 'climax'
  | 'high_volatility'
  | 'retreat'
  | 'unknown'

export type LimitEventType =
  | 'first_board'
  | 'second_board'
  | 'nth_board'
  | 'broken_board'
  | 'limit_up'

export type SectorTier =
  | 'major'
  | 'strong_branch'
  | 'intraday_pulse'
  | 'noise'

export type StrategyType =
  | 'first_board'
  | 'two_into_three'
  | 'dragon_leader'

export type CandidateStatus =
  | 'active'
  | 'confirmed'
  | 'failed'
  | 'archived'

export type TaskStatus = 'pending' | 'running' | 'success' | 'failed'

// ---- Schemas ----

export interface HealthResponse {
  status: string
  service: string
  version: string
  timestamp: string
}

export interface MarketSnapshot {
  trade_date: string
  limit_up_count: number
  limit_down_count: number
  broken_board_count: number
  max_streak: number
  emotion: MarketEmotion
  source: string
  observed_at: string
}

export interface Security {
  code: string
  name: string
  exchange: string
  board: string
  status: string
  listed_on: string | null
  is_risk_warning: boolean
  source: string
  observed_at: string
}

export interface LimitEvent {
  security_code: string
  security_name: string
  trade_date: string
  event_type: LimitEventType
  board_count: number
  first_touch_time: string | null
  last_seal_time: string | null
  open_count: number
  seal_duration_min: number | null
  seal_amount: number | null
  is_tradable: boolean
  sector_code: string | null
  source: string
}

export interface SectorSnapshot {
  sector_code: string
  trade_date: string
  limit_up_count: number
  max_board: number
  centerpiece_code: string | null
  tier: SectorTier
  echelon_gap: boolean
  diffusion_speed: number
  strength_score: number
}

export interface EmotionIndicators {
  limit_up_count: number
  limit_down_count: number
  broken_board_ratio: number
  max_streak: number
  advance_ratio: number
}

export interface MarketReview {
  trade_date: string
  snapshot: MarketSnapshot | null
  limit_events: LimitEvent[]
  emotion: MarketEmotion
  emotion_indicators: EmotionIndicators
  sectors: SectorSnapshot[]
}

export interface MarketMover {
  security_code: string
  security_name: string
  sector: string | null
  trade_date: string
  open: number
  high: number
  low: number
  close: number
  prev_close: number | null
  change_pct: number
  amplitude_pct: number
  volume: number
  amount: number
}

export interface MarketBreadth {
  trade_date: string
  total: number
  up_count: number
  down_count: number
  flat_count: number
  above_5pct_count: number
  below_minus_5pct_count: number
  all_movers: MarketMover[]
  top_gainers: MarketMover[]
  top_losers: MarketMover[]
  top_amount: MarketMover[]
}

export interface OldDuckHeadCandidate {
  security_code: string
  security_name: string
  sector: string | null
  trade_date: string
  close: number
  score: number
  stage: string
  head_date: string
  head_price: number
  pullback_low: number
  impulse_return_pct: number
  pullback_depth_pct: number
  distance_to_head_pct: number
  volume_ratio: number
  ma5: number
  ma10: number
  ma20: number
  ma60: number | null
  reasons: string[]
}

export interface ReviewDate {
  trade_date: string
  bar_count: number
  has_snapshot: boolean
  sector_count: number
  limit_event_count: number
  candidate_count: number
  news_count: number
}

export interface ReviewHistoryItem {
  trade_date: string
  bar_count: number
  limit_event_count: number
  sector_count: number
  candidate_count: number
  news_count: number
  emotion: MarketEmotion
  limit_up_count: number
  limit_down_count: number
  broken_board_count: number
  max_streak: number
  top_sectors: SectorSnapshot[]
}

export interface Candidate {
  id: number
  security_code: string
  security_name: string
  trade_date: string
  strategy_type: StrategyType
  status: CandidateStatus
  rank: number
  inclusion_reason: string
  elimination_reason: string
  rule_version: string
  score_json: string
  veto_json: string
}

export interface TradePlan {
  confirm_conditions: string
  invalidation_conditions: string
  watch_prices_json: string
  risk_notes: string
}

export interface CandidateDetail extends Candidate {
  snapshot_json: string
  plan: TradePlan | null
}

export interface StrategyRun {
  id: number
  strategy_type: StrategyType
  trade_date: string
  status: TaskStatus
  rule_version: string
  started_at: string | null
  finished_at: string | null
  error_message: string | null
}

export interface StrategyRunRequest {
  strategy_type: StrategyType
  trade_date: string
}

export interface IngestTaskLog {
  id: number
  task_type: string
  provider_name: string
  status: TaskStatus
  total: number
  upserted: number
  skipped: number
  errors_json: string
  started_at: string
  finished_at: string | null
}

// ---- M4 types ----

export interface NewsEvent {
  id: number
  title: string
  url: string
  published_at: string
  scraped_at: string
  source_name: string
  source_level: string
  event_type: string
  summary: string
  related_codes_json: string
  is_duplicate: boolean
}

export interface Evidence {
  id: number
  candidate_id: number
  stance: string
  fact: string
  source_name: string
  source_level: string
  cited_at: string
}

export interface AIAnalysis {
  id: number
  candidate_id: number
  model_version: string
  prompt_version: string
  support_reasons: string
  counter_risks: string
  unknowns: string
  confidence: number
  is_available: boolean
}

// ---- M5 types ----

export interface Outcome {
  id: number
  candidate_id: number
  check_date: string
  t_label: string
  open_return: number | null
  high_return: number | null
  close_return: number | null
  is_tradable: boolean
}

export interface StrategyStats {
  strategy_type: string
  sample_size: number
  win_rate: number
  avg_profit: number
  avg_loss: number
  profit_loss_ratio: number
  max_drawdown: number
  tradable_rate: number
}

// ---- Training types ----

export type TrainingMode = 'replay' | 'blind' | 'live_paper'
export type TrainingStatus = 'active' | 'finished' | 'archived'
export type PaperOrderSide = 'buy' | 'sell'
export type PaperOrderType = 'market' | 'limit'
export type PaperOrderStatus = 'filled' | 'rejected'

export interface Bar {
  id: number
  security_id: number
  period: string
  observed_at: string
  open: number
  high: number
  low: number
  close: number
  volume: number
  amount: number
  source: string
}

export interface TrainingSession {
  id: number
  source_candidate_id: number | null
  security_code: string
  security_name: string
  trade_date: string
  mode: TrainingMode
  status: TrainingStatus
  initial_cash: number
  cash: number
  position_qty: number
  avg_cost: number
  realized_pnl: number
  current_bar_index: number
  review_notes: string
  tags_json: string
  discipline_score: number | null
  started_at: string
  finished_at: string | null
}

export interface PaperOrder {
  id: number
  session_id: number
  side: PaperOrderSide
  quantity: number
  order_type: PaperOrderType
  limit_price: number | null
  status: PaperOrderStatus
  bar_index: number
  submitted_at: string
  reason: string
  rejection_reason: string
}

export interface PaperFill {
  id: number
  session_id: number
  order_id: number
  side: PaperOrderSide
  quantity: number
  price: number
  fee: number
  pnl: number
  filled_at: string
}

export interface TrainingJournalEntry {
  id: number
  session_id: number
  bar_index: number
  entry_type: string
  content: string
  tags_json: string
  created_at: string
}

export interface TrainingSessionDetail extends TrainingSession {
  orders: PaperOrder[]
  fills: PaperFill[]
  journal_entries: TrainingJournalEntry[]
}

export interface TrainingReplay {
  session: TrainingSession
  period: string
  bars: Bar[]
  current_bar: Bar | null
  visible_count: number
  position_market_value: number
  floating_pnl: number
  equity: number
  progress: number
}

export interface TrainingStats {
  session_id: number
  security_code: string
  security_name: string
  trade_date: string
  mode: TrainingMode
  status: TrainingStatus
  total_return: number
  realized_pnl: number
  max_drawdown: number
  trade_count: number
  win_rate: number
  profit_loss_ratio: number
  discipline_score: number | null
}

export interface EquityCurvePoint {
  bar_index: number
  observed_at: string
  close: number
  cash: number
  position_qty: number
  market_value: number
  equity: number
  drawdown: number
}

export interface TradeMetric {
  sell_fill_id: number
  opened_bar_index: number
  closed_bar_index: number
  holding_bars: number
  quantity: number
  entry_price: number
  exit_price: number
  pnl: number
  return_rate: number
  r_multiple: number
}

export interface TrainingAIReview {
  session_id: number
  summary: string
  repeated_errors: string[]
  next_plan: string[]
  execution_score: number
}

export interface TrainingMarketAttribution {
  session_id: number
  market_emotion: MarketEmotion | null
  limit_up_count: number | null
  limit_down_count: number | null
  broken_board_count: number | null
  max_streak: number | null
  sector_code: string | null
  sector_tier: SectorTier | null
  sector_strength_score: number | null
  summary: string
}

export interface ComprehensiveStock {
  security_code: string
  security_name: string
  trade_date: string
  board: string
  sector_code: string
  close: number
  change_pct: number
  volume: number
  amount: number
}

export interface ComprehensiveSector {
  sector_code: string
  trade_date: string
  stock_count: number
  avg_change_pct: number
  up_count: number
  down_count: number
  strength_score: number
  stocks: ComprehensiveStock[]
}

export interface ComprehensiveTrainingContext {
  trade_date: string
  previous_trade_date: string | null
  has_full_year_data: boolean
  coverage_days: number
  security_count: number
  review: MarketReview | null
  limit_ladder: Record<string, LimitEvent[]>
  sector_ladder: ComprehensiveSector[]
  stock_pool: ComprehensiveStock[]
}

export type ComprehensiveTrainingMode =
  | 'dragon'
  | 'sector_main'
  | 'old_duck_head'
  | 'two_to_three'
  | 'first_board'

export interface ComprehensiveTrainingSessionCreate {
  start_date: string
  initial_cash: number
  mode: ComprehensiveTrainingMode
  name?: string
}

export interface ComprehensiveTrainingSession {
  id: number
  name: string
  start_date: string
  current_date: string
  mode: ComprehensiveTrainingMode
  status: TrainingStatus
  initial_cash: number
  cash: number
  realized_pnl: number
  review_notes: string
  tags_json: string
  discipline_score: number | null
  created_at: string
  updated_at: string
  finished_at: string | null
}

export interface ComprehensiveTrainingOrder {
  id: number
  session_id: number
  trade_date: string
  security_code: string
  security_name: string
  side: PaperOrderSide
  quantity: number
  price: number
  fee: number
  pnl: number
  reason: string
  plan: string
  risk: string
  created_at: string
}

export interface ComprehensiveTrainingJournalEntry {
  id: number
  session_id: number
  trade_date: string
  entry_type: string
  content: string
  tags_json: string
  created_at: string
}

export interface ComprehensiveTrainingPosition {
  security_code: string
  security_name: string
  quantity: number
  avg_cost: number
  last_price: number
  market_value: number
  floating_pnl: number
  return_rate: number
}

export interface ComprehensiveTrainingDetail {
  session: ComprehensiveTrainingSession
  context: ComprehensiveTrainingContext
  positions: ComprehensiveTrainingPosition[]
  orders: ComprehensiveTrainingOrder[]
  journal_entries: ComprehensiveTrainingJournalEntry[]
  market_value: number
  equity: number
  total_return: number
  max_drawdown: number
  win_rate: number
  trade_count: number
  can_see_trade_date: string
}

export interface ComprehensiveTrainingAIReview {
  session_id: number
  summary: string
  repeated_errors: string[]
  next_plan: string[]
  execution_score: number
}

// ---- Data download types ----

export type DownloadTaskStatus =
  | 'pending'
  | 'running'
  | 'paused'
  | 'success'
  | 'failed'
  | 'cancelled'

export type DownloadDataKind = 'securities' | 'calendar' | 'bars' | 'snapshots' | 'all'

export interface DataDownloadTaskCreate {
  name?: string
  provider_name?: string
  data_kind?: DownloadDataKind
  period?: string
  start_date?: string | null
  end_date?: string | null
  recent_year?: boolean
  codes?: string[]
  incremental?: boolean
  resume_enabled?: boolean
  force_refresh?: boolean
}

export interface DataDownloadTask {
  id: number
  name: string
  provider_name: string
  data_kind: DownloadDataKind
  period: string
  start_date: string
  end_date: string
  incremental: boolean
  resume_enabled: boolean
  force_refresh: boolean
  status: DownloadTaskStatus
  total_items: number
  completed_items: number
  total_rows: number
  upserted_rows: number
  skipped_rows: number
  failed_items: number
  current_item: string | null
  checkpoint_json: string
  errors_json: string
  options_json: string
  created_at: string
  started_at: string | null
  updated_at: string
  finished_at: string | null
  progress: number
  rows_per_second: number
}

export interface DataDownloadTaskLog {
  id: number
  task_id: number
  level: string
  item: string | null
  message: string
  total_rows: number
  upserted_rows: number
  skipped_rows: number
  error: string | null
  created_at: string
}

export interface DataDownloadTaskDetail extends DataDownloadTask {
  logs: DataDownloadTaskLog[]
  failed_codes: string[]
  done_codes: string[]
}

export interface DataCoverage {
  security_code: string
  security_name: string
  period: string
  first_bar: string | null
  last_bar: string | null
  rows: number
}

// ---- Settings ----

export interface AIModelConfig {
  id: number
  provider: string
  base_url: string
  model: string
  api_key_masked: string | null
  has_api_key: boolean
  temperature: number
  max_tokens: number
  timeout_seconds: number
  enabled: boolean
  created_at: string
  updated_at: string
}

export interface AIModelConfigUpdate {
  provider: string
  base_url: string
  model: string
  api_key?: string | null
  clear_api_key?: boolean
  temperature: number
  max_tokens: number
  timeout_seconds: number
  enabled: boolean
}

export interface AIModelConfigTestRequest {
  provider?: string
  base_url?: string
  model?: string
  api_key?: string | null
  temperature?: number
  max_tokens?: number
  timeout_seconds?: number
}

export interface AIModelConfigTestResponse {
  success: boolean
  provider: string
  model: string
  latency_ms: number
  response_preview: string
  error: string | null
}

export interface DatabaseSourceConfig {
  id: number
  engine: string
  host: string
  port: number
  database: string
  username: string
  password_masked: string | null
  has_password: boolean
  charset: string
  connect_timeout_seconds: number
  enabled: boolean
  sqlalchemy_url_preview: string
  restart_required: boolean
  created_at: string
  updated_at: string
}

export interface DatabaseSourceConfigUpdate {
  engine: string
  host: string
  port: number
  database: string
  username: string
  password?: string | null
  clear_password?: boolean
  charset: string
  connect_timeout_seconds: number
  enabled: boolean
}

export interface DatabaseSourceConfigTestRequest {
  engine?: string
  host?: string
  port?: number
  database?: string
  username?: string
  password?: string | null
  charset?: string
  connect_timeout_seconds?: number
}

export interface DatabaseSourceConfigTestResponse {
  success: boolean
  engine: string
  host: string
  port: number
  database: string
  latency_ms: number
  server_version: string | null
  dialect: string | null
  error: string | null
}

export interface AssistantChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface AssistantChatRequest {
  message: string
  page?: string
  path?: string
  history?: AssistantChatMessage[]
}

export interface AssistantChatResponse {
  answer: string
  model: string
  used_ai: boolean
  fallback_reason: string | null
  data_sources: string[]
}

// ---- Quant backtest ----

export interface FactorDefinition {
  id: number
  code: string
  name: string
  category: string
  description: string
  direction: number
  enabled: boolean
  version: string
  created_at: string
  updated_at: string
}

export interface QuantStrategyConfig {
  factors: Record<string, number>
  top_n: number
  max_positions: number
  max_position_pct: number
  min_amount: number
  min_price: number
  max_price: number
  holding_days: number
  rebalance_interval: number
  stop_loss_pct: number
  take_profit_pct: number
  fee_rate: number
  tax_rate: number
  slippage_rate: number
  exclude_st: boolean
}

export interface QuantStrategy {
  id: number
  name: string
  description: string
  universe: string
  config_json: string
  enabled: boolean
  created_at: string
  updated_at: string
}

export interface QuantStrategyCreate {
  name: string
  description?: string
  universe?: string
  config: QuantStrategyConfig
  enabled?: boolean
}

export interface QuantStrategyUpdate {
  name: string
  description?: string
  universe?: string
  config: QuantStrategyConfig
  enabled?: boolean
}

export type QuantBacktestStatus = 'pending' | 'running' | 'success' | 'failed'

export interface QuantBacktestRunRequest {
  strategy_id?: number | null
  name: string
  start_date: string
  end_date: string
  initial_cash: number
  config: QuantStrategyConfig
}

export interface QuantStrategyAssistantRequest {
  prompt: string
  base_config: QuantStrategyConfig
  strategy_name?: string
  use_ai?: boolean
}

export interface QuantStrategyAssistantRule {
  kind: string
  label: string
  value: string
}

export interface QuantStrategyAssistantResponse {
  name: string
  description: string
  config: QuantStrategyConfig
  python_code: string
  rules: QuantStrategyAssistantRule[]
  diagnostics: string[]
  warnings: string[]
  ai_used: boolean
}

export interface QuantStrategyAssistantCapability {
  title: string
  items: string[]
}

export interface QuantStrategyAssistantCapabilities {
  examples: string[]
  capabilities: QuantStrategyAssistantCapability[]
  supported_factors: string[]
}

export interface QuantBacktestRun {
  id: number
  strategy_id: number | null
  name: string
  start_date: string
  end_date: string
  initial_cash: number
  config_json: string
  status: QuantBacktestStatus
  total_return: number
  annual_return: number
  max_drawdown: number
  sharpe: number
  win_rate: number
  turnover: number
  trade_count: number
  error_message: string
  started_at: string
  finished_at: string | null
}

export interface QuantBacktestTrade {
  id: number
  run_id: number
  trade_date: string
  security_code: string
  security_name: string
  side: PaperOrderSide
  quantity: number
  price: number
  fee: number
  tax: number
  pnl: number
  reason: string
  holding_days: number
  created_at: string
}

export interface QuantBacktestEquityPoint {
  id: number
  run_id: number
  trade_date: string
  cash: number
  market_value: number
  equity: number
  drawdown: number
  position_count: number
}

export interface QuantBacktestBenchmarkPoint {
  trade_date: string
  strategy_return: number
  benchmark_return: number
  excess_return: number
}

export interface QuantBacktestMonthlyReturn {
  month: string
  return_rate: number
  trade_count: number
  win_rate: number
}

export interface QuantBacktestTradeStats {
  buy_count: number
  sell_count: number
  avg_pnl: number
  avg_win: number
  avg_loss: number
  best_trade: number
  worst_trade: number
  profit_factor: number
  avg_holding_days: number
  max_consecutive_losses: number
}

export interface QuantBacktestRiskStats {
  volatility: number
  downside_volatility: number
  sortino: number
  calmar: number
  best_day: number
  worst_day: number
  positive_days: number
  negative_days: number
  avg_position_count: number
  max_position_count: number
}

export interface QuantBacktestExposure {
  date: string
  cash_ratio: number
  position_count: number
}

export interface QuantBacktestFactorContribution {
  code: string
  name: string
  weight: number
  avg_value: number
  contribution: number
}

export interface QuantBacktestDataQuality {
  trade_days: number
  securities_seen: number
  missing_price_trades: number
  start_date: string | null
  end_date: string | null
  benchmark_available: boolean
}

export interface QuantBacktestAnalytics {
  benchmark: QuantBacktestBenchmarkPoint[]
  monthly_returns: QuantBacktestMonthlyReturn[]
  trade_stats: QuantBacktestTradeStats
  risk_stats: QuantBacktestRiskStats
  exposure: QuantBacktestExposure[]
  factor_contributions: QuantBacktestFactorContribution[]
  data_quality: QuantBacktestDataQuality
}

export interface QuantBacktestDetail {
  run: QuantBacktestRun
  equity: QuantBacktestEquityPoint[]
  trades: QuantBacktestTrade[]
  analytics: QuantBacktestAnalytics
  diagnostics: string[]
}
