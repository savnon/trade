import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  createDataDownloadTask,
  getComprehensiveTrainingContext,
  getReviewDates,
  getSecurityBars,
  searchComprehensiveStocks,
} from '../api/client'
import type { Bar, ComprehensiveSector, ComprehensiveStock, ComprehensiveTrainingContext, ReviewDate } from '../api/types'
import { EmotionBadge, ErrorBox, LoadingSpinner, MetricCard } from '../components/EmotionBadge'

interface Trade {
  id: number
  side: 'buy' | 'sell'
  code: string
  name: string
  price: number
  quantity: number
  date: string
}

const DEFAULT_CASH = 100000

export function ComprehensiveTraining() {
  const [tradeDate, setTradeDate] = useState('')
  const [reviewDates, setReviewDates] = useState<ReviewDate[]>([])
  const [context, setContext] = useState<ComprehensiveTrainingContext | null>(null)
  const [selected, setSelected] = useState<ComprehensiveStock | null>(null)
  const [selectedSector, setSelectedSector] = useState<ComprehensiveSector | null>(null)
  const [selectedBars, setSelectedBars] = useState<Bar[]>([])
  const [query, setQuery] = useState('')
  const [searchResults, setSearchResults] = useState<ComprehensiveStock[]>([])
  const [initialCash, setInitialCash] = useState(DEFAULT_CASH)
  const [cash, setCash] = useState(DEFAULT_CASH)
  const [quantity, setQuantity] = useState(1000)
  const [trades, setTrades] = useState<Trade[]>([])
  const [loading, setLoading] = useState(false)
  const [chartLoading, setChartLoading] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    async function init() {
      const dates = await getReviewDates(260)
      setReviewDates(dates)
      setTradeDate(dates[0]?.trade_date ?? new Date().toISOString().slice(0, 10))
    }
    void init()
  }, [])

  useEffect(() => {
    if (!tradeDate) return
    void loadContext(tradeDate)
  }, [tradeDate])

  async function loadContext(date: string) {
    setLoading(true)
    setError('')
    try {
      const data = await getComprehensiveTrainingContext(date, 800)
      setContext(data)
      const sectors = [...data.sector_ladder].sort((a, b) => b.strength_score - a.strength_score)
      setSelectedSector(sectors[0] ?? null)
      const pool = data.stock_pool.slice(0, 120)
      setSearchResults(pool)
      if (pool[0]) {
        await selectStock(pool[0], data.trade_date)
      } else {
        setSelected(null)
        setSelectedBars([])
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  async function selectStock(stock: ComprehensiveStock, endDate = tradeDate) {
    setSelected(stock)
    setChartLoading(true)
    setError('')
    try {
      const bars = await getSecurityBars(stock.security_code, {
        period: 'daily',
        end_date: endDate || stock.trade_date,
        limit: 260,
      })
      setSelectedBars(bars)
      const latest = bars[bars.length - 1]
      if (latest && Number(stock.close) <= 0) {
        const previous = bars[bars.length - 2]
        const change = previous && Number(previous.close) !== 0
          ? ((Number(latest.close) - Number(previous.close)) / Number(previous.close)) * 100
          : stock.change_pct
        setSelected({
          ...stock,
          close: Number(latest.close),
          change_pct: Number(change.toFixed(2)),
          volume: Number(latest.volume),
          amount: Number(latest.amount),
        })
      }
    } catch (err) {
      setSelectedBars([])
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setChartLoading(false)
    }
  }

  async function searchStocks(value = query) {
    if (!context?.previous_trade_date) return
    setError('')
    try {
      const data = await searchComprehensiveStocks(context.previous_trade_date, value, 500)
      setSearchResults(data)
      if (data[0]) await selectStock(data[0])
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function downloadYearData() {
    setDownloading(true)
    setError('')
    try {
      await createDataDownloadTask({
        name: '综合训练最近一年全A数据',
        provider_name: 'akshare',
        data_kind: 'all',
        period: 'daily',
        recent_year: true,
        codes: [],
        incremental: true,
        resume_enabled: true,
      })
      await loadContext(tradeDate)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setDownloading(false)
    }
  }

  function resetCapital() {
    const nextCash = Math.max(0, Number(initialCash) || DEFAULT_CASH)
    setInitialCash(nextCash)
    setCash(nextCash)
    setTrades([])
    setError('')
  }

  function moveDate(direction: 'prev' | 'next') {
    const index = reviewDates.findIndex((item) => item.trade_date === tradeDate)
    if (index < 0) return
    const nextIndex = direction === 'prev' ? index + 1 : index - 1
    const nextDate = reviewDates[nextIndex]?.trade_date
    if (nextDate) setTradeDate(nextDate)
  }

  function place(side: 'buy' | 'sell') {
    if (!selected || quantity <= 0) return
    const notional = Number(selected.close) * quantity
    if (side === 'buy' && cash < notional) {
      setError('现金不足')
      return
    }
    if (side === 'sell' && positionQty(selected.security_code) < quantity) {
      setError('持仓不足')
      return
    }
    setCash((current) => side === 'buy' ? current - notional : current + notional)
    setTrades((current) => [
      {
        id: Date.now(),
        side,
        code: selected.security_code,
        name: selected.security_name,
        price: Number(selected.close),
        quantity,
        date: tradeDate,
      },
      ...current,
    ])
    setError('')
  }

  function positionQty(code: string) {
    return trades.reduce((sum, trade) => {
      if (trade.code !== code) return sum
      return sum + (trade.side === 'buy' ? trade.quantity : -trade.quantity)
    }, 0)
  }

  const positions = useMemo(() => {
    const map = new Map<string, { code: string; name: string; qty: number; cost: number }>()
    for (const trade of trades.slice().reverse()) {
      const item = map.get(trade.code) ?? { code: trade.code, name: trade.name, qty: 0, cost: 0 }
      if (trade.side === 'buy') {
        item.cost += trade.price * trade.quantity
        item.qty += trade.quantity
      } else {
        item.qty -= trade.quantity
      }
      map.set(trade.code, item)
    }
    return [...map.values()].filter((item) => item.qty > 0)
  }, [trades])

  const marketValue = positions.reduce((sum, item) => {
    const stock = [...(context?.stock_pool ?? []), ...searchResults].find((row) => row.security_code === item.code)
    return sum + (stock?.close ?? 0) * item.qty
  }, 0)

  const dateIndex = reviewDates.findIndex((item) => item.trade_date === tradeDate)
  const sectorPool = useMemo(
    () => [...(context?.sector_ladder ?? [])].sort((a, b) => b.strength_score - a.strength_score),
    [context],
  )
  const sectorStocks = useMemo(
    () => [...(selectedSector?.stocks ?? [])].sort((a, b) => b.change_pct - a.change_pct),
    [selectedSector],
  )
  const review = context?.review
  const selectedTradable = Boolean(selected && Number(selected.close) > 0)

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">COMPREHENSIVE TRAINING</p>
          <h2>综合训练</h2>
          <p>先看前一交易日的连板、板块和市场状态，再从全A里选标的；买入卖出都按训练日收盘价成交。</p>
        </div>
        <div className="comprehensive-toolbar">
          <button type="button" onClick={() => moveDate('prev')} disabled={dateIndex < 0 || dateIndex >= reviewDates.length - 1}>上一天</button>
          <input type="date" value={tradeDate} onChange={(event) => setTradeDate(event.target.value)} />
          <button type="button" onClick={() => moveDate('next')} disabled={dateIndex <= 0}>下一天</button>
          <button type="button" onClick={() => loadContext(tradeDate)}>刷新</button>
          <Link className="table-action" to="/downloads">数据下载</Link>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载综合训练数据..." />}

      {context && !context.has_full_year_data && (
        <section className="training-data-warning">
          <div>
            <strong>最近一年全A数据不完整</strong>
            <span>当前覆盖 {context.coverage_days} 个交易日。综合训练需要完整日线、板块和涨停数据，建议先增量下载最近一年全A数据。</span>
          </div>
          <button type="button" onClick={downloadYearData} disabled={downloading}>
            {downloading ? '已创建下载任务...' : '下载最近一年全A数据'}
          </button>
        </section>
      )}

      {context && (
        <div className="comprehensive-layout">
          <main className="comprehensive-main">
            <section className="metric-grid">
              <MetricCard label="训练日期" value={context.trade_date} sub={`观察前日 ${context.previous_trade_date ?? '-'}`} />
              <MetricCard label="全A样本" value={context.security_count} sub={`覆盖 ${context.coverage_days} 天`} />
              <MetricCard label="前日涨停/活跃" value={review?.snapshot?.limit_up_count ?? review?.limit_events.length ?? 0} tone="rise" />
              <MetricCard label="账户权益" value={money(cash + marketValue)} sub={`现金 ${money(cash)}`} />
            </section>

            <section className="training-board capital-panel">
              <div className="section-title">
                <div>
                  <span>资金池</span>
                  <strong>{money(cash + marketValue)}</strong>
                </div>
              </div>
              <div className="capital-grid">
                <label>起始资金<input type="number" value={initialCash} onChange={(event) => setInitialCash(Number(event.target.value))} /></label>
                <div><span>可用现金</span><strong>{money(cash)}</strong></div>
                <div><span>持仓市值</span><strong>{money(marketValue)}</strong></div>
                <button type="button" onClick={resetCapital}>重置资金池</button>
              </div>
            </section>

            {review && (
              <section className="training-board comprehensive-card">
                <div className="section-title">
                  <div>
                    <span>前一天大盘走势与综合信息</span>
                    <strong>{context.previous_trade_date}</strong>
                  </div>
                  <EmotionBadge emotion={review.emotion} />
                </div>
                <div className="market-brief">
                  <span>涨停/活跃 {review.snapshot?.limit_up_count ?? review.limit_events.length}</span>
                  <span>跌停 {review.snapshot?.limit_down_count ?? 0}</span>
                  <span>炸板 {review.snapshot?.broken_board_count ?? 0}</span>
                  <span>高度 {review.snapshot?.max_streak ?? 0}</span>
                  <span>板块 {review.sectors.length}</span>
                </div>
              </section>
            )}

            <section className="comprehensive-grid">
              <article className="training-board comprehensive-card">
                <div className="section-title">
                  <div>
                    <span>连板天梯</span>
                    <strong>前一日强度</strong>
                  </div>
                </div>
                <div className="ladder-list">
                  {Object.entries(context.limit_ladder).map(([level, events]) => (
                    <div key={level}>
                      <strong>{level}</strong>
                      <div>
                        {events.map((event) => (
                          <button type="button" key={event.security_code} onClick={() => searchStocks(event.security_code)}>
                            {event.security_name} {event.security_code}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                  {Object.keys(context.limit_ladder).length === 0 && <p className="muted-copy">暂无连板数据</p>}
                </div>
              </article>

              <article className="training-board comprehensive-card">
                <div className="section-title">
                  <div>
                    <span>板块强度池</span>
                    <strong>{sectorPool.length} 个板块</strong>
                  </div>
                </div>
                <div className="sector-strength-layout">
                  <div className="sector-strength-list">
                    {sectorPool.map((sector) => (
                      <button
                        type="button"
                        key={sector.sector_code}
                        className={selectedSector?.sector_code === sector.sector_code ? 'active' : ''}
                        onClick={() => setSelectedSector(sector)}
                      >
                        <strong>{sector.sector_code}</strong>
                        <span>强度 {sector.strength_score} · 均涨 {sector.avg_change_pct}% · 上涨 {sector.up_count}</span>
                      </button>
                    ))}
                  </div>
                  <div className="sector-stock-list">
                    {sectorStocks.map((stock) => (
                      <button type="button" key={stock.security_code} onClick={() => selectStock(stock)}>
                        <span>{stock.security_name} {stock.security_code}</span>
                        <strong className={stock.change_pct >= 0 ? 'rise-text' : 'fall-text'}>{stock.change_pct}%</strong>
                      </button>
                    ))}
                    {sectorStocks.length === 0 && <p className="muted-copy">请选择板块</p>}
                  </div>
                </div>
              </article>
            </section>

            <section className="training-board comprehensive-card">
              <div className="section-title">
                <div>
                  <span>全A股票池</span>
                  <strong>{searchResults.length} 条</strong>
                </div>
              </div>
              <div className="stock-search">
                <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="输入代码或名称搜索全A" />
                <button type="button" onClick={() => searchStocks()}>搜索</button>
              </div>
              <div className="stock-pool-table">
                {searchResults.map((stock) => (
                  <button
                    type="button"
                    key={stock.security_code}
                    className={selected?.security_code === stock.security_code ? 'active' : ''}
                    onClick={() => selectStock(stock)}
                  >
                    <span>{stock.security_code}</span>
                    <strong>{stock.security_name}</strong>
                    <span>{stock.sector_code}</span>
                    <span>{money(stock.close)}</span>
                    <span className={stock.change_pct >= 0 ? 'rise-text' : 'fall-text'}>{stock.change_pct}%</span>
                  </button>
                ))}
              </div>
            </section>
          </main>

          <aside className="comprehensive-side">
            <section className="training-board">
              <div className="section-title">
                <div>
                  <span>下单面板</span>
                  <strong>{selected ? `${selected.security_name} ${selected.security_code}` : '未选择'}</strong>
                </div>
              </div>
              {selected ? (
                <div className="comprehensive-order">
                  <div>
                    <span>收盘价</span>
                    <strong>{money(selected.close)}</strong>
                  </div>
                  <div>
                    <span>涨跌幅</span>
                    <strong className={selected.change_pct >= 0 ? 'rise-text' : 'fall-text'}>{selected.change_pct}%</strong>
                  </div>
                  <label>数量<input type="number" value={quantity} onChange={(event) => setQuantity(Number(event.target.value))} /></label>
                  <button type="button" onClick={() => place('buy')} disabled={!selectedTradable}>按收盘价买入</button>
                  <button type="button" onClick={() => place('sell')} disabled={!selectedTradable}>按收盘价卖出</button>
                  <small>
                    {selectedTradable
                      ? `当前持仓 ${positionQty(selected.security_code)} 股`
                      : '该股日线尚未下载，无法按收盘价训练'}
                  </small>
                </div>
              ) : <p className="muted-copy">请选择股票</p>}
            </section>

            <section className="training-board selected-stock-chart">
              <div className="section-title">
                <div>
                  <span>日K线</span>
                  <strong>{selected ? `${selected.security_name} ${selected.security_code}` : '未选择'}</strong>
                </div>
              </div>
              {chartLoading
                ? <LoadingSpinner text="加载K线..." />
                : <CandlestickChart bars={selectedBars} hasSelection={Boolean(selected)} />}
            </section>

            <section className="training-board compact">
              <div className="section-title">
                <div>
                  <span>持仓</span>
                  <strong>{positions.length} 只</strong>
                </div>
              </div>
              <div className="position-list">
                {positions.map((item) => (
                  <div key={item.code}>
                    <strong>{item.name} {item.code}</strong>
                    <span>{item.qty} 股 · 成本 {money(item.cost / item.qty)}</span>
                  </div>
                ))}
                {positions.length === 0 && <p className="muted-copy">暂无持仓</p>}
              </div>
            </section>

            <section className="training-board compact">
              <div className="section-title">
                <div>
                  <span>成交</span>
                  <strong>{trades.length} 笔</strong>
                </div>
              </div>
              <div className="fill-list">
                {trades.map((trade) => (
                  <div key={trade.id}>
                    <span className={trade.side === 'buy' ? 'rise-text' : 'fall-text'}>{trade.side === 'buy' ? '买入' : '卖出'}</span>
                    <strong>{trade.name} {trade.quantity} 股</strong>
                    <small>{trade.date} · {money(trade.price)}</small>
                  </div>
                ))}
                {trades.length === 0 && <p className="muted-copy">暂无成交</p>}
              </div>
            </section>
          </aside>
        </div>
      )}
    </div>
  )
}

function CandlestickChart({ bars, hasSelection }: { bars: Bar[]; hasSelection: boolean }) {
  const visible = bars.slice(-90)
  if (visible.length === 0) {
    return <div className="kline-empty">{hasSelection ? '日线未下载或上游暂不可用' : '点击股票后显示日K线'}</div>
  }
  const width = 900
  const height = 390
  const volumeHeight = 76
  const priceHeight = height - volumeHeight - 22
  const prices = visible.flatMap((bar) => [Number(bar.high), Number(bar.low)])
  const maxPrice = Math.max(...prices)
  const minPrice = Math.min(...prices)
  const range = maxPrice - minPrice || 1
  const maxVolume = Math.max(...visible.map((bar) => Number(bar.volume))) || 1
  const gap = width / visible.length
  const candleWidth = Math.max(4, Math.min(10, gap * 0.58))
  const ma5 = movingAverage(visible, 5)
  const ma10 = movingAverage(visible, 10)
  const y = (price: number) => 12 + ((maxPrice - price) / range) * (priceHeight - 20)
  const x = (index: number) => index * gap + gap / 2

  return (
    <div className="kline-chart compact-kline">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="综合训练日K线">
        {[0, 1, 2, 3].map((line) => (
          <line key={line} x1="0" x2={width} y1={18 + line * 76} y2={18 + line * 76} className="grid-line" />
        ))}
        <Polyline points={ma5.map((value, index) => [x(index), y(value)])} className="ma ma5" />
        <Polyline points={ma10.map((value, index) => [x(index), y(value)])} className="ma ma10" />
        {visible.map((bar, index) => {
          const open = Number(bar.open)
          const high = Number(bar.high)
          const low = Number(bar.low)
          const close = Number(bar.close)
          const rise = close >= open
          const colorClass = rise ? 'candle rise' : 'candle fall'
          const top = y(Math.max(open, close))
          const bodyHeight = Math.max(2, Math.abs(y(open) - y(close)))
          const volume = (Number(bar.volume) / maxVolume) * (volumeHeight - 10)
          return (
            <g key={bar.id}>
              <line x1={x(index)} x2={x(index)} y1={y(high)} y2={y(low)} className={colorClass} />
              <rect x={x(index) - candleWidth / 2} y={top} width={candleWidth} height={bodyHeight} className={colorClass} />
              <rect x={x(index) - candleWidth / 2} y={height - volume} width={candleWidth} height={volume} className={`volume ${rise ? 'rise' : 'fall'}`} />
              {index === visible.length - 1 && (
                <line x1={x(index)} x2={x(index)} y1="4" y2={height} className="current-line" />
              )}
            </g>
          )
        })}
        <text x="8" y="16" className="price-label">MA5</text>
        <text x="48" y="16" className="price-label ma10-label">MA10</text>
        <text x={width - 88} y="16" className="price-label">{money(maxPrice)}</text>
        <text x={width - 88} y={priceHeight - 4} className="price-label">{money(minPrice)}</text>
      </svg>
      <div className="kline-meta">
        <span>显示最近 {visible.length} 根</span>
        <span>红涨绿跌 · 下方为成交量</span>
      </div>
    </div>
  )
}

function Polyline({ points, className }: { points: number[][]; className: string }) {
  return <polyline points={points.map(([x, y]) => `${x},${y}`).join(' ')} className={className} fill="none" />
}

function movingAverage(bars: Bar[], period: number) {
  return bars.map((_, index) => {
    const slice = bars.slice(Math.max(0, index - period + 1), index + 1)
    return slice.reduce((sum, bar) => sum + Number(bar.close), 0) / slice.length
  })
}

function money(value: number | string | null | undefined) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '-'
  return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}
