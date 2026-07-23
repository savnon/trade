import type {
  Candidate,
  CandidateDetail,
  HealthResponse,
  IngestTaskLog,
  MarketReview,
  NewsEvent,
  Outcome,
  StrategyRun,
  StrategyRunRequest,
  StrategyStats,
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

export function runMarketReview(date: string): Promise<MarketReview> {
  return fetchJson(`${BASE}/market/run-review/${date}`, { method: 'POST' })
}

export function getLimitEvents(date: string): Promise<MarketReview['limit_events']> {
  return fetchJson(`${BASE}/market/limit-events/${date}`)
}

export function getSectors(date: string): Promise<MarketReview['sectors']> {
  return fetchJson(`${BASE}/sectors/${date}`)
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
