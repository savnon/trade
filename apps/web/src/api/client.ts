import type {
  AIModelConfig,
  AIModelConfigTestRequest,
  AIModelConfigTestResponse,
  AIModelConfigUpdate,
  AssistantChatRequest,
  AssistantChatResponse,
  Candidate,
  CandidateDetail,
  ComprehensiveStock,
  ComprehensiveTrainingAIReview,
  ComprehensiveTrainingContext,
  ComprehensiveTrainingDetail,
  ComprehensiveTrainingMode,
  ComprehensiveTrainingSession,
  ComprehensiveTrainingSessionCreate,
  DataCoverage,
  DataDownloadTask,
  DataDownloadTaskCreate,
  DataDownloadTaskDetail,
  DataDownloadTaskLog,
  DatabaseSourceConfig,
  DatabaseSourceConfigTestRequest,
  DatabaseSourceConfigTestResponse,
  DatabaseSourceConfigUpdate,
  Bar,
  EquityCurvePoint,
  HealthResponse,
  IngestTaskLog,
  MarketBreadth,
  MarketReview,
  NewsEvent,
  Outcome,
  OldDuckHeadCandidate,
  PaperOrder,
  PaperOrderSide,
  FactorDefinition,
  QuantBacktestDetail,
  QuantBacktestRun,
  QuantBacktestRunRequest,
  QuantStrategyAssistantCapabilities,
  QuantStrategyAssistantRequest,
  QuantStrategyAssistantResponse,
  QuantStrategy,
  QuantStrategyCreate,
  QuantStrategyUpdate,
  ReviewDate,
  ReviewHistoryItem,
  Security,
  StrategyRun,
  StrategyRunRequest,
  StrategyStats,
  TrainingJournalEntry,
  TrainingAIReview,
  TrainingMarketAttribution,
  TrainingMode,
  TrainingReplay,
  TrainingSession,
  TrainingSessionDetail,
  TrainingStats,
  TradeMetric,
} from './types'

const BASE = '/api/v1'

async function fetchJson<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...options?.headers },
    ...options,
  })
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText)
    throw new Error(`${res.status} ${detail}`)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

// ---- Health ----

export function getHealth(): Promise<HealthResponse> {
  return fetchJson(`${BASE}/health`)
}

// ---- Market Review ----

export function getMarketReview(date: string): Promise<MarketReview> {
  return fetchJson(`${BASE}/market/review/${date}`)
}

export function getMarketMovers(date: string, limit = 30): Promise<MarketBreadth> {
  const qs = new URLSearchParams({ limit: String(limit) })
  return fetchJson(`${BASE}/market/movers/${date}?${qs}`)
}

export function getSecurities(limit = 6000): Promise<Security[]> {
  const qs = new URLSearchParams({ limit: String(limit) })
  return fetchJson(`${BASE}/securities?${qs}`)
}

export function getOldDuckHeadCandidates(
  date?: string,
  limit = 50,
): Promise<OldDuckHeadCandidate[]> {
  const qs = new URLSearchParams({ limit: String(limit) })
  if (date) qs.set('trade_date', date)
  return fetchJson(`${BASE}/market/patterns/old-duck-head?${qs}`)
}

export function runMarketReview(date: string): Promise<MarketReview> {
  return fetchJson(`${BASE}/market/run-review/${date}`, { method: 'POST' })
}

export function getLimitEvents(date: string): Promise<MarketReview['limit_events']> {
  return fetchJson(`${BASE}/market/limit-events/${date}`)
}

export function getSectors(date: string): Promise<MarketReview['sectors']> {
  return fetchJson(`${BASE}/sectors/${date}`)
}

export function getReviewDates(limit = 120): Promise<ReviewDate[]> {
  const qs = new URLSearchParams({ limit: String(limit) })
  return fetchJson(`${BASE}/review/dates?${qs}`)
}

export function getReviewHistory(limit = 60): Promise<ReviewHistoryItem[]> {
  const qs = new URLSearchParams({ limit: String(limit) })
  return fetchJson(`${BASE}/review/history?${qs}`)
}

// ---- Candidates ----

export function getCandidates(
  date: string,
  params?: { strategy_type?: string; status?: string },
): Promise<Candidate[]> {
  const qs = new URLSearchParams()
  if (params?.strategy_type) qs.set('strategy_type', params.strategy_type)
  if (params?.status) qs.set('status', params.status)
  const suffix = qs.toString() ? `?${qs}` : ''
  return fetchJson(`${BASE}/candidates/${date}${suffix}`)
}

export function getCandidateDetail(id: number): Promise<CandidateDetail> {
  return fetchJson(`${BASE}/candidates/detail/${id}`)
}

export function triggerStrategyRun(req: StrategyRunRequest): Promise<StrategyRun> {
  return fetchJson(`${BASE}/strategy-runs`, {
    method: 'POST',
    body: JSON.stringify(req),
  })
}

export function getTaskStatus(taskId: number): Promise<StrategyRun> {
  return fetchJson(`${BASE}/tasks/${taskId}`)
}

// ---- Ingest Tasks ----

export function getIngestTasks(): Promise<IngestTaskLog[]> {
  return fetchJson(`${BASE}/ingest/tasks`)
}

// ---- M4: News & AI ----

export function getNewsEvents(params?: {
  code?: string
  event_type?: string
  limit?: number
}): Promise<NewsEvent[]> {
  const qs = new URLSearchParams()
  if (params?.code) qs.set('code', params.code)
  if (params?.event_type) qs.set('event_type', params.event_type)
  if (params?.limit) qs.set('limit', String(params.limit))
  const suffix = qs.toString() ? `?${qs}` : ''
  return fetchJson(`${BASE}/news/events${suffix}`)
}

// ---- M5: Analytics ----

export function getStrategyStats(params?: {
  strategy_type?: string
  start_date?: string
  end_date?: string
}): Promise<StrategyStats[]> {
  const qs = new URLSearchParams()
  if (params?.strategy_type) qs.set('strategy_type', params.strategy_type)
  if (params?.start_date) qs.set('start_date', params.start_date)
  if (params?.end_date) qs.set('end_date', params.end_date)
  const suffix = qs.toString() ? `?${qs}` : ''
  return fetchJson(`${BASE}/analytics/strategies${suffix}`)
}

export function getOutcomes(candidateId: number): Promise<Outcome[]> {
  return fetchJson(`${BASE}/outcomes/${candidateId}`)
}

// ---- M6: Training ----

export function createTrainingSession(body: {
  security_code: string
  trade_date: string
  initial_cash: number
  mode: TrainingMode
  source_candidate_id?: number | null
}): Promise<TrainingSession> {
  return fetchJson(`${BASE}/training/sessions`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function createTrainingSessionsFromCandidates(body: {
  trade_date: string
  strategy_type?: string
  initial_cash: number
  mode: TrainingMode
}): Promise<{ created: TrainingSession[]; skipped: { security_code: string; security_name: string; reason: string }[] }> {
  return fetchJson(`${BASE}/training/sessions/from-candidates`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export interface TrainingFilterParams {
  security_code?: string
  trade_date?: string
  mode?: string
  status?: string
  tag?: string
  min_return?: string
  max_return?: string
}

function trainingQuery(params?: TrainingFilterParams): string {
  const qs = new URLSearchParams()
  Object.entries(params ?? {}).forEach(([key, value]) => {
    if (value !== undefined && value !== '') qs.set(key, value)
  })
  return qs.toString() ? `?${qs}` : ''
}

export function getTrainingSessions(params?: TrainingFilterParams): Promise<TrainingSession[]> {
  return fetchJson(`${BASE}/training/sessions${trainingQuery(params)}`)
}

export function getTrainingSession(id: number): Promise<TrainingSessionDetail> {
  return fetchJson(`${BASE}/training/sessions/${id}`)
}

export function deleteTrainingSession(id: number): Promise<{ deleted: boolean }> {
  return fetchJson(`${BASE}/training/sessions/${id}`, {
    method: 'DELETE',
  })
}

export function deleteAllTrainingSessions(): Promise<{ deleted: number }> {
  return fetchJson(`${BASE}/training/sessions`, {
    method: 'DELETE',
  })
}

export function getTrainingReplay(id: number, period = 'daily'): Promise<TrainingReplay> {
  const qs = new URLSearchParams({ period })
  return fetchJson(`${BASE}/training/sessions/${id}/replay?${qs}`)
}

export function getTrainingEquityCurve(id: number): Promise<EquityCurvePoint[]> {
  return fetchJson(`${BASE}/training/sessions/${id}/equity-curve`)
}

export function getTrainingTradeMetrics(id: number): Promise<TradeMetric[]> {
  return fetchJson(`${BASE}/training/sessions/${id}/trade-metrics`)
}

export function getTrainingAIReview(id: number): Promise<TrainingAIReview> {
  return fetchJson(`${BASE}/training/sessions/${id}/ai-review`)
}

export function writebackTrainingToCandidate(id: number): Promise<Outcome> {
  return fetchJson(`${BASE}/training/sessions/${id}/writeback-candidate`, {
    method: 'POST',
  })
}

export function getTrainingMarketAttribution(id: number): Promise<TrainingMarketAttribution> {
  return fetchJson(`${BASE}/training/sessions/${id}/market-attribution`)
}

export function stepTrainingReplay(id: number, step: number, period = 'daily'): Promise<TrainingReplay> {
  return fetchJson(`${BASE}/training/sessions/${id}/step`, {
    method: 'POST',
    body: JSON.stringify({ step, period }),
  })
}

export function placeTrainingOrder(
  id: number,
  body: { side: PaperOrderSide; quantity: number; reason: string; period?: string },
): Promise<PaperOrder> {
  return fetchJson(`${BASE}/training/sessions/${id}/orders`, {
    method: 'POST',
    body: JSON.stringify({ ...body, order_type: 'market', period: body.period ?? 'daily' }),
  })
}

export function addTrainingJournal(
  id: number,
  body: { entry_type: string; content: string; tags: string[] },
): Promise<TrainingJournalEntry> {
  return fetchJson(`${BASE}/training/sessions/${id}/journal`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function finishTrainingSession(
  id: number,
  body: { review_notes: string; tags: string[]; discipline_score: number | null },
): Promise<TrainingSession> {
  return fetchJson(`${BASE}/training/sessions/${id}/finish`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function getTrainingStats(params?: TrainingFilterParams): Promise<TrainingStats[]> {
  return fetchJson(`${BASE}/training/stats${trainingQuery(params)}`)
}

export function getComprehensiveTrainingContext(
  tradeDate: string,
  limit = 300,
): Promise<ComprehensiveTrainingContext> {
  const qs = new URLSearchParams({ limit: String(limit) })
  return fetchJson(`${BASE}/training/comprehensive/context/${tradeDate}?${qs}`)
}

export function searchComprehensiveStocks(
  tradeDate: string,
  q: string,
  limit = 200,
): Promise<ComprehensiveStock[]> {
  const qs = new URLSearchParams({ limit: String(limit) })
  if (q.trim()) qs.set('q', q.trim())
  return fetchJson(`${BASE}/training/comprehensive/stocks/${tradeDate}?${qs}`)
}

export function createComprehensiveTrainingSession(
  body: ComprehensiveTrainingSessionCreate,
): Promise<ComprehensiveTrainingDetail> {
  return fetchJson(`${BASE}/training/comprehensive/sessions`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function getComprehensiveTrainingSessions(): Promise<ComprehensiveTrainingSession[]> {
  return fetchJson(`${BASE}/training/comprehensive/sessions`)
}

export function getComprehensiveTrainingSession(id: number): Promise<ComprehensiveTrainingDetail> {
  return fetchJson(`${BASE}/training/comprehensive/sessions/${id}`)
}

export function stepComprehensiveTrainingSession(
  id: number,
  step: number,
): Promise<ComprehensiveTrainingDetail> {
  return fetchJson(`${BASE}/training/comprehensive/sessions/${id}/step`, {
    method: 'POST',
    body: JSON.stringify({ step }),
  })
}

export function placeComprehensiveTrainingOrder(
  id: number,
  body: {
    side: PaperOrderSide
    security_code: string
    quantity: number
    reason: string
    plan: string
    risk: string
  },
): Promise<ComprehensiveTrainingDetail> {
  return fetchJson(`${BASE}/training/comprehensive/sessions/${id}/orders`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function addComprehensiveTrainingJournal(
  id: number,
  body: { entry_type: string; content: string; tags: string[] },
): Promise<ComprehensiveTrainingDetail> {
  return fetchJson(`${BASE}/training/comprehensive/sessions/${id}/journal`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function finishComprehensiveTrainingSession(
  id: number,
  body: { review_notes: string; tags: string[]; discipline_score: number | null },
): Promise<ComprehensiveTrainingDetail> {
  return fetchJson(`${BASE}/training/comprehensive/sessions/${id}/finish`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function getComprehensiveTrainingAIReview(
  id: number,
): Promise<ComprehensiveTrainingAIReview> {
  return fetchJson(`${BASE}/training/comprehensive/sessions/${id}/ai-review`)
}

export type { ComprehensiveTrainingMode }

export function getSecurityBars(
  code: string,
  params?: { period?: string; end_date?: string; limit?: number },
): Promise<Bar[]> {
  const qs = new URLSearchParams({
    period: params?.period ?? 'daily',
    limit: String(params?.limit ?? 260),
  })
  if (params?.end_date) qs.set('end_date', params.end_date)
  return fetchJson(`${BASE}/securities/${code}/bars?${qs}`)
}

// ---- Data Downloads ----

export function createDataDownloadTask(
  body: DataDownloadTaskCreate,
): Promise<DataDownloadTask> {
  return fetchJson(`${BASE}/downloads/tasks`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function resumeDataDownloadTask(taskId: number): Promise<DataDownloadTask> {
  return fetchJson(`${BASE}/downloads/tasks/${taskId}/resume`, {
    method: 'POST',
  })
}

export function cancelDataDownloadTask(taskId: number): Promise<DataDownloadTask> {
  return fetchJson(`${BASE}/downloads/tasks/${taskId}/cancel`, {
    method: 'POST',
  })
}

export function retryFailedDataDownloadTask(taskId: number): Promise<DataDownloadTask> {
  return fetchJson(`${BASE}/downloads/tasks/${taskId}/retry-failed`, {
    method: 'POST',
  })
}

export async function deleteDataDownloadTask(taskId: number): Promise<void> {
  await fetchJson<unknown>(`${BASE}/downloads/tasks/${taskId}`, {
    method: 'DELETE',
  })
}

export function getDataDownloadTasks(limit = 100): Promise<DataDownloadTask[]> {
  const qs = new URLSearchParams({ limit: String(limit) })
  return fetchJson(`${BASE}/downloads/tasks?${qs}`)
}

export function getDataDownloadTaskDetail(
  taskId: number,
  logLimit = 300,
): Promise<DataDownloadTaskDetail> {
  const qs = new URLSearchParams({ log_limit: String(logLimit) })
  return fetchJson(`${BASE}/downloads/tasks/${taskId}/detail?${qs}`)
}

export function getDataDownloadTaskLogs(
  taskId: number,
  limit = 300,
): Promise<DataDownloadTaskLog[]> {
  const qs = new URLSearchParams({ limit: String(limit) })
  return fetchJson(`${BASE}/downloads/tasks/${taskId}/logs?${qs}`)
}

export function getDataCoverage(period = 'daily', limit = 200): Promise<DataCoverage[]> {
  const qs = new URLSearchParams({ period, limit: String(limit) })
  return fetchJson(`${BASE}/downloads/coverage?${qs}`)
}

// ---- Settings ----

export function getAIModelConfig(): Promise<AIModelConfig> {
  return fetchJson(`${BASE}/settings/ai-model`)
}

export function saveAIModelConfig(body: AIModelConfigUpdate): Promise<AIModelConfig> {
  return fetchJson(`${BASE}/settings/ai-model`, {
    method: 'PUT',
    body: JSON.stringify(body),
  })
}

export function testAIModelConfig(
  body: AIModelConfigTestRequest,
): Promise<AIModelConfigTestResponse> {
  return fetchJson(`${BASE}/settings/ai-model/test`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function getDatabaseSourceConfig(): Promise<DatabaseSourceConfig> {
  return fetchJson(`${BASE}/settings/database-source`)
}

export function saveDatabaseSourceConfig(
  body: DatabaseSourceConfigUpdate,
): Promise<DatabaseSourceConfig> {
  return fetchJson(`${BASE}/settings/database-source`, {
    method: 'PUT',
    body: JSON.stringify(body),
  })
}

export function testDatabaseSourceConfig(
  body: DatabaseSourceConfigTestRequest,
): Promise<DatabaseSourceConfigTestResponse> {
  return fetchJson(`${BASE}/settings/database-source/test`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function chatWithAssistant(
  body: AssistantChatRequest,
): Promise<AssistantChatResponse> {
  return fetchJson(`${BASE}/assistant/chat`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

// ---- Quant ----

export function getQuantFactors(): Promise<FactorDefinition[]> {
  return fetchJson(`${BASE}/quant/factors`)
}

export function getQuantStrategies(): Promise<QuantStrategy[]> {
  return fetchJson(`${BASE}/quant/strategies`)
}

export function createQuantStrategy(body: QuantStrategyCreate): Promise<QuantStrategy> {
  return fetchJson(`${BASE}/quant/strategies`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function updateQuantStrategy(
  id: number,
  body: QuantStrategyUpdate,
): Promise<QuantStrategy> {
  return fetchJson(`${BASE}/quant/strategies/${id}`, {
    method: 'PUT',
    body: JSON.stringify(body),
  })
}

export function deleteQuantStrategy(id: number): Promise<{ deleted: boolean }> {
  return fetchJson(`${BASE}/quant/strategies/${id}`, {
    method: 'DELETE',
  })
}

export function getQuantStrategyAssistantCapabilities(): Promise<QuantStrategyAssistantCapabilities> {
  return fetchJson(`${BASE}/quant/strategy-assistant/capabilities`)
}

export function compileQuantStrategy(
  body: QuantStrategyAssistantRequest,
): Promise<QuantStrategyAssistantResponse> {
  return fetchJson(`${BASE}/quant/strategy-assistant/compile`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function runQuantBacktest(
  body: QuantBacktestRunRequest,
): Promise<QuantBacktestDetail> {
  return fetchJson(`${BASE}/quant/backtests`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function getQuantBacktests(limit = 50): Promise<QuantBacktestRun[]> {
  const qs = new URLSearchParams({ limit: String(limit) })
  return fetchJson(`${BASE}/quant/backtests?${qs}`)
}

export function getQuantBacktest(id: number): Promise<QuantBacktestDetail> {
  return fetchJson(`${BASE}/quant/backtests/${id}`)
}
