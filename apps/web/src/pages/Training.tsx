import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  addTrainingJournal,
  createTrainingSession,
  createTrainingSessionsFromCandidates,
  finishTrainingSession,
  getReviewDates,
  getTrainingAIReview,
  getTrainingEquityCurve,
  getTrainingMarketAttribution,
  getTrainingReplay,
  getTrainingSession,
  getTrainingSessions,
  getTrainingStats,
  getTrainingTradeMetrics,
  placeTrainingOrder,
  stepTrainingReplay,
  writebackTrainingToCandidate,
} from '../api/client'
import type {
  Bar,
  EquityCurvePoint,
  PaperFill,
  PaperOrderSide,
  TrainingAIReview,
  TrainingMarketAttribution,
  TrainingMode,
  TrainingReplay,
  TrainingSession,
  TrainingSessionDetail,
  TrainingStats,
  TradeMetric,
} from '../api/types'
import { ErrorBox, LoadingSpinner } from '../components/EmotionBadge'

const tags = ['打板', '低吸', '突破', '回踩', '止损', '纪律执行']

export function Training() {
  const [searchParams] = useSearchParams()
  const autoStarted = useRef(false)
  const userSelectedSession = useRef(false)
  const [sessions, setSessions] = useState<TrainingSession[]>([])
  const [stats, setStats] = useState<TrainingStats[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [detail, setDetail] = useState<TrainingSessionDetail | null>(null)
  const [replay, setReplay] = useState<TrainingReplay | null>(null)
  const [equityCurve, setEquityCurve] = useState<EquityCurvePoint[]>([])
  const [tradeMetrics, setTradeMetrics] = useState<TradeMetric[]>([])
  const [aiReview, setAiReview] = useState<TrainingAIReview | null>(null)
  const [marketAttribution, setMarketAttribution] = useState<TrainingMarketAttribution | null>(null)
  const [securityCode, setSecurityCode] = useState(searchParams.get('code') ?? '002022')
  const [tradeDate, setTradeDate] = useState(searchParams.get('date') ?? '')
  const [mode, setMode] = useState<TrainingMode>('replay')
  const [batchStrategy, setBatchStrategy] = useState('')
  const [initialCash, setInitialCash] = useState(100000)
  const [quantity, setQuantity] = useState(1000)
  const [reason, setReason] = useState('')
  const [journal, setJournal] = useState('')
  const [reviewNotes, setReviewNotes] = useState('')
  const [selectedTags, setSelectedTags] = useState<string[]>(['纪律执行'])
  const [disciplineScore, setDisciplineScore] = useState(80)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const sourceCandidateId = useMemo(() => {
    const value = Number(searchParams.get('candidate'))
    return Number.isInteger(value) && value > 0 ? value : null
  }, [searchParams])

  useEffect(() => {
    async function init() {
      setError('')
      try {
        const [reviewDates, sessionList, statList] = await Promise.all([
          getReviewDates(1),
          getTrainingSessions(),
          getTrainingStats(),
        ])
        if (!tradeDate) setTradeDate(reviewDates[0]?.trade_date ?? '2026-07-24')
        setSessions(sessionList)
        setStats(statList)
        if (!userSelectedSession.current && sessionList[0]) await loadSession(sessionList[0].id)
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err))
      }
    }
    void init()
    // Initial load only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (autoStarted.current || searchParams.get('start') !== '1' || !tradeDate) return
    autoStarted.current = true
    void startTraining()
    // URL action is consumed once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tradeDate])

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement) return
      if (event.key === 'ArrowRight') void step(1)
      if (event.key === 'ArrowLeft') void step(-1)
      if (event.key.toLowerCase() === 'b') void submitOrder('buy')
      if (event.key.toLowerCase() === 's') void submitOrder('sell')
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  async function refreshIndex() {
    const [sessionList, statList] = await Promise.all([getTrainingSessions(), getTrainingStats()])
    setSessions(sessionList)
    setStats(statList)
  }

  async function loadSession(
    id: number,
    options: { showLoading?: boolean; syncForm?: boolean } = {},
  ) {
    const showLoading = options.showLoading ?? true
    const syncForm = options.syncForm ?? true
    const scrollState = showLoading ? null : captureScrollState()
    userSelectedSession.current = true
    if (showLoading) setLoading(true)
    setError('')
    try {
      const [nextReplay, nextDetail, nextCurve, nextMetrics, nextAiReview, nextAttribution] =
        await Promise.all([
          getTrainingReplay(id, 'daily'),
          getTrainingSession(id),
          getTrainingEquityCurve(id),
          getTrainingTradeMetrics(id),
          getTrainingAIReview(id),
          getTrainingMarketAttribution(id),
        ])
      setActiveId(id)
      setReplay(nextReplay)
      setDetail(nextDetail)
      setEquityCurve(nextCurve)
      setTradeMetrics(nextMetrics)
      setAiReview(nextAiReview)
      setMarketAttribution(nextAttribution)
      if (syncForm) {
        setReviewNotes(nextDetail.review_notes)
        setSecurityCode(nextDetail.security_code)
        setTradeDate(nextDetail.trade_date)
        setMode(nextDetail.mode)
      }
      if (scrollState) restoreScrollState(scrollState)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      if (showLoading) setLoading(false)
    }
  }

  async function startTraining() {
    if (!tradeDate) return
    userSelectedSession.current = true
    setLoading(true)
    setError('')
    try {
      const created = await createTrainingSession({
        security_code: securityCode.trim(),
        trade_date: tradeDate,
        initial_cash: initialCash,
        mode,
        source_candidate_id: sourceCandidateId,
      })
      await refreshIndex()
      await loadSession(created.id)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  async function startCandidateBatch() {
    if (!tradeDate) return
    userSelectedSession.current = true
    setLoading(true)
    setError('')
    try {
      const result = await createTrainingSessionsFromCandidates({
        trade_date: tradeDate,
        strategy_type: batchStrategy || undefined,
        initial_cash: initialCash,
        mode,
      })
      await refreshIndex()
      if (result.created[0]) await loadSession(result.created[0].id)
      if (!result.created[0] && result.skipped[0]) setError(result.skipped[0].reason)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  async function step(count: number) {
    if (!activeId) return
    setError('')
    try {
      const nextReplay = await stepTrainingReplay(activeId, count, 'daily')
      const [nextDetail, nextCurve, nextMetrics, nextAiReview, nextAttribution] = await Promise.all([
        getTrainingSession(activeId),
        getTrainingEquityCurve(activeId),
        getTrainingTradeMetrics(activeId),
        getTrainingAIReview(activeId),
        getTrainingMarketAttribution(activeId),
      ])
      setReplay(nextReplay)
      setDetail(nextDetail)
      setEquityCurve(nextCurve)
      setTradeMetrics(nextMetrics)
      setAiReview(nextAiReview)
      setMarketAttribution(nextAttribution)
      setReviewNotes(nextDetail.review_notes)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function submitOrder(side: PaperOrderSide) {
    if (!activeId) return
    setError('')
    try {
      await placeTrainingOrder(activeId, { side, quantity, reason, period: 'daily' })
      await loadSession(activeId, { showLoading: false, syncForm: false })
      setReason('')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function saveJournal() {
    if (!activeId || !journal.trim()) return
    setError('')
    try {
      await addTrainingJournal(activeId, { entry_type: 'review', content: journal, tags: selectedTags })
      await loadSession(activeId, { showLoading: false, syncForm: false })
      setJournal('')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function finishSession() {
    if (!activeId) return
    setError('')
    try {
      await finishTrainingSession(activeId, { review_notes: reviewNotes, tags: selectedTags, discipline_score: disciplineScore })
      await loadSession(activeId, { showLoading: false, syncForm: false })
      await refreshIndex()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function writebackCandidate() {
    if (!activeId) return
    setError('')
    try {
      await writebackTrainingToCandidate(activeId)
      await loadSession(activeId, { showLoading: false, syncForm: false })
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  function toggleTag(tag: string) {
    setSelectedTags((current) => current.includes(tag) ? current.filter((item) => item !== tag) : [...current, tag])
  }

  function captureScrollState() {
    const panel = document.querySelector('.main-panel')
    return {
      panel,
      panelTop: panel?.scrollTop ?? 0,
      windowX: window.scrollX,
      windowY: window.scrollY,
    }
  }

  function restoreScrollState(state: ReturnType<typeof captureScrollState>) {
    requestAnimationFrame(() => {
      if (state.panel) state.panel.scrollTop = state.panelTop
      window.scrollTo(state.windowX, state.windowY)
      requestAnimationFrame(() => {
        if (state.panel) state.panel.scrollTop = state.panelTop
        window.scrollTo(state.windowX, state.windowY)
      })
    })
  }

  const current = replay?.current_bar
  const currentIndex = detail?.current_bar_index ?? 0
  const currentDate = current?.observed_at.slice(0, 10) ?? '-'
  const isTradeDay = detail ? currentDate === detail.trade_date : false
  const statusLine = detail
    ? `${detail.security_code} ${detail.security_name} · 训练日 ${detail.trade_date} · 当前 ${currentDate}`
    : '先创建或选择一条训练会话'
  const activeStat = stats.find((item) => item.session_id === activeId)
  const pnlClass = Number(replay?.floating_pnl ?? 0) >= 0 ? 'rise-text' : 'fall-text'

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">REPLAY TRAINING</p>
          <h2>交易训练</h2>
          <p>像行情软件一样回放：第一屏最后一根K线是训练日，点击下一天后逐日揭示未来走势。</p>
        </div>
        <div className="training-start redesigned">
          <input value={securityCode} onChange={(event) => setSecurityCode(event.target.value)} placeholder="代码" />
          <input type="date" value={tradeDate} onChange={(event) => setTradeDate(event.target.value)} />
          <select value={mode} onChange={(event) => setMode(event.target.value as TrainingMode)}>
            <option value="replay">普通回放</option>
            <option value="blind">盲练模式</option>
            <option value="live_paper">实时模拟</option>
          </select>
          <input type="number" value={initialCash} onChange={(event) => setInitialCash(Number(event.target.value))} />
          <button type="button" onClick={startTraining}>创建训练</button>
          <select value={batchStrategy} onChange={(event) => setBatchStrategy(event.target.value)}>
            <option value="">全部候选</option>
            <option value="first_board">首板策略</option>
            <option value="two_into_three">二进三</option>
            <option value="dragon_leader">龙头观察</option>
          </select>
          <button type="button" onClick={startCandidateBatch}>候选批量</button>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && !replay && <LoadingSpinner text="加载训练数据..." />}
      {loading && replay && <div className="training-refreshing">正在切换训练...</div>}

      <div className="training-layout pro">
        <aside className="training-side">
          <div className="section-title">
            <div>
              <span>训练会话</span>
              <strong>{sessions.length} 条</strong>
            </div>
            <span className="tag">样本</span>
          </div>
          <div className="training-session-list">
            {sessions.map((item) => (
              <button
                type="button"
                key={item.id}
                className={item.id === activeId ? 'active' : ''}
                onClick={() => loadSession(item.id)}
              >
                <strong>{item.security_code} {item.security_name}</strong>
                <span>{item.trade_date} · {item.mode} · {item.status}</span>
              </button>
            ))}
            {sessions.length === 0 && <p className="muted-copy">暂无训练会话</p>}
          </div>
        </aside>

        <main className="training-main">
          <section className="training-board kline-workbench">
            <div className="kline-header">
              <div>
                <p className="eyebrow">DAILY K-LINE</p>
                <h3>{detail ? `${detail.security_code} ${detail.security_name}` : '未选择标的'}</h3>
                <span>{statusLine}</span>
              </div>
              <div className="kline-price">
                <strong>{money(current?.close)}</strong>
                <span className={isTradeDay ? 'tag trade-day' : 'tag'}>
                  {isTradeDay ? '训练日' : currentDate > (detail?.trade_date ?? '') ? '未来回放' : '历史区间'}
                </span>
              </div>
            </div>

            <CandlestickChart bars={replay?.bars ?? []} currentIndex={currentIndex} />

            <div className="replay-strip">
              <button type="button" onClick={() => step(-1)} disabled={!activeId}>上一天</button>
              <button type="button" onClick={() => step(1)} disabled={!activeId}>下一天</button>
              <button type="button" onClick={() => step(5)} disabled={!activeId}>向后 5 天</button>
              <button type="button" onClick={() => step(20)} disabled={!activeId}>向后 20 天</button>
              <span>进度 {replay ? Math.round(replay.progress * 100) : 0}% · B买入 / S卖出 / 方向键回放</span>
            </div>
          </section>

          <section className="training-lower-grid">
            <div className="training-board">
              <div className="section-title">
                <div>
                  <span>逐日记录</span>
                  <strong>当前K线决策</strong>
                </div>
              </div>
              <div className="order-form">
                <label>下单数量<input type="number" value={quantity} onChange={(event) => setQuantity(Number(event.target.value))} /></label>
                <label>交易理由<input value={reason} onChange={(event) => setReason(event.target.value)} placeholder="例如：放量突破、回踩确认" /></label>
                <div>
                  <button type="button" onClick={() => submitOrder('buy')} disabled={!activeId}>买入</button>
                  <button type="button" onClick={() => submitOrder('sell')} disabled={!activeId}>卖出</button>
                </div>
              </div>
            </div>

            <div className="training-board">
              <div className="section-title">
                <div>
                  <span>复盘日志</span>
                  <strong>记录当日判断</strong>
                </div>
              </div>
              <div className="tag-row">
                {tags.map((tag) => (
                  <button type="button" key={tag} className={selectedTags.includes(tag) ? 'active' : ''} onClick={() => toggleTag(tag)}>
                    {tag}
                  </button>
                ))}
              </div>
              <textarea value={journal} onChange={(event) => setJournal(event.target.value)} placeholder="写下这一根K线你看到的信号、风险和执行计划" />
              <button type="button" onClick={saveJournal} disabled={!activeId || !journal.trim()}>保存日志</button>
            </div>
          </section>
        </main>

        <aside className="training-side">
          <div className="section-title">
            <div>
              <span>账户</span>
              <strong>{detail?.status ?? 'idle'}</strong>
            </div>
            <span className="tag">模拟</span>
          </div>
          <div className="account-list">
            <Metric label="现金" value={money(replay?.session.cash)} />
            <Metric label="持仓" value={`${replay?.session.position_qty ?? 0} 股`} />
            <Metric label="均价" value={money(replay?.session.avg_cost)} />
            <Metric label="市值" value={money(replay?.position_market_value)} />
            <Metric label="浮盈亏" value={money(replay?.floating_pnl)} className={pnlClass} />
            <Metric label="总权益" value={money(replay?.equity)} />
          </div>

          <SideCard title="成交记录" value={`${detail?.fills.length ?? 0} 笔`}>
            <div className="fill-list">
              {(detail?.fills ?? []).map((fill) => <FillRow key={fill.id} fill={fill} />)}
              {(detail?.fills ?? []).length === 0 && <p className="muted-copy">暂无成交</p>}
            </div>
          </SideCard>

          <SideCard title="权益曲线" value={`${equityCurve.length} 点`}>
            <EquitySparkline points={equityCurve} />
          </SideCard>

          <SideCard title="训练统计" value={activeStat ? percent(activeStat.total_return) : '-'}>
            <div className="stats-list">
              <div>
                <span>交易 {activeStat?.trade_count ?? 0} 笔 · 胜率 {percent(activeStat?.win_rate ?? 0)}</span>
                <strong className={Number(activeStat?.total_return ?? 0) >= 0 ? 'rise-text' : 'fall-text'}>{percent(activeStat?.total_return ?? 0)}</strong>
                <small>最大回撤 {percent(activeStat?.max_drawdown ?? 0)} · 盈亏比 {(activeStat?.profit_loss_ratio ?? 0).toFixed(2)}</small>
              </div>
            </div>
          </SideCard>

          <SideCard title="平仓指标" value={`${tradeMetrics.length} 组`}>
            <div className="trade-metric-list">
              {tradeMetrics.map((metric) => (
                <div key={`${metric.sell_fill_id}-${metric.opened_bar_index}`}>
                  <strong className={metric.pnl >= 0 ? 'rise-text' : 'fall-text'}>{money(metric.pnl)}</strong>
                  <span>{metric.quantity} 股 · 持有 {metric.holding_bars} 天 · R {metric.r_multiple.toFixed(2)}</span>
                  <small>{money(metric.entry_price)} → {money(metric.exit_price)} · {percent(metric.return_rate)}</small>
                </div>
              ))}
              {tradeMetrics.length === 0 && <p className="muted-copy">暂无已平仓交易</p>}
            </div>
          </SideCard>

          <SideCard title="结束复盘" value={`${disciplineScore} 分`}>
            <textarea value={reviewNotes} onChange={(event) => setReviewNotes(event.target.value)} placeholder="总结这次训练的执行问题和下一次规则" />
            <label className="score-input">纪律评分<input type="number" min={0} max={100} value={disciplineScore} onChange={(event) => setDisciplineScore(Number(event.target.value))} /></label>
            <button type="button" onClick={finishSession} disabled={!activeId || detail?.status !== 'active'}>结束训练</button>
            <button type="button" onClick={writebackCandidate} disabled={!activeId}>回写候选表现</button>
          </SideCard>

          <SideCard title="AI复盘" value={aiReview ? `${aiReview.execution_score} 分` : '-'}>
            {aiReview ? (
              <div className="ai-review">
                <p>{aiReview.summary}</p>
                <strong>下一轮计划</strong>
                <ul>{aiReview.next_plan.map((item) => <li key={item}>{item}</li>)}</ul>
              </div>
            ) : <p className="muted-copy">选择训练后生成</p>}
          </SideCard>

          <SideCard title="市场归因" value={marketAttribution?.market_emotion ?? '-'}>
            <div className="ai-review">
              <p>{marketAttribution?.summary ?? '暂无市场归因'}</p>
            </div>
          </SideCard>
        </aside>
      </div>
    </div>
  )
}

function CandlestickChart({ bars, currentIndex }: { bars: Bar[]; currentIndex: number }) {
  const visible = bars.slice(-90)
  if (visible.length === 0) {
    return <div className="kline-empty">创建或选择训练后显示日K线</div>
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
  const currentVisibleIndex = visible.length - 1

  return (
    <div className="kline-chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="训练K线图">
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
              {index === currentVisibleIndex && (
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
        <span>当前K：{currentIndex + 1}</span>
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

function SideCard({ title, value, children }: { title: string; value: string; children: ReactNode }) {
  return (
    <div className="training-board compact">
      <div className="section-title">
        <div>
          <span>{title}</span>
          <strong>{value}</strong>
        </div>
      </div>
      {children}
    </div>
  )
}

function Metric({ label, value, className = '' }: { label: string; value: string; className?: string }) {
  return (
    <div>
      <span>{label}</span>
      <strong className={className}>{value}</strong>
    </div>
  )
}

function FillRow({ fill }: { fill: PaperFill }) {
  return (
    <div>
      <span className={fill.side === 'buy' ? 'rise-text' : 'fall-text'}>{fill.side === 'buy' ? '买入' : '卖出'}</span>
      <strong>{fill.quantity} 股 @ {money(fill.price)}</strong>
      <small>费用 {money(fill.fee)} · PnL {money(fill.pnl)}</small>
    </div>
  )
}

function EquitySparkline({ points }: { points: EquityCurvePoint[] }) {
  if (points.length === 0) return <p className="muted-copy">暂无权益曲线</p>
  const values = points.map((point) => Number(point.equity))
  const min = Math.min(...values)
  const max = Math.max(...values)
  const range = max - min || 1
  return (
    <div className="equity-sparkline">
      {points.map((point) => (
        <i
          key={point.bar_index}
          style={{ height: `${18 + ((Number(point.equity) - min) / range) * 66}px` }}
          title={`${point.observed_at.slice(0, 10)} ${money(point.equity)}`}
        />
      ))}
    </div>
  )
}

function money(value: number | string | null | undefined) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '-'
  return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function percent(value: number) {
  return `${(value * 100).toFixed(2)}%`
}
