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
  related_codes: string[]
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
