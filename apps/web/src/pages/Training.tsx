import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  addTrainingJournal,
  createTrainingSession,
  deleteAllTrainingSessions,
  deleteTrainingSession,
  finishTrainingSession,
  getReviewDates,
  getSecurities,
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
  Security,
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

const sessionPageSize = 10

export function Training() {
  const [searchParams] = useSearchParams()
  const autoStarted = useRef(false)
  const userSelectedSession = useRef(false)
  const [sessions, setSessions] = useState<TrainingSession[]>([])
  const [securities, setSecurities] = useState<Security[]>([])
  const [stats, setStats] = useState<TrainingStats[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [detail, setDetail] = useState<TrainingSessionDetail | null>(null)
  const [replay, setReplay] = useState<TrainingReplay | null>(null)
  const [equityCurve, setEquityCurve] = useState<EquityCurvePoint[]>([])
  const [tradeMetrics, setTradeMetrics] = useState<TradeMetric[]>([])
  const [aiReview, setAiReview] = useState<TrainingAIReview | null>(null)
  const [aiReviewLoading, setAiReviewLoading] = useState(false)
  const [marketAttribution, setMarketAttribution] = useState<TrainingMarketAttribution | null>(null)
  const [securityCode, setSecurityCode] = useState(searchParams.get('code') ?? '002022')
  const [tradeDate, setTradeDate] = useState(searchParams.get('date') ?? '')
  const [mode, setMode] = useState<TrainingMode>('replay')
  const [initialCash, setInitialCash] = useState(100000)
  const [quantity, setQuantity] = useState(1000)
  const [reason, setReason] = useState('')
  const [journal, setJournal] = useState('')
  const [reviewNotes, setReviewNotes] = useState('')
  const [selectedTags, setSelectedTags] = useState<string[]>(['纪律执行'])
  const [disciplineScore, setDisciplineScore] = useState(80)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [sessionPage, setSessionPage] = useState(1)

  const sourceCandidateId = useMemo(() => {
    const value = Number(searchParams.get('candidate'))
    return Number.isInteger(value) && value > 0 ? value : null
  }, [searchParams])

  useEffect(() => {
    async function init() {
      setError('')
      try {
        const [reviewDates, sessionList, statList, securityList] = await Promise.all([
          getReviewDates(1),
          getTrainingSessions(),
          getTrainingStats(),
          getSecurities(),
        ])
        if (!tradeDate) setTradeDate(reviewDates[0]?.trade_date ?? '2026-07-24')
        setSecurities(securityList)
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
      if (event.key.toLowerCase() === 'b') void submitQuickOrder('buy', 1)
      if (event.key.toLowerCase() === 's') void submitQuickOrder('sell', 1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  async function refreshIndex() {
    const [sessionList, statList] = await Promise.all([getTrainingSessions(), getTrainingStats()])
    setSessions(sessionList)
    setStats(statList)
    setSessionPage((current) => clampPage(current, sessionList.length))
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
      const [nextReplay, nextDetail, nextCurve, nextMetrics, nextAttribution] =
        await Promise.all([
          getTrainingReplay(id, 'daily'),
          getTrainingSession(id),
          getTrainingEquityCurve(id),
          getTrainingTradeMetrics(id),
          getTrainingMarketAttribution(id),
        ])
      setActiveId(id)
      setReplay(nextReplay)
      setDetail(nextDetail)
      setEquityCurve(nextCurve)
      setTradeMetrics(nextMetrics)
      setAiReview(null)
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

  async function deleteSession(sessionId: number) {
    const target = sessions.find((item) => item.id === sessionId)
    const ok = window.confirm(
      `确认删除训练会话「${target ? sessionTitle(target) : sessionId}」？相关成交、日志和复盘记录会一起删除。`,
    )
    if (!ok) return
    setError('')
    try {
      await deleteTrainingSession(sessionId)
      const nextSessions = await getTrainingSessions()
      const nextStats = await getTrainingStats()
      setSessions(nextSessions)
      setStats(nextStats)
      setSessionPage((current) => clampPage(current, nextSessions.length))
      if (activeId === sessionId) {
        const next = nextSessions.find((item) => item.id !== sessionId) ?? nextSessions[0]
        if (next) {
          await loadSession(next.id)
        } else {
          setActiveId(null)
          setDetail(null)
          setReplay(null)
          setEquityCurve([])
          setTradeMetrics([])
          setAiReview(null)
          setMarketAttribution(null)
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function deleteAllSessions() {
    if (sessions.length === 0) return
    const ok = window.confirm('确认删除全部训练会话？相关成交、日志和复盘记录会一起删除。')
    if (!ok) return
    setError('')
    try {
      await deleteAllTrainingSessions()
      setSessions([])
      setStats([])
      setSessionPage(1)
      setActiveId(null)
      setDetail(null)
      setReplay(null)
      setEquityCurve([])
      setTradeMetrics([])
      setAiReview(null)
      setMarketAttribution(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function startTraining() {
    if (!tradeDate) return
    if (mode !== 'blind' && !securityCode.trim()) {
      setError('普通回放和实时模拟需要填写股票代码；盲练模式可以留空自动抽样。')
      return
    }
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
      setSessionPage(1)
      await loadSession(created.id)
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
      const [nextDetail, nextCurve, nextMetrics, nextAttribution] = await Promise.all([
        getTrainingSession(activeId),
        getTrainingEquityCurve(activeId),
        getTrainingTradeMetrics(activeId),
        getTrainingMarketAttribution(activeId),
      ])
      setReplay(nextReplay)
      setDetail(nextDetail)
      setEquityCurve(nextCurve)
      setTradeMetrics(nextMetrics)
      setAiReview(null)
      setMarketAttribution(nextAttribution)
      setReviewNotes(nextDetail.review_notes)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function submitQuickOrder(side: PaperOrderSide, ratio: number) {
    if (!activeId || !replay?.current_bar) return
    const price = Number(replay.current_bar.close)
    if (!Number.isFinite(price) || price <= 0) {
      setError('当前K线价格不可用，无法快捷下单。')
      return
    }
    const nextQuantity = side === 'buy'
      ? lotQuantity((Number(replay.session.cash) * ratio) / (price * 1.0003))
      : lotQuantity((replay.session.position_qty ?? 0) * ratio)
    if (nextQuantity <= 0) {
      setError(side === 'buy' ? '可用现金不足以买入一手。' : '当前没有可卖出的持仓。')
      return
    }
    setQuantity(nextQuantity)
    const quickReason = reason.trim()
      || (side === 'buy' ? `${ratio >= 1 ? '全仓' : '半仓'}买入` : `${ratio >= 1 ? '全部' : '半仓'}卖出`)
    setError('')
    try {
      await placeTrainingOrder(activeId, {
        side,
        quantity: nextQuantity,
        reason: quickReason,
        period: 'daily',
      })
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

  async function runAIReview() {
    if (!activeId) return
    setError('')
    setAiReviewLoading(true)
    try {
      setAiReview(await getTrainingAIReview(activeId))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setAiReviewLoading(false)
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
    ? `${sessionTitle(detail)} · 训练日 ${detail.trade_date} · 当前 ${currentDate}`
    : '先创建或选择一条训练会话'
  const activeStat = stats.find((item) => item.session_id === activeId)
  const pnlClass = Number(replay?.floating_pnl ?? 0) >= 0 ? 'rise-text' : 'fall-text'
  const realtimeEquity = Number(replay?.equity ?? 0)
  const realtimeInitialCash = Number(replay?.session.initial_cash ?? detail?.initial_cash ?? initialCash)
  const realtimeTotalReturn = replay ? realtimeEquity - realtimeInitialCash : 0
  const realtimeReturnRate = realtimeInitialCash > 0 ? realtimeTotalReturn / realtimeInitialCash : 0
  const realtimeReturnClass = realtimeTotalReturn >= 0 ? 'rise-text' : 'fall-text'
  const totalSessionPages = Math.max(1, Math.ceil(sessions.length / sessionPageSize))
  const visibleSessions = sessions.slice(
    (sessionPage - 1) * sessionPageSize,
    sessionPage * sessionPageSize,
  )

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">REPLAY TRAINING</p>
          <h2>交易训练</h2>
          <p>像行情软件一样回放：第一屏最后一根K线是训练日，点击下一天后逐日揭示未来走势。</p>
        </div>
        <div className="training-start redesigned">
          <select value={securityCode} onChange={(event) => setSecurityCode(event.target.value)}>
            <option value="">盲练自动抽样</option>
            {securityCode && !securities.some((security) => security.code === securityCode) && (
              <option value={securityCode}>{securityCode}</option>
            )}
            {securities.map((security) => (
              <option key={security.code} value={security.code}>
                {security.code} {security.name}
              </option>
            ))}
          </select>
          <input type="date" value={tradeDate} onChange={(event) => setTradeDate(event.target.value)} />
          <select value={mode} onChange={(event) => setMode(event.target.value as TrainingMode)}>
            <option value="replay">普通回放</option>
            <option value="blind">盲练模式</option>
            <option value="live_paper">实时模拟</option>
          </select>
          <input type="number" value={initialCash} onChange={(event) => setInitialCash(Number(event.target.value))} />
          <button type="button" onClick={startTraining}>创建训练</button>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && !replay && <LoadingSpinner text="加载训练数据..." />}
      {loading && replay && <div className="training-refreshing">正在切换训练...</div>}

      <div className="training-layout pro">
        <main className="training-main">
          <section className="training-board kline-workbench">
            <div className="kline-header">
              <div>
                <p className="eyebrow">DAILY K-LINE</p>
                <h3>{detail ? sessionTitle(detail) : '未选择标的'}</h3>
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
          </section>

          <section className="training-lower-grid">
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

        <aside className="training-side training-action-side">
          <div className="section-title">
            <div>
              <span>交易操作</span>
              <strong>{detail?.status ?? 'idle'}</strong>
            </div>
            <span className="tag">回放</span>
          </div>
          <div className="training-return-summary">
            <div>
              <span>实时总收益</span>
              <strong className={realtimeReturnClass}>{money(realtimeTotalReturn)}</strong>
            </div>
            <div>
              <span>收益率</span>
              <strong className={realtimeReturnClass}>{percent(realtimeReturnRate)}</strong>
            </div>
          </div>
          <div className="replay-strip vertical">
            <button type="button" onClick={() => step(-1)} disabled={!activeId}>上一天</button>
            <button type="button" onClick={() => step(1)} disabled={!activeId}>下一天</button>
            <span>进度 {replay ? Math.round(replay.progress * 100) : 0}%</span>
          </div>
          <div className="order-form action-order-form">
            <label>下单数量<input type="number" value={quantity} onChange={(event) => setQuantity(Number(event.target.value))} /></label>
            <label>交易理由<input value={reason} onChange={(event) => setReason(event.target.value)} placeholder="例如：放量突破、回踩确认" /></label>
            <div className="quick-order-row">
              <button type="button" onClick={() => void submitQuickOrder('buy', 1)} disabled={!activeId}>全部买入</button>
              <button type="button" onClick={() => void submitQuickOrder('sell', 1)} disabled={!activeId}>全部卖出</button>
            </div>
          </div>
        </aside>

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
            <button
              type="button"
              onClick={() => void runAIReview()}
              disabled={!activeId || detail?.status !== 'finished' || aiReviewLoading}
            >
              {aiReviewLoading ? '分析中...' : 'AI分析'}
            </button>
            {aiReview ? (
              <div className="ai-review">
                <p>{aiReview.summary}</p>
                <strong>问题归因</strong>
                <ul>{aiReview.repeated_errors.map((item) => <li key={item}>{item}</li>)}</ul>
                <strong>下一轮计划</strong>
                <ul>{aiReview.next_plan.map((item) => <li key={item}>{item}</li>)}</ul>
              </div>
            ) : <p className="muted-copy">训练结束后点击 AI分析 生成整段复盘</p>}
          </SideCard>

          <SideCard title="市场归因" value={marketAttribution?.market_emotion ?? '-'}>
            <div className="ai-review">
              <p>{marketAttribution?.summary ?? '暂无市场归因'}</p>
            </div>
          </SideCard>
        </aside>
      </div>

      <section className="training-board training-session-panel">
        <div className="section-title">
          <div>
            <span>训练会话</span>
            <strong>{sessions.length} 条</strong>
          </div>
          <button
            className="training-delete-all"
            type="button"
            onClick={() => void deleteAllSessions()}
            disabled={sessions.length === 0}
          >
            删除全部
          </button>
        </div>
        <div className="training-session-list">
          {visibleSessions.map((item) => (
            <div
              key={item.id}
              className={item.id === activeId ? 'active' : ''}
            >
              <button type="button" onClick={() => loadSession(item.id)}>
                <strong>{sessionTitle(item)}</strong>
                <span>{item.trade_date} · {item.mode} · {item.status}</span>
              </button>
              <button
                className="training-session-delete"
                type="button"
                onClick={() => void deleteSession(item.id)}
                aria-label={`删除 ${sessionTitle(item)} 训练会话`}
              >
                ×
              </button>
            </div>
          ))}
          {sessions.length === 0 && <p className="muted-copy">暂无训练会话</p>}
        </div>
        {sessions.length > sessionPageSize && (
          <div className="training-session-pagination">
            <button
              type="button"
              onClick={() => setSessionPage((page) => Math.max(1, page - 1))}
              disabled={sessionPage <= 1}
            >
              上一页
            </button>
            <span>{sessionPage}/{totalSessionPages}</span>
            <button
              type="button"
              onClick={() => setSessionPage((page) => Math.min(totalSessionPages, page + 1))}
              disabled={sessionPage >= totalSessionPages}
            >
              下一页
            </button>
          </div>
        )}
      </section>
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
  const ma20 = movingAverage(visible, 20)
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
        <text x="92" y="16" className="price-label ma20-label">MA20</text>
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

function sessionTitle(session: Pick<TrainingSession, 'mode' | 'security_code' | 'security_name'>) {
  return session.mode === 'blind' ? '盲练标的' : `${session.security_code} ${session.security_name}`
}

function clampPage(page: number, totalItems: number) {
  return Math.max(1, Math.min(page, Math.max(1, Math.ceil(totalItems / sessionPageSize))))
}

function percent(value: number) {
  return `${(value * 100).toFixed(2)}%`
}

function lotQuantity(value: number) {
  if (!Number.isFinite(value) || value <= 0) return 0
  return Math.floor(value / 100) * 100
}
