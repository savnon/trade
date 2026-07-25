import { useEffect, useState } from 'react'
import { getNewsEvents } from '../api/client'
import type { NewsEvent } from '../api/types'
import { ErrorBox, LoadingSpinner } from '../components/EmotionBadge'

const EVENT_TYPE_LABELS: Record<string, string> = {
  policy: '政策',
  order: '订单',
  earnings: '业绩',
  ma: '并购',
  buyback: '回购',
  reduction: '减持',
  regulation: '监管',
  clarification: '澄清',
  other: '其他',
}

export function Messages() {
  const [events, setEvents] = useState<NewsEvent[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('')

  async function fetchEvents() {
    setLoading(true)
    setError('')
    try {
      const params = filter ? { event_type: filter } : undefined
      const data = await getNewsEvents(params)
      setEvents(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void fetchEvents()
    // fetchEvents is scoped to the current event type filter.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter])

  function relatedCodes(value: string): string[] {
    try {
      const parsed = JSON.parse(value)
      return Array.isArray(parsed) ? parsed.map(String) : []
    } catch {
      return []
    }
  }

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">MESSAGES & EVIDENCE</p>
          <h2>消息中心</h2>
          <p>公告/新闻/研报事件、事件分类、关联标的</p>
        </div>
        <div style={{ display: 'flex', gap: '8px' }}>
          <select
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value)
              setEvents([])
            }}
            style={{
              padding: '8px 10px',
              border: '1px solid var(--border)',
              borderRadius: '8px',
              fontSize: '13px',
            }}
          >
            <option value="">全部类型</option>
            {Object.entries(EVENT_TYPE_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载消息..." />}

      {!loading && events.length === 0 && !error && (
        <div
          style={{
            padding: '40px',
            textAlign: 'center',
            color: 'var(--muted)',
            background: 'var(--surface)',
            borderRadius: '12px',
            border: '1px solid var(--border)',
          }}
        >
          <p style={{ fontSize: '14px' }}>暂无消息</p>
          <p style={{ fontSize: '12px', marginTop: '6px' }}>
            消息采集和 AI 研究功能将在 M4 阶段接入
          </p>
        </div>
      )}

      {!loading && events.length > 0 && (
        <div style={{ display: 'grid', gap: '8px' }}>
          {events.map((e) => (
            <div
              key={e.id}
              style={{
                padding: '14px',
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: '10px',
                boxShadow: 'var(--shadow)',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <div>
                  <span
                    style={{
                      padding: '2px 6px',
                      borderRadius: '3px',
                      fontSize: '10px',
                      background: 'var(--accent-soft)',
                      color: 'var(--accent)',
                      marginRight: '8px',
                    }}
                  >
                    {EVENT_TYPE_LABELS[e.event_type] ?? e.event_type}
                  </span>
                  {e.is_duplicate && (
                    <span
                      style={{
                        padding: '2px 6px',
                        borderRadius: '3px',
                        fontSize: '10px',
                        background: '#f0f3f8',
                        color: 'var(--muted)',
                      }}
                    >
                      转载
                    </span>
                  )}
                  <a
                    href={e.url}
                    target="_blank"
                    rel="noreferrer"
                    style={{
                      fontSize: '14px',
                      fontWeight: 600,
                      color: 'var(--text)',
                      textDecoration: 'none',
                      marginLeft: '8px',
                    }}
                  >
                    {e.title}
                  </a>
                </div>
                <span style={{ fontSize: '11px', color: 'var(--muted)' }}>
                  {e.published_at.slice(0, 16)}
                </span>
              </div>
              {e.summary && (
                <p
                  style={{
                    marginTop: '8px',
                    fontSize: '12px',
                    color: '#4d5c80',
                    lineHeight: 1.5,
                  }}
                >
                  {e.summary}
                </p>
              )}
              <div
                style={{
                  marginTop: '6px',
                  display: 'flex',
                  gap: '8px',
                  fontSize: '11px',
                  color: 'var(--muted)',
                }}
              >
                <span>来源: {e.source_name}</span>
                {relatedCodes(e.related_codes_json).length > 0 && (
                  <span>关联: {relatedCodes(e.related_codes_json).join(', ')}</span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
