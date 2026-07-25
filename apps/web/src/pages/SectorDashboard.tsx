import { useEffect, useMemo, useState } from 'react'
import { getMarketReview, getReviewDates, runMarketReview } from '../api/client'
import type { MarketReview, SectorSnapshot } from '../api/types'
import { ErrorBox, LoadingSpinner, MetricCard } from '../components/EmotionBadge'
import { getLocalDateString } from '../utils/date'

const TIER_LABELS: Record<string, string> = {
  major: '主线',
  strong_branch: '强分支',
  intraday_pulse: '日内脉冲',
  noise: '噪音',
}

const TIER_ORDER: Record<string, number> = {
  major: 0,
  strong_branch: 1,
  intraday_pulse: 2,
  noise: 3,
}

function formatScore(value: number) {
  return `${Math.round(value * 100)}`
}

function tierLabel(value: string) {
  return TIER_LABELS[value] ?? value
}

function compareSector(a: SectorSnapshot, b: SectorSnapshot) {
  return (
    (TIER_ORDER[a.tier] ?? 9) - (TIER_ORDER[b.tier] ?? 9)
    || b.strength_score - a.strength_score
    || b.limit_up_count - a.limit_up_count
    || b.max_board - a.max_board
  )
}

export function SectorDashboard() {
  const [date, setDate] = useState('')
  const [data, setData] = useState<MarketReview | null>(null)
  const [selectedCode, setSelectedCode] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    getReviewDates(1)
      .then((dates) => {
        if (active) setDate(dates[0]?.trade_date ?? getLocalDateString())
      })
      .catch(() => {
        if (active) setDate(getLocalDateString())
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    let active = true
    if (!date) return
    setLoading(true)
    setError('')
    getMarketReview(date)
      .then((review) => {
        if (!active) return
        setData(review)
        setSelectedCode((current) => current ?? review.sectors[0]?.sector_code ?? null)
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

  const sectors = useMemo(() => [...(data?.sectors ?? [])].sort(compareSector), [data])
  const selected = sectors.find((item) => item.sector_code === selectedCode) ?? sectors[0] ?? null
  const relatedEvents = (data?.limit_events ?? [])
    .filter((event) => event.sector_code === selected?.sector_code)
    .sort((a, b) => b.board_count - a.board_count || a.security_code.localeCompare(b.security_code))

  const totals = useMemo(() => {
    return sectors.reduce(
      (acc, item) => ({
        limitUps: acc.limitUps + item.limit_up_count,
        maxBoard: Math.max(acc.maxBoard, item.max_board),
        mainLines: acc.mainLines + (item.tier === 'major' ? 1 : 0),
      }),
      { limitUps: 0, maxBoard: 0, mainLines: 0 },
    )
  }, [sectors])

  async function handleRun() {
    setRunning(true)
    setError('')
    try {
      const review = await runMarketReview(date)
      setData(review)
      setSelectedCode(review.sectors[0]?.sector_code ?? null)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setRunning(false)
    }
  }

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">SECTOR BOARD</p>
          <h2>板块强度</h2>
          <p>按交易日查看主线、强分支、连板高度、涨停扩散和板块内核心票。</p>
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
          <input
            type="date"
            value={date}
            onChange={(event) => {
              setDate(event.target.value)
              setData(null)
              setSelectedCode(null)
            }}
            style={dateInputStyle}
          />
          <button
            className="primary-action"
            type="button"
            onClick={handleRun}
            disabled={running}
            style={{ ...runButtonStyle, cursor: running ? 'wait' : 'pointer' }}
          >
            {running ? '复盘运行中...' : '执行复盘'}
          </button>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载板块数据..." />}

      {!loading && (
        <>
          <section className="metric-grid">
            <MetricCard label="活跃板块" value={sectors.length} sub={date || '未选择日期'} />
            <MetricCard label="主线板块" value={totals.mainLines} sub="tier = major" tone="rise" />
            <MetricCard label="板块涨停" value={totals.limitUps} sub="按板块快照汇总" tone="rise" />
            <MetricCard label="最高连板" value={totals.maxBoard} sub="板块内高度" />
          </section>

          <section className="sector-page-layout">
            <article className="download-board">
              <div className="section-title">
                <div>
                  <span>STRENGTH RANK</span>
                  <strong>板块强度排行</strong>
                </div>
                <span className="tag">{sectors.length}</span>
              </div>
              <div className="sector-rank-list">
                {sectors.map((sector, index) => (
                  <button
                    key={sector.sector_code}
                    type="button"
                    className={sector.sector_code === selected?.sector_code ? 'active' : undefined}
                    onClick={() => setSelectedCode(sector.sector_code)}
                  >
                    <span>{index + 1}</span>
                    <strong>{sector.sector_code}</strong>
                    <small>{tierLabel(sector.tier)}</small>
                    <i style={{ width: `${Math.min(100, Math.max(6, sector.strength_score * 100))}%` }} />
                    <em>{formatScore(sector.strength_score)}分</em>
                  </button>
                ))}
                {!sectors.length && <p className="muted-copy">暂无板块数据，请先执行复盘或下载最近一年真实数据。</p>}
              </div>
            </article>

            <article className="download-board">
              <div className="section-title">
                <div>
                  <span>SECTOR DETAIL</span>
                  <strong>{selected?.sector_code ?? '未选择板块'}</strong>
                </div>
                <span className="tag">{selected ? tierLabel(selected.tier) : '-'}</span>
              </div>

              {selected ? (
                <>
                  <div className="sector-detail-metrics">
                    <div><span>涨停数</span><strong>{selected.limit_up_count}</strong></div>
                    <div><span>最高板</span><strong>{selected.max_board}</strong></div>
                    <div><span>扩散速度</span><strong>{formatScore(selected.diffusion_speed)}</strong></div>
                    <div><span>梯队断层</span><strong>{selected.echelon_gap ? '有' : '无'}</strong></div>
                    <div><span>核心票</span><strong>{selected.centerpiece_code ?? '-'}</strong></div>
                  </div>

                  <div className="training-table-wrap">
                    <table className="outcome-table">
                      <thead>
                        <tr>
                          <th>代码</th>
                          <th>名称</th>
                          <th>事件</th>
                          <th>连板</th>
                          <th>开板次数</th>
                          <th>可交易</th>
                        </tr>
                      </thead>
                      <tbody>
                        {relatedEvents.map((event) => (
                          <tr key={`${event.security_code}-${event.event_type}`}>
                            <td>{event.security_code}</td>
                            <td>{event.security_name}</td>
                            <td>{event.event_type}</td>
                            <td>{event.board_count}</td>
                            <td>{event.open_count}</td>
                            <td>{event.is_tradable ? '是' : '否'}</td>
                          </tr>
                        ))}
                        {!relatedEvents.length && (
                          <tr>
                            <td colSpan={6}>这个板块暂无涨停事件明细。</td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <p className="muted-copy">选择左侧板块后查看强度和板块内股票。</p>
              )}
            </article>
          </section>
        </>
      )}
    </div>
  )
}

const dateInputStyle: React.CSSProperties = {
  padding: '8px 10px',
  border: '1px solid var(--border)',
  borderRadius: '8px',
  fontSize: '13px',
}

const runButtonStyle: React.CSSProperties = {
  padding: '8px 14px',
  background: 'var(--accent)',
  color: '#fff',
  borderRadius: '8px',
  fontWeight: 600,
  fontSize: '13px',
}
