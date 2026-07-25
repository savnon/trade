import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { getMarketReview, getReviewHistory, getStrategyStats } from '../api/client'
import type {
  MarketReview as MarketReviewType,
  ReviewHistoryItem,
  StrategyStats as StrategyStatsType,
} from '../api/types'
import { EmotionBadge, ErrorBox, LoadingSpinner } from '../components/EmotionBadge'

const TIER_LABELS: Record<string, string> = {
  major: '主线',
  strong_branch: '强支线',
  intraday_pulse: '日内脉冲',
  noise: '噪音',
}

export function Review() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [history, setHistory] = useState<ReviewHistoryItem[]>([])
  const [selectedDate, setSelectedDate] = useState(searchParams.get('date') ?? '')
  const [detail, setDetail] = useState<MarketReviewType | null>(null)
  const [stats, setStats] = useState<StrategyStatsType[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    Promise.all([getReviewHistory(60), getStrategyStats()])
      .then(([historyData, statsData]) => {
        if (!active) return
        setHistory(historyData)
        setStats(statsData)
        const nextDate = selectedDate || historyData[0]?.trade_date || ''
        if (nextDate) setSelectedDate(nextDate)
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
    // Initial load only; selected date is handled by the detail effect below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!selectedDate) return
    let active = true
    setSearchParams({ date: selectedDate }, { replace: true })
    getMarketReview(selectedDate)
      .then((data) => {
        if (active) setDetail(data)
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      active = false
    }
  }, [selectedDate, setSearchParams])

  const selectedSummary = useMemo(
    () => history.find((item) => item.trade_date === selectedDate),
    [history, selectedDate],
  )

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">REVIEW HISTORY</p>
          <h2>复盘</h2>
          <p>按交易日回看市场情绪、活跃板块、候选池和系统消息。</p>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载历史复盘..." />}

      {!loading && history.length === 0 && !error && (
        <div className="review-empty">
          <p>暂无复盘历史</p>
          <span>请先在数据下载页下载最近一年的日线数据。</span>
        </div>
      )}

      {!loading && history.length > 0 && (
        <>
          <section className="review-layout">
            <aside className="review-calendar">
              <div className="section-title">
                <div>
                  <span>历史交易日</span>
                  <strong>{history.length} 天</strong>
                </div>
                <span className="tag">日历</span>
              </div>
              <div className="review-date-grid">
                {history.map((item) => (
                  <button
                    key={item.trade_date}
                    type="button"
                    className={item.trade_date === selectedDate ? 'active' : ''}
                    onClick={() => setSelectedDate(item.trade_date)}
                  >
                    <strong>{item.trade_date.slice(5)}</strong>
                    <span>{item.limit_event_count} 活跃 · {item.sector_count} 板块</span>
                  </button>
                ))}
              </div>
            </aside>

            <article className="review-detail">
              <div className="section-title">
                <div>
                  <span>当日复盘</span>
                  <strong>{selectedDate}</strong>
                </div>
                {detail?.emotion && <EmotionBadge emotion={detail.emotion} />}
              </div>

              <div className="review-metrics">
                <ReviewMetric label="日线样本" value={selectedSummary?.bar_count ?? 0} />
                <ReviewMetric label="活跃标的" value={detail?.limit_events.length ?? 0} />
                <ReviewMetric label="活跃板块" value={detail?.sectors.length ?? 0} />
                <ReviewMetric label="候选数量" value={selectedSummary?.candidate_count ?? 0} />
              </div>

              <div className="review-section-grid">
                <div>
                  <h3>板块情况</h3>
                  <div className="review-list">
                    {(detail?.sectors ?? []).slice(0, 8).map((sector) => (
                      <div key={sector.sector_code}>
                        <strong>{sector.sector_code}</strong>
                        <span>{TIER_LABELS[sector.tier] ?? sector.tier}</span>
                        <small>
                          活跃 {sector.limit_up_count} · 最高 {sector.max_board} 板 · 强度 {sector.strength_score.toFixed(1)}
                        </small>
                      </div>
                    ))}
                  </div>
                </div>
                <div>
                  <h3>活跃标的</h3>
                  <div className="review-list">
                    {(detail?.limit_events ?? []).slice(0, 8).map((event) => (
                      <div key={event.security_code}>
                        <strong>{event.security_name} {event.security_code}</strong>
                        <span>{event.sector_code ?? '-'}</span>
                        <small>{event.source} · {event.board_count} 板 · 可交易 {event.is_tradable ? '是' : '否'}</small>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </article>
          </section>

          <section className="review-stats">
            <div className="section-title">
              <div>
                <span>策略统计</span>
                <strong>{stats.length ? '已有回写样本' : '等待训练回写'}</strong>
              </div>
              <span className="tag">M5</span>
            </div>
            {stats.length === 0 ? (
              <p className="muted-copy">完成训练并回写 T+1/T+3/T+5 表现后，这里会显示胜率、盈亏比和回撤。</p>
            ) : (
              <div className="review-stat-grid">
                {stats.map((s) => (
                  <div key={s.strategy_type}>
                    <strong>{s.strategy_type}</strong>
                    <span>样本 {s.sample_size}</span>
                    <small>胜率 {(s.win_rate * 100).toFixed(1)}% · 盈亏比 {s.profit_loss_ratio.toFixed(2)}</small>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  )
}

function ReviewMetric({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}
