import { useEffect, useState } from 'react'
import { getMarketReview, runMarketReview } from '../api/client'
import type { MarketReview as MarketReviewType } from '../api/types'
import { EmotionBadge, ErrorBox, LoadingSpinner, MetricCard } from '../components/EmotionBadge'
import { getLocalDateString } from '../utils/date'

const TIER_LABELS: Record<string, string> = {
  major: '主线',
  strong_branch: '强支线',
  intraday_pulse: '日内脉冲',
  noise: '噪音',
}

export function MarketDashboard() {
  const today = getLocalDateString()
  const [date, setDate] = useState(today)
  const [data, setData] = useState<MarketReviewType | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [running, setRunning] = useState(false)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    getMarketReview(date)
      .then((review) => {
        if (active) setData(review)
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : String(err))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [date])

  async function handleRun() {
    setRunning(true)
    setError('')
    try {
      const review = await runMarketReview(date)
      setData(review)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setRunning(false)
    }
  }

  const snap = data?.snapshot
  const indicators = data?.emotion_indicators
  const events = data?.limit_events ?? []
  const sectors = data?.sectors ?? []

  // Group limit events by board count
  const streakGroups = events.reduce<Record<number, number>>((acc, e) => {
    if (e.event_type !== 'broken_board') {
      acc[e.board_count] = (acc[e.board_count] ?? 0) + 1
    }
    return acc
  }, {})
  const streakEntries = Object.entries(streakGroups)
    .map(([k, v]) => [Number(k), v] as [number, number])
    .sort((a, b) => a[0] - b[0])

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">MARKET OVERVIEW</p>
          <h2>市场驾驶舱</h2>
          <p>盘后市场复盘：涨停识别、情绪周期、板块梯队</p>
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
          <input
            type="date"
            value={date}
            onChange={(e) => {
              setDate(e.target.value)
              setData(null)
            }}
            style={{
              padding: '8px 10px',
              border: '1px solid var(--border)',
              borderRadius: '8px',
              fontSize: '13px',
            }}
          />
          <button
            className="primary-action"
            type="button"
            onClick={handleRun}
            disabled={running}
            style={{
              padding: '8px 14px',
              cursor: running ? 'wait' : 'pointer',
              background: running ? '#a0aec0' : 'var(--accent)',
              color: '#fff',
              borderRadius: '8px',
              fontWeight: 600,
              fontSize: '13px',
            }}
          >
            {running ? '复盘运行中...' : '执行复盘'}
          </button>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载市场数据..." />}

      {data && !loading && (
        <>
          {/* Metrics */}
          <section className="metric-grid">
            <MetricCard
              label="涨停数"
              value={snap?.limit_up_count ?? indicators?.limit_up_count ?? '--'}
              sub={
                snap
                  ? `${snap.source} · ${new Date(snap.observed_at).toLocaleString('zh-CN')}`
                  : '暂无快照'
              }
              tone="rise"
            />
            <MetricCard
              label="跌停数"
              value={snap?.limit_down_count ?? '--'}
              tone="fall"
            />
            <MetricCard
              label="炸板率"
              value={
                indicators
                  ? `${Math.round(indicators.broken_board_ratio * 100)}%`
                  : '--'
              }
              sub={
                snap
                  ? `炸板 ${snap.broken_board_count}/${snap.limit_up_count}`
                  : '暂无快照'
              }
            />
            <MetricCard
              label="连板高度"
              value={snap?.max_streak ?? indicators?.max_streak ?? '--'}
              sub="最高连板数"
            />
          </section>

          {/* Emotion + Streak Chart */}
          <section className="research-grid">
            <article className="chart-placeholder">
              <div className="section-title">
                <div>
                  <span>情绪周期</span>
                  <strong>
                    {data.emotion && <EmotionBadge emotion={data.emotion} />}
                  </strong>
                </div>
                <span className="tag">M2</span>
              </div>
              {streakEntries.length > 0 ? (
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'flex-end',
                    gap: '12px',
                    height: '180px',
                    padding: '20px 10px 10px',
                    marginTop: '10px',
                    borderBottom: '1px solid var(--border)',
                  }}
                >
                  {streakEntries.map(([board, count]) => (
                    <div
                      key={board}
                      style={{
                        flex: '1 1 0',
                        minWidth: '40px',
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'center',
                        gap: '4px',
                      }}
                    >
                      <span style={{ fontSize: '12px', fontWeight: 700 }}>{count}</span>
                      <div
                        style={{
                          width: '100%',
                          height: `${(count / Math.max(...streakEntries.map((e) => e[1]))) * 140}px`,
                          borderRadius: '4px 4px 0 0',
                          background:
                            board === 1
                              ? 'linear-gradient(to top, #bdc8e9, #526fd1)'
                              : board === 2
                                ? 'linear-gradient(to top, #fbbf24, #f59e0b)'
                                : 'linear-gradient(to top, #f87171, #d92f3d)',
                          opacity: 0.85,
                        }}
                      />
                      <span style={{ fontSize: '10px', color: 'var(--muted)' }}>
                        {board}板
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div
                  style={{
                    height: '180px',
                    display: 'grid',
                    placeItems: 'center',
                    color: 'var(--muted)',
                    fontSize: '12px',
                  }}
                >
                  暂无连板数据
                </div>
              )}
              <p style={{ marginTop: '10px', color: 'var(--muted)', fontSize: '11px' }}>
                涨停 {indicators?.limit_up_count ?? 0} · 炸板 {snap?.broken_board_count ?? 0} · 跌停{' '}
                {indicators?.limit_down_count ?? 0}
              </p>
            </article>

            {/* Sector Summary */}
            <article className="candidate-card">
              <div className="section-title">
                <div>
                  <span>板块梯队</span>
                  <strong>{sectors.length} 个板块活跃</strong>
                </div>
                <span className="tag">M2</span>
              </div>
              <div
                style={{
                  marginTop: '14px',
                  display: 'grid',
                  gap: '6px',
                  maxHeight: '240px',
                  overflow: 'auto',
                }}
              >
                {sectors.slice(0, 10).map((s) => (
                  <div
                    key={s.sector_code}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      padding: '8px 10px',
                      borderRadius: '6px',
                      background: 'var(--surface-muted)',
                      border: '1px solid #e7ebf2',
                      fontSize: '12px',
                    }}
                  >
                    <div>
                      <span style={{ fontWeight: 600 }}>{s.sector_code}</span>
                      <span
                        style={{
                          marginLeft: '6px',
                          padding: '1px 5px',
                          borderRadius: '3px',
                          fontSize: '10px',
                          background:
                            s.tier === 'major'
                              ? 'var(--rise-soft)'
                              : s.tier === 'strong_branch'
                                ? 'var(--accent-soft)'
                                : '#f0f3f8',
                          color:
                            s.tier === 'major'
                              ? 'var(--rise)'
                              : s.tier === 'strong_branch'
                                ? 'var(--accent)'
                                : 'var(--muted)',
                        }}
                      >
                        {TIER_LABELS[s.tier] ?? s.tier}
                      </span>
                    </div>
                    <div style={{ display: 'flex', gap: '10px', color: 'var(--muted)' }}>
                      <span>涨停 {s.limit_up_count}</span>
                      <span>最高 {s.max_board}板</span>
                      <span>{Math.round(s.strength_score * 100)}分</span>
                    </div>
                  </div>
                ))}
                {sectors.length === 0 && (
                  <div style={{ color: 'var(--muted)', fontSize: '12px', padding: '20px' }}>
                    暂无板块数据，请执行复盘
                  </div>
                )}
              </div>
            </article>
          </section>

          {/* Limit Events Table */}
          <section style={{ marginTop: '12px' }}>
            <div
              style={{
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: '12px',
                padding: '17px',
                boxShadow: 'var(--shadow)',
              }}
            >
              <div className="section-title">
                <div>
                  <span>涨停事件</span>
                  <strong>{events.length} 条记录</strong>
                </div>
                <span className="tag">M2</span>
              </div>
              <div style={{ marginTop: '12px', overflowX: 'auto' }}>
                <table
                  style={{
                    width: '100%',
                    borderCollapse: 'collapse',
                    fontSize: '12px',
                  }}
                >
                  <thead>
                    <tr style={{ borderBottom: '2px solid var(--border)' }}>
                      <th style={th}>代码</th>
                      <th style={th}>名称</th>
                      <th style={th}>类型</th>
                      <th style={th}>连板</th>
                      <th style={th}>开板次数</th>
                      <th style={th}>可成交</th>
                      <th style={th}>板块</th>
                    </tr>
                  </thead>
                  <tbody>
                    {events.slice(0, 30).map((e, i) => (
                      <tr
                        key={`${e.security_code}-${i}`}
                        style={{ borderBottom: '1px solid var(--border)' }}
                      >
                        <td style={td}>{e.security_code}</td>
                        <td style={td}>{e.security_name}</td>
                        <td style={td}>
                          <span
                            style={{
                              padding: '2px 6px',
                              borderRadius: '3px',
                              fontSize: '10px',
                              background:
                                e.event_type === 'limit_up'
                                  ? 'var(--rise-soft)'
                                  : e.event_type === 'broken_board'
                                    ? '#fef3c7'
                                    : 'var(--fall-soft)',
                              color:
                                e.event_type === 'limit_up'
                                  ? 'var(--rise)'
                                  : e.event_type === 'broken_board'
                                    ? '#d97706'
                                    : 'var(--fall)',
                            }}
                          >
                            {e.event_type === 'limit_up'
                              ? '涨停'
                              : e.event_type === 'broken_board'
                                ? '炸板'
                                : '跌停'}
                          </span>
                        </td>
                        <td style={td}>{e.board_count}板</td>
                        <td style={td}>{e.open_count}</td>
                        <td style={td}>
                          {e.is_tradable ? (
                            <span style={{ color: 'var(--fall)' }}>是</span>
                          ) : (
                            <span style={{ color: 'var(--muted)' }}>否</span>
                          )}
                        </td>
                        <td style={td}>{e.sector_code ?? '-'}</td>
                      </tr>
                    ))}
                    {events.length === 0 && (
                      <tr>
                        <td colSpan={7} style={{ ...td, textAlign: 'center', padding: '20px' }}>
                          暂无涨停事件，请执行复盘
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  )
}

const th: React.CSSProperties = {
  textAlign: 'left',
  padding: '8px 10px',
  color: 'var(--muted)',
  fontWeight: 600,
  fontSize: '11px',
}

const td: React.CSSProperties = {
  padding: '8px 10px',
  color: 'var(--text)',
}
