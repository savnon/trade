import { useEffect, useMemo, useState } from 'react'
import {
  getOldDuckHeadCandidates,
  getMarketMovers,
  getMarketReview,
  getReviewDates,
  getSecurityBars,
  runMarketReview,
} from '../api/client'
import type {
  Bar,
  LimitEvent,
  MarketBreadth,
  MarketMover,
  MarketReview as MarketReviewType,
  OldDuckHeadCandidate,
  ReviewDate,
  SectorSnapshot,
} from '../api/types'
import { ErrorBox, LoadingSpinner, MetricCard } from '../components/EmotionBadge'
import { getLocalDateString } from '../utils/date'

const TIER_LABELS: Record<string, string> = {
  major: '主线',
  strong_branch: '强分支',
  intraday_pulse: '脉冲',
  noise: '观察',
}

const EMOTION_LABELS: Record<string, string> = {
  ice: '冰点',
  repair: '修复',
  advance: '主升',
  climax: '高潮',
  high_volatility: '高位震荡',
  retreat: '退潮',
  unknown: '待判定',
}

type StockListMode = 'gainers' | 'amount' | 'losers'
type LadderItem = {
  event: LimitEvent
  performance: MarketMover | null
}
type LadderGroup = {
  level: number
  today: LadderItem[]
  previous: LadderItem[]
}

export function MarketDashboard() {
  const [date, setDate] = useState('')
  const [data, setData] = useState<MarketReviewType | null>(null)
  const [previousData, setPreviousData] = useState<MarketReviewType | null>(null)
  const [breadth, setBreadth] = useState<MarketBreadth | null>(null)
  const [oldDuckHeads, setOldDuckHeads] = useState<OldDuckHeadCandidate[]>([])
  const [reviewDates, setReviewDates] = useState<ReviewDate[]>([])
  const [stockMode, setStockMode] = useState<StockListMode>('gainers')
  const [selectedSectorCode, setSelectedSectorCode] = useState<string | null>(null)
  const [selectedStock, setSelectedStock] = useState<MarketMover | null>(null)
  const [selectedBars, setSelectedBars] = useState<Bar[]>([])
  const [chartLoading, setChartLoading] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [running, setRunning] = useState(false)

  useEffect(() => {
    let active = true
    getReviewDates(120)
      .then((dates) => {
        if (!active) return
        setReviewDates(dates)
        setDate(dates[0]?.trade_date ?? getLocalDateString())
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
    const previous = previousTradeDate(reviewDates, date)
    Promise.all([
      getMarketReview(date),
      getMarketMovers(date, 100),
      getOldDuckHeadCandidates(date, 40),
      previous ? getMarketReview(previous).catch(() => null) : Promise.resolve(null),
    ])
      .then(([review, nextBreadth, nextOldDuckHeads, previousReview]) => {
        if (!active) return
        setData(review)
        setBreadth(nextBreadth)
        setOldDuckHeads(nextOldDuckHeads)
        setPreviousData(previousReview)
        setSelectedSectorCode((current) => current ?? review.sectors[0]?.sector_code ?? null)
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
  }, [date, reviewDates])

  async function handleRun() {
    setRunning(true)
    setError('')
    try {
      const review = await runMarketReview(date)
      const nextBreadth = await getMarketMovers(date, 100)
      const nextOldDuckHeads = await getOldDuckHeadCandidates(date, 40)
      setData(review)
      setBreadth(nextBreadth)
      setOldDuckHeads(nextOldDuckHeads)
      setSelectedSectorCode(review.sectors[0]?.sector_code ?? null)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setRunning(false)
    }
  }

  async function openStock(stock: MarketMover) {
    setSelectedStock(stock)
    setSelectedBars([])
    setChartLoading(true)
    setError('')
    try {
      const bars = await getSecurityBars(stock.security_code, {
        period: 'daily',
        end_date: date,
        limit: 180,
      })
      setSelectedBars(bars)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setChartLoading(false)
    }
  }

  function openEventStock(event: LimitEvent, performance: MarketMover | null) {
    void openStock(moverFromEvent(event, performance, date))
  }

  const snap = data?.snapshot
  const indicators = data?.emotion_indicators
  const events = useMemo(() => data?.limit_events ?? [], [data])
  const sectors = useMemo(() => {
    return [...(data?.sectors ?? [])].sort(
      (a, b) =>
        b.strength_score - a.strength_score
        || b.limit_up_count - a.limit_up_count
        || b.max_board - a.max_board,
    )
  }, [data])

  const streakEntries = useMemo(() => {
    const groups = events.reduce<Record<number, number>>((acc, event) => {
      if (event.event_type !== 'broken_board') {
        acc[event.board_count] = (acc[event.board_count] ?? 0) + 1
      }
      return acc
    }, {})
    return Object.entries(groups)
      .map(([key, value]) => [Number(key), value] as [number, number])
      .sort((a, b) => a[0] - b[0])
  }, [events])

  const activeStocks = breadth
    ? stockMode === 'gainers'
      ? breadth.top_gainers
      : stockMode === 'losers'
        ? breadth.top_losers
        : breadth.top_amount
    : []

  const upRatio = breadth?.total ? breadth.up_count / breadth.total : 0
  const performanceMap = useMemo(() => {
    return new Map((breadth?.all_movers ?? []).map((item) => [item.security_code, item]))
  }, [breadth])
  const selectedSector = sectors.find((item) => item.sector_code === selectedSectorCode) ?? sectors[0] ?? null
  const sectorEvents = useMemo(() => {
    if (!selectedSector) return []
    return events
      .filter((event) => event.sector_code === selectedSector.sector_code)
      .sort((a, b) => b.board_count - a.board_count || a.security_code.localeCompare(b.security_code))
  }, [events, selectedSector])
  const sectorStocks = useMemo(() => {
    if (!selectedSector) return []
    return (breadth?.all_movers ?? [])
      .filter((item) => item.sector === selectedSector.sector_code)
      .sort((a, b) => b.change_pct - a.change_pct || b.amount - a.amount)
  }, [breadth, selectedSector])
  const ladder = useMemo<LadderGroup[]>(() => {
    const groups: Record<number, LadderGroup> = {}
    const push = (event: LimitEvent, side: 'today' | 'previous') => {
      const level = Math.max(1, event.board_count || 1)
      groups[level] = groups[level] ?? { level, today: [], previous: [] }
      groups[level][side].push({ event, performance: performanceMap.get(event.security_code) ?? null })
    }
    events
      .filter((event) => event.event_type !== 'broken_board')
      .forEach((event) => push(event, 'today'))
    ;(previousData?.limit_events ?? [])
      .filter((event) => event.event_type !== 'broken_board')
      .forEach((event) => push(event, 'previous'))

    const sortItems = (items: LadderItem[]) => items.sort(
      (a, b) =>
        (b.performance?.change_pct ?? -999) - (a.performance?.change_pct ?? -999)
        || a.event.security_code.localeCompare(b.event.security_code),
    )
    return Object.values(groups)
      .map((group) => ({
        ...group,
        today: sortItems(group.today),
        previous: sortItems(group.previous),
      }))
      .sort((a, b) => b.level - a.level)
  }, [events, performanceMap, previousData])
  const previousLadderDate = previousData?.trade_date ?? '-'

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">SHORT-TERM MARKET DESK</p>
          <h2>短线市场驾驶舱</h2>
          <p>盘后短线监控：市场宽度、情绪温度、连板结构、强势板块、活跃个股和联动K线。</p>
        </div>
        <div className="market-toolbar">
          <input
            type="date"
            value={date}
            onChange={(event) => {
              setDate(event.target.value)
              setData(null)
              setBreadth(null)
            }}
          />
          <button className="primary-action" type="button" onClick={handleRun} disabled={running}>
            {running ? '复盘运行中...' : '执行复盘'}
          </button>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载短线驾驶舱..." />}

      {!loading && (
        <>
          <section className="metric-grid">
            <MetricCard
              label="市场温度"
              value={data?.emotion ? EMOTION_LABELS[data.emotion] ?? data.emotion : '--'}
              sub={snap ? `${snap.source} · ${new Date(snap.observed_at).toLocaleDateString('zh-CN')}` : '等待复盘'}
            />
            <MetricCard
              label="上涨家数"
              value={breadth?.up_count ?? '--'}
              sub={breadth ? `下跌 ${breadth.down_count} · 平盘 ${breadth.flat_count}` : '等待日线数据'}
              tone={upRatio >= 0.5 ? 'rise' : 'fall'}
            />
            <MetricCard
              label="涨幅超5%"
              value={breadth?.above_5pct_count ?? '--'}
              sub={breadth ? `跌超5% ${breadth.below_minus_5pct_count}` : '真实日线计算'}
              tone="rise"
            />
            <MetricCard
              label="连板高度"
              value={snap?.max_streak ?? indicators?.max_streak ?? '--'}
              sub="来自复盘聚合，不展示个股涨停明细"
            />
          </section>

          <section className="market-desk-grid">
            <article className="market-hero-panel">
              <div className="section-title">
                <div>
                  <span>BREADTH</span>
                  <strong>市场宽度</strong>
                </div>
                <span className="tag">{breadth?.total ?? 0} 只</span>
              </div>
              <BreadthBar breadth={breadth} />
              <div className="market-breadth-notes">
                <span>涨停 {snap?.limit_up_count ?? indicators?.limit_up_count ?? 0}</span>
                <span>跌停 {snap?.limit_down_count ?? indicators?.limit_down_count ?? 0}</span>
                <span>炸板率 {indicators ? `${Math.round(indicators.broken_board_ratio * 100)}%` : '-'}</span>
                <span>推进率 {indicators ? `${Math.round(indicators.advance_ratio * 100)}%` : '-'}</span>
              </div>
            </article>

            <article className="market-hero-panel">
              <div className="section-title">
                <div>
                  <span>STREAK</span>
                  <strong>连板结构</strong>
                </div>
                <span className="tag">梯队</span>
              </div>
              <StreakChart entries={streakEntries} />
            </article>
          </section>

          <section className="market-desk-grid lower">
            <article className="market-hero-panel">
              <div className="section-title">
                <div>
                  <span>SECTORS</span>
                  <strong>板块强度排行</strong>
                </div>
                <span className="tag">{sectors.length}</span>
              </div>
              <div className="market-sector-combo">
                <div className="market-sector-stack">
                  {sectors.map((sector) => (
                    <SectorRow
                      key={sector.sector_code}
                      sector={sector}
                      active={sector.sector_code === selectedSector?.sector_code}
                      onClick={() => setSelectedSectorCode(sector.sector_code)}
                    />
                  ))}
                  {!sectors.length && <p className="muted-copy">暂无板块强度数据，请先下载数据并执行复盘。</p>}
                </div>
                <div className="market-sector-detail">
                  <div>
                    <strong>{selectedSector?.sector_code ?? '未选择板块'}</strong>
                    <span>{selectedSector ? TIER_LABELS[selectedSector.tier] ?? selectedSector.tier : '-'}</span>
                  </div>
                  <div className="market-sector-metrics">
                    <span>涨停 {selectedSector?.limit_up_count ?? 0}</span>
                    <span>最高 {selectedSector?.max_board ?? 0}板</span>
                    <span>强度 {Math.round((selectedSector?.strength_score ?? 0) * 100)}</span>
                  </div>
                  <div className="market-sector-stock-list">
                    {sectorStocks.map((stock) => (
                      <button
                        key={stock.security_code}
                        type="button"
                        onClick={() => void openStock(stock)}
                      >
                        <strong>{stock.security_name}</strong>
                        <span>{stock.security_code}</span>
                        <span>{compactAmount(stock.amount)}</span>
                        <em className={stock.change_pct >= 0 ? 'rise-text' : 'fall-text'}>
                          {signed(stock.change_pct)}%
                        </em>
                      </button>
                    ))}
                    {!sectorStocks.length && sectorEvents.map((event) => {
                      const performance = performanceMap.get(event.security_code) ?? null
                      return (
                        <button
                          key={`${event.security_code}-${event.event_type}`}
                          type="button"
                          onClick={() => openEventStock(event, performance)}
                        >
                          <strong>{event.security_name}</strong>
                          <span>{event.security_code}</span>
                          <span>{event.board_count || 1}板</span>
                          <em className={(performance?.change_pct ?? 0) >= 0 ? 'rise-text' : 'fall-text'}>
                            {performance ? `${signed(performance.change_pct)}%` : '-'}
                          </em>
                        </button>
                      )
                    })}
                    {!sectorStocks.length && !sectorEvents.length && <p className="muted-copy">这个板块暂无股票明细。</p>}
                  </div>
                </div>
              </div>
            </article>

            <article className="market-hero-panel">
              <div className="section-title">
                <div>
                  <span>STOCK POOL</span>
                  <strong>活跃个股</strong>
                </div>
                <div className="market-segment">
                  <button className={stockMode === 'gainers' ? 'active' : ''} onClick={() => setStockMode('gainers')} type="button">涨幅</button>
                  <button className={stockMode === 'amount' ? 'active' : ''} onClick={() => setStockMode('amount')} type="button">成交额</button>
                  <button className={stockMode === 'losers' ? 'active' : ''} onClick={() => setStockMode('losers')} type="button">跌幅</button>
                </div>
              </div>
              <div className="market-stock-table">
                {activeStocks.map((stock) => (
                  <button key={`${stock.security_code}-${stockMode}`} type="button" onClick={() => void openStock(stock)}>
                    <strong>{stock.security_name}</strong>
                    <span>{stock.security_code}</span>
                    <span>{stock.sector ?? '-'}</span>
                    <em className={stock.change_pct >= 0 ? 'rise-text' : 'fall-text'}>
                      {signed(stock.change_pct)}%
                    </em>
                    <small>{compactAmount(stock.amount)}</small>
                  </button>
                ))}
                {!activeStocks.length && <p className="muted-copy">暂无行情榜数据。请先在数据下载里补齐日线。</p>}
              </div>
            </article>
          </section>

          <section className="market-hero-panel market-pattern-panel">
            <div className="section-title">
              <div>
                <span>PATTERN SCAN</span>
                <strong>老鸭头形态池</strong>
              </div>
              <span className="tag">{oldDuckHeads.length}</span>
            </div>
            <div className="pattern-explain">
              <span>算法条件：前期上攻、回调缩量、均线未破坏、当前贴近或突破鸭嘴。</span>
              <span>扫描范围：本地已有日 K 的股票，不包含未下载行情。</span>
            </div>
            <div className="old-duck-list">
              {oldDuckHeads.map((item) => (
                <button
                  key={item.security_code}
                  type="button"
                  onClick={() => void openStock(moverFromOldDuckHead(item))}
                >
                  <div>
                    <strong>{item.security_name}</strong>
                    <span>{item.security_code} · {item.sector ?? '-'}</span>
                  </div>
                  <em>{item.stage}</em>
                  <span>评分 {item.score.toFixed(1)}</span>
                  <span>上攻 {item.impulse_return_pct.toFixed(1)}%</span>
                  <span>回撤 {item.pullback_depth_pct.toFixed(1)}%</span>
                  <span>距鸭头 {signed(item.distance_to_head_pct)}%</span>
                  <small>{item.reasons[0]}</small>
                </button>
              ))}
              {!oldDuckHeads.length && (
                <p className="muted-copy">当前已有日 K 中暂未筛到老鸭头形态，或本地日 K 覆盖还不够完整。</p>
              )}
            </div>
          </section>

          <section className="market-hero-panel market-ladder-panel">
            <div className="section-title">
              <div>
                <span>LIMIT-UP LADDER</span>
                <strong>涨停天梯</strong>
              </div>
              <span className="tag">今日 {date} · 昨日 {previousLadderDate}</span>
            </div>
            <div className="market-ladder-grid">
              {ladder.map((group) => (
                <div key={group.level} className="market-ladder-group">
                  <div className="market-ladder-group-head">
                    <strong>{group.level}板</strong>
                    <span>今 {group.today.length} · 昨 {group.previous.length}</span>
                  </div>
                  <div className="market-ladder-columns">
                    <LadderLane
                      title="今天涨停"
                      items={group.today}
                      emptyText="今日暂无"
                      onOpen={openEventStock}
                    />
                    <LadderLane
                      title="昨日涨停 · 今日表现"
                      items={group.previous}
                      emptyText="昨日暂无"
                      onOpen={openEventStock}
                    />
                  </div>
                </div>
              ))}
              {!ladder.length && <p className="muted-copy">暂无涨停天梯数据，请先执行复盘或补齐涨停数据。</p>}
            </div>
          </section>
        </>
      )}

      {selectedStock && (
        <KlineModal
          stock={selectedStock}
          bars={selectedBars}
          loading={chartLoading}
          onClose={() => {
            setSelectedStock(null)
            setSelectedBars([])
          }}
        />
      )}
    </div>
  )
}

function BreadthBar({ breadth }: { breadth: MarketBreadth | null }) {
  const total = Math.max(1, breadth?.total ?? 0)
  const up = ((breadth?.up_count ?? 0) / total) * 100
  const flat = ((breadth?.flat_count ?? 0) / total) * 100
  const down = Math.max(0, 100 - up - flat)
  const upCount = breadth?.up_count ?? 0
  const flatCount = breadth?.flat_count ?? 0
  const downCount = breadth?.down_count ?? 0
  return (
    <div className="market-breadth">
      <div className="market-breadth-bar">
        <i className="up" style={{ width: `${up}%` }}>
          <span>上涨 {upCount}</span>
        </i>
        <i className="flat" style={{ width: `${flat}%` }}>
          <span>平盘 {flatCount}</span>
        </i>
        <i className="down" style={{ width: `${down}%` }}>
          <span>下跌 {downCount}</span>
        </i>
      </div>
    </div>
  )
}

function StreakChart({ entries }: { entries: [number, number][] }) {
  if (!entries.length) return <div className="market-empty-chart">暂无连板结构数据</div>
  const maxCount = Math.max(...entries.map(([, count]) => count), 1)
  return (
    <div className="market-streak-chart">
      {entries.map(([board, count]) => (
        <div key={board}>
          <strong>{count}</strong>
          <i style={{ height: `${Math.max(8, (count / maxCount) * 150)}px` }} />
          <span>{board}板</span>
        </div>
      ))}
    </div>
  )
}

function SectorRow({
  sector,
  active,
  onClick,
}: {
  sector: SectorSnapshot
  active: boolean
  onClick: () => void
}) {
  return (
    <button className={`market-sector-row ${active ? 'active' : ''}`} type="button" onClick={onClick}>
      <div>
        <strong>{sector.sector_code}</strong>
        <span>{TIER_LABELS[sector.tier] ?? sector.tier}</span>
      </div>
      <i style={{ width: `${Math.min(100, Math.max(8, sector.strength_score * 100))}%` }} />
      <small>涨停 {sector.limit_up_count} · 最高 {sector.max_board}板 · 强度 {Math.round(sector.strength_score * 100)}</small>
    </button>
  )
}

function LadderLane({
  title,
  items,
  emptyText,
  onOpen,
}: {
  title: string
  items: LadderItem[]
  emptyText: string
  onOpen: (event: LimitEvent, performance: MarketMover | null) => void
}) {
  return (
    <div className="market-ladder-lane">
      <div>
        <span>{title}</span>
        <strong>{items.length}</strong>
      </div>
      <div className="market-ladder-stock-list">
        {items.map(({ event, performance }) => (
          <button
            key={`${title}-${event.security_code}`}
            type="button"
            onClick={() => onOpen(event, performance)}
          >
            <strong>{event.security_name}</strong>
            <span>{event.security_code}</span>
            <small>{event.sector_code ?? '-'}</small>
            <em className={(performance?.change_pct ?? 0) >= 0 ? 'rise-text' : 'fall-text'}>
              {performance ? `${signed(performance.change_pct)}%` : '-'}
            </em>
          </button>
        ))}
        {!items.length && <p className="muted-copy">{emptyText}</p>}
      </div>
    </div>
  )
}

function KlineModal({
  stock,
  bars,
  loading,
  onClose,
}: {
  stock: MarketMover
  bars: Bar[]
  loading: boolean
  onClose: () => void
}) {
  const latest = bars.at(-1)
  return (
    <div className="kline-modal-backdrop" role="presentation" onClick={onClose}>
      <section className="kline-modal" role="dialog" aria-modal="true" onClick={(event) => event.stopPropagation()}>
        <header className="kline-modal-header">
          <div>
            <span>{stock.security_code} · {stock.sector ?? '未分类'}</span>
            <h3>{stock.security_name}</h3>
          </div>
          <div>
            <strong className={stock.change_pct >= 0 ? 'rise-text' : 'fall-text'}>{signed(stock.change_pct)}%</strong>
            <button type="button" onClick={onClose}>关闭</button>
          </div>
        </header>
        <div className="kline-modal-metrics">
          <span>开 {money(latest?.open ?? stock.open)}</span>
          <span>高 {money(latest?.high ?? stock.high)}</span>
          <span>低 {money(latest?.low ?? stock.low)}</span>
          <span>收 {money(latest?.close ?? stock.close)}</span>
          <span>额 {compactAmount(latest?.amount ?? stock.amount)}</span>
        </div>
        {loading ? <LoadingSpinner text="加载K线..." /> : <CandlestickChart bars={bars} />}
      </section>
    </div>
  )
}

function CandlestickChart({ bars }: { bars: Bar[] }) {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null)
  const visible = bars.slice(-120)
  if (!visible.length) return <div className="kline-empty">日线未下载或上游暂不可用</div>

  const width = 1040
  const height = 520
  const left = 48
  const right = 72
  const topPad = 24
  const volumeHeight = 96
  const priceHeight = height - volumeHeight - 48
  const plotWidth = width - left - right
  const prices = visible.flatMap((bar) => [Number(bar.high), Number(bar.low)])
  const maxPrice = Math.max(...prices)
  const minPrice = Math.min(...prices)
  const range = maxPrice - minPrice || 1
  const maxVolume = Math.max(...visible.map((bar) => Number(bar.volume))) || 1
  const gap = plotWidth / visible.length
  const candleWidth = Math.max(4, Math.min(9, gap * 0.62))
  const ma5 = movingAverage(visible, 5)
  const ma10 = movingAverage(visible, 10)
  const ma20 = movingAverage(visible, 20)
  const x = (index: number) => left + index * gap + gap / 2
  const y = (price: number) => topPad + ((maxPrice - price) / range) * (priceHeight - 20)
  const volumeY = (volume: number) => height - 22 - (volume / maxVolume) * (volumeHeight - 12)
  const last = visible.at(-1)
  const hoverBar = hoverIndex === null ? null : visible[hoverIndex]
  const hoverX = hoverIndex === null ? null : x(hoverIndex)
  const hoverY = hoverBar ? y(Number(hoverBar.close)) : null
  const tooltipX = hoverIndex !== null && hoverIndex > visible.length * 0.66 ? left + 12 : width - right - 222
  const tooltipY = topPad + 12
  const prevClose = hoverIndex !== null && hoverIndex > 0 ? Number(visible[hoverIndex - 1].close) : null
  const hoverChange = hoverBar && prevClose ? ((Number(hoverBar.close) - prevClose) / prevClose) * 100 : 0
  const hoverAmplitude = hoverBar && prevClose
    ? ((Number(hoverBar.high) - Number(hoverBar.low)) / prevClose) * 100
    : 0
  const hoverMa5 = hoverIndex === null ? null : ma5[hoverIndex]
  const hoverMa10 = hoverIndex === null ? null : ma10[hoverIndex]
  const hoverMa20 = hoverIndex === null ? null : ma20[hoverIndex]

  return (
    <div className="market-kline-chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="A股日K线">
        {[0, 1, 2, 3, 4].map((line) => {
          const yy = topPad + line * ((priceHeight - 20) / 4)
          const value = maxPrice - (range * line) / 4
          return (
            <g key={line}>
              <line x1={left} x2={width - right} y1={yy} y2={yy} className="grid-line" />
              <text x={width - right + 8} y={yy + 4} className="price-label">{money(value)}</text>
            </g>
          )
        })}
        <Polyline points={ma5.map((value, index) => [x(index), y(value)])} className="ma ma5" />
        <Polyline points={ma10.map((value, index) => [x(index), y(value)])} className="ma ma10" />
        <Polyline points={ma20.map((value, index) => [x(index), y(value)])} className="ma ma20" />
        {visible.map((bar, index) => {
          const open = Number(bar.open)
          const high = Number(bar.high)
          const low = Number(bar.low)
          const close = Number(bar.close)
          const rise = close >= open
          const colorClass = rise ? 'candle rise' : 'candle fall'
          const top = y(Math.max(open, close))
          const bodyHeight = Math.max(2, Math.abs(y(open) - y(close)))
          return (
            <g key={bar.id}>
              <line x1={x(index)} x2={x(index)} y1={y(high)} y2={y(low)} className={colorClass} />
              <rect x={x(index) - candleWidth / 2} y={top} width={candleWidth} height={bodyHeight} className={colorClass} />
              <rect
                x={x(index) - candleWidth / 2}
                y={volumeY(Number(bar.volume))}
                width={candleWidth}
                height={height - 22 - volumeY(Number(bar.volume))}
                className={`volume ${rise ? 'rise' : 'fall'}`}
              />
            </g>
          )
        })}
        <line x1={left} x2={width - right} y1={height - volumeHeight - 18} y2={height - volumeHeight - 18} className="grid-line strong" />
        <text x={left} y="18" className="price-label">MA5</text>
        <text x={left + 42} y="18" className="price-label ma10-label">MA10</text>
        <text x={left + 90} y="18" className="price-label ma20-label">MA20</text>
        {last && <text x={width - right + 8} y={y(Number(last.close)) + 4} className="price-label last-price">{money(last.close)}</text>}
        {hoverBar && hoverX !== null && hoverY !== null && (
          <g className="kline-crosshair">
            <line x1={hoverX} x2={hoverX} y1={topPad} y2={height - 22} />
            <line x1={left} x2={width - right} y1={hoverY} y2={hoverY} />
            <circle cx={hoverX} cy={hoverY} r="4" />
            <rect x={tooltipX} y={tooltipY} width="210" height="164" rx="7" />
            <text x={tooltipX + 10} y={tooltipY + 20} className="kline-tooltip-title">
              {formatTradeDate(hoverBar.observed_at)}
            </text>
            <text x={tooltipX + 10} y={tooltipY + 43}>开 {money(hoverBar.open)}</text>
            <text x={tooltipX + 110} y={tooltipY + 43}>高 {money(hoverBar.high)}</text>
            <text x={tooltipX + 10} y={tooltipY + 64}>低 {money(hoverBar.low)}</text>
            <text x={tooltipX + 110} y={tooltipY + 64}>收 {money(hoverBar.close)}</text>
            <text x={tooltipX + 10} y={tooltipY + 87}>涨跌 {signed(hoverChange)}%</text>
            <text x={tooltipX + 110} y={tooltipY + 87}>振幅 {hoverAmplitude.toFixed(2)}%</text>
            <text x={tooltipX + 10} y={tooltipY + 110}>量 {compactVolume(hoverBar.volume)}</text>
            <text x={tooltipX + 110} y={tooltipY + 110}>额 {compactAmount(hoverBar.amount)}</text>
            <text x={tooltipX + 10} y={tooltipY + 133}>MA5 {money(hoverMa5)}</text>
            <text x={tooltipX + 110} y={tooltipY + 133}>MA10 {money(hoverMa10)}</text>
            <text x={tooltipX + 10} y={tooltipY + 154}>MA20 {money(hoverMa20)}</text>
          </g>
        )}
        {visible.map((bar, index) => (
          <rect
            key={`hit-${bar.id}`}
            x={left + index * gap}
            y={topPad}
            width={Math.max(2, gap)}
            height={height - topPad - 22}
            className="kline-hit-area"
            onMouseEnter={() => setHoverIndex(index)}
            onMouseMove={() => setHoverIndex(index)}
          />
        ))}
      </svg>
      <div className="kline-meta">
        <span>显示最近 {visible.length} 根日K</span>
        <span>红涨绿跌 · 下方为成交量 · 均线 MA5 / MA10 / MA20</span>
      </div>
    </div>
  )
}

function Polyline({ points, className }: { points: number[][]; className: string }) {
  return <polyline points={points.map(([px, py]) => `${px},${py}`).join(' ')} className={className} fill="none" />
}

function movingAverage(bars: Bar[], period: number) {
  return bars.map((_, index) => {
    const slice = bars.slice(Math.max(0, index - period + 1), index + 1)
    return slice.reduce((sum, bar) => sum + Number(bar.close), 0) / slice.length
  })
}

function previousTradeDate(dates: ReviewDate[], current: string) {
  const index = dates.findIndex((item) => item.trade_date === current)
  if (index >= 0) return dates[index + 1]?.trade_date ?? null
  return dates.find((item) => item.trade_date < current)?.trade_date ?? null
}

function moverFromEvent(event: LimitEvent, performance: MarketMover | null, tradeDate: string): MarketMover {
  return {
    security_code: event.security_code,
    security_name: event.security_name,
    sector: event.sector_code,
    trade_date: performance?.trade_date ?? tradeDate,
    open: performance?.open ?? 0,
    high: performance?.high ?? 0,
    low: performance?.low ?? 0,
    close: performance?.close ?? 0,
    prev_close: performance?.prev_close ?? null,
    change_pct: performance?.change_pct ?? 0,
    amplitude_pct: performance?.amplitude_pct ?? 0,
    volume: performance?.volume ?? 0,
    amount: performance?.amount ?? 0,
  }
}

function moverFromOldDuckHead(item: OldDuckHeadCandidate): MarketMover {
  return {
    security_code: item.security_code,
    security_name: item.security_name,
    sector: item.sector,
    trade_date: item.trade_date,
    open: item.close,
    high: item.head_price,
    low: item.pullback_low,
    close: item.close,
    prev_close: null,
    change_pct: item.distance_to_head_pct,
    amplitude_pct: item.pullback_depth_pct,
    volume: 0,
    amount: 0,
  }
}

function signed(value: number) {
  return `${value >= 0 ? '+' : ''}${value.toFixed(2)}`
}

function money(value: number | string | null | undefined) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '-'
  return Number(value).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function formatTradeDate(value: string) {
  return value.slice(0, 10)
}

function compactVolume(value: number | string | null | undefined) {
  const number = Number(value)
  if (!Number.isFinite(number)) return '-'
  if (number >= 100000000) return `${(number / 100000000).toFixed(2)}亿手`
  if (number >= 10000) return `${(number / 10000).toFixed(1)}万手`
  return number.toFixed(0)
}

function compactAmount(value: number | string | null | undefined) {
  const number = Number(value)
  if (!Number.isFinite(number)) return '-'
  if (number >= 100000000) return `${(number / 100000000).toFixed(1)}亿`
  if (number >= 10000) return `${(number / 10000).toFixed(0)}万`
  return number.toFixed(0)
}
