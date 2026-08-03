import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  addComprehensiveTrainingJournal,
  createComprehensiveTrainingSession,
  createDataDownloadTask,
  finishComprehensiveTrainingSession,
  getComprehensiveTrainingAIReview,
  getComprehensiveTrainingSession,
  getComprehensiveTrainingSessions,
  getReviewDates,
  getSecurityBars,
  placeComprehensiveTrainingOrder,
  searchComprehensiveStocks,
  stepComprehensiveTrainingSession,
} from '../api/client'
import type {
  Bar,
  ComprehensiveSector,
  ComprehensiveStock,
  ComprehensiveTrainingAIReview,
  ComprehensiveTrainingDetail,
  ComprehensiveTrainingMode,
  ComprehensiveTrainingSession,
  ReviewDate,
} from '../api/types'
import { EmotionBadge, ErrorBox, LoadingSpinner, MetricCard } from '../components/EmotionBadge'

const DEFAULT_CASH = 100000

const TRAINING_MODES: Array<{ value: ComprehensiveTrainingMode; label: string }> = [
  { value: 'dragon', label: '龙头接力' },
  { value: 'sector_main', label: '板块主升' },
  { value: 'old_duck_head', label: '老鸭头' },
  { value: 'two_to_three', label: '二进三' },
  { value: 'first_board', label: '首板试错' },
]

const MODE_RULES: Record<ComprehensiveTrainingMode, string[]> = {
  dragon: ['市场情绪不能处于冰点', '个股在涨停天梯或板块前排', '买入前写清次日不及预期处理'],
  sector_main: ['板块强度排名靠前', '板块内有多只股票联动', '优先选择成交额和涨幅都靠前的个股'],
  old_duck_head: ['日K均线呈多头修复', '回踩后重新放量转强', '止损位必须写清楚'],
  two_to_three: ['二板股有板块支撑', '市场高度有继续打开空间', '不参与无辨识度跟风'],
  first_board: ['首板原因清晰', '板块不是孤立脉冲', '仓位按试错处理'],
}

export function ComprehensiveTraining() {
  const [reviewDates, setReviewDates] = useState<ReviewDate[]>([])
  const [sessions, setSessions] = useState<ComprehensiveTrainingSession[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [detail, setDetail] = useState<ComprehensiveTrainingDetail | null>(null)
  const [selected, setSelected] = useState<ComprehensiveStock | null>(null)
  const [selectedSector, setSelectedSector] = useState<ComprehensiveSector | null>(null)
  const [selectedBars, setSelectedBars] = useState<Bar[]>([])
  const [query, setQuery] = useState('')
  const [searchResults, setSearchResults] = useState<ComprehensiveStock[]>([])
  const [startDate, setStartDate] = useState('')
  const [initialCash, setInitialCash] = useState(DEFAULT_CASH)
  const [mode, setMode] = useState<ComprehensiveTrainingMode>('dragon')
  const [quantity, setQuantity] = useState(1000)
  const [riskPercent, setRiskPercent] = useState(1)
  const [stopPrice, setStopPrice] = useState('')
  const [reason, setReason] = useState('')
  const [plan, setPlan] = useState('')
  const [risk, setRisk] = useState('')
  const [journal, setJournal] = useState('')
  const [finishNotes, setFinishNotes] = useState('')
  const [aiReview, setAiReview] = useState<ComprehensiveTrainingAIReview | null>(null)
  const [isPlaying, setIsPlaying] = useState(false)
  const [replaySpeedMs, setReplaySpeedMs] = useState(1200)
  const [loading, setLoading] = useState(false)
  const [chartLoading, setChartLoading] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    void init()
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!isPlaying || !activeId || detail?.session.status !== 'active') return undefined
    const timer = window.setInterval(() => {
      if (!loading) void stepDate(1)
    }, replaySpeedMs)
    return () => window.clearInterval(timer)
  // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId, detail?.session.status, isPlaying, loading, replaySpeedMs])

  async function init() {
    setLoading(true)
    setError('')
    try {
      const [dates, list] = await Promise.all([
        getReviewDates(260),
        getComprehensiveTrainingSessions(),
      ])
      setReviewDates(dates)
      setStartDate((current) => current || dates[0]?.trade_date || new Date().toISOString().slice(0, 10))
      setSessions(list)
      if (list[0]) {
        await loadSession(list[0].id, list)
      } else if (dates[0]?.trade_date) {
        setInitialCash(DEFAULT_CASH)
      }
    } catch (err) {
      setError(readError(err))
    } finally {
      setLoading(false)
    }
  }

  async function loadSession(id: number, nextSessions = sessions) {
    setLoading(true)
    setError('')
    setAiReview(null)
    try {
      const data = await getComprehensiveTrainingSession(id)
      applyDetail(data)
      setActiveId(id)
      if (!nextSessions.some((item) => item.id === id)) {
        setSessions(await getComprehensiveTrainingSessions())
      }
    } catch (err) {
      setError(readError(err))
    } finally {
      setLoading(false)
    }
  }

  function applyDetail(data: ComprehensiveTrainingDetail) {
    setDetail(data)
    const sectors = [...data.context.sector_ladder].sort((a, b) => b.strength_score - a.strength_score)
    setSelectedSector((current) => (
      sectors.find((item) => item.sector_code === current?.sector_code) ?? sectors[0] ?? null
    ))
    const pool = data.context.stock_pool.slice(0, 200)
    setSearchResults(pool)
    const nextSelected = selected
      ? pool.find((item) => item.security_code === selected.security_code) ?? selected
      : pool[0]
    if (nextSelected) {
      void selectStock(nextSelected, data.can_see_trade_date)
    } else {
      setSelected(null)
      setSelectedBars([])
    }
  }

  async function createSession() {
    const selectedStartDate = startDate || reviewDates[0]?.trade_date || new Date().toISOString().slice(0, 10)
    setLoading(true)
    setError('')
    try {
      const data = await createComprehensiveTrainingSession({
        start_date: selectedStartDate,
        initial_cash: Math.max(0, Number(initialCash) || DEFAULT_CASH),
        mode,
        name: `${selectedStartDate} ${modeLabel(mode)}`,
      })
      setSessions(await getComprehensiveTrainingSessions())
      setActiveId(data.session.id)
      applyDetail(data)
    } catch (err) {
      setError(readError(err))
    } finally {
      setLoading(false)
    }
  }

  async function stepDate(step: number) {
    if (!activeId) return
    if (step < 0 && !canStepBack) {
      setError('已有成交记录，不能回退到最早成交日之前。')
      return
    }
    setLoading(true)
    setError('')
    setAiReview(null)
    try {
      const data = await stepComprehensiveTrainingSession(activeId, step)
      if (data.session.current_date === detail?.session.current_date && step > 0) {
        setIsPlaying(false)
      }
      applyDetail(data)
      setSessions(await getComprehensiveTrainingSessions())
    } catch (err) {
      setError(readError(err))
    } finally {
      setLoading(false)
    }
  }

  async function selectStock(stock: ComprehensiveStock, endDate = detail?.can_see_trade_date) {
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
    } catch (err) {
      setSelectedBars([])
      setError(readError(err))
    } finally {
      setChartLoading(false)
    }
  }

  async function searchStocks(value = query) {
    if (!detail?.can_see_trade_date) return
    setError('')
    try {
      const data = await searchComprehensiveStocks(detail.can_see_trade_date, value, 500)
      setSearchResults(data)
      if (data[0]) await selectStock(data[0], detail.can_see_trade_date)
    } catch (err) {
      setError(readError(err))
    }
  }

  async function place(side: 'buy' | 'sell', overrideQuantity = quantity, overrideReason = reason, overridePlan = plan, overrideRisk = risk) {
    if (!activeId || !selected || overrideQuantity <= 0) return
    const validation = validateOrder(side, {
      quantity: overrideQuantity,
      reason: overrideReason,
      plan: overridePlan,
      risk: overrideRisk,
      selectedPositionQty: selectedPosition?.quantity ?? 0,
      selected,
      detail,
      suggestedQuantity,
    })
    if (validation) {
      setError(validation)
      return
    }
    setLoading(true)
    setError('')
    try {
      const data = await placeComprehensiveTrainingOrder(activeId, {
        side,
        security_code: selected.security_code,
        quantity: overrideQuantity,
        reason: overrideReason,
        plan: overridePlan,
        risk: overrideRisk,
      })
      setReason('')
      setPlan('')
      setRisk('')
      applyDetail(data)
      setSessions(await getComprehensiveTrainingSessions())
    } catch (err) {
      setError(readError(err))
    } finally {
      setLoading(false)
    }
  }

  async function quickPlace(side: 'buy' | 'sell') {
    if (!detail || !selected) return
    const price = Number(selected.close)
    if (!Number.isFinite(price) || price <= 0) {
      setError('当前股票价格不可用，无法快捷下单。')
      return
    }
    const nextQuantity = side === 'buy'
      ? lotQuantity(Number(detail.session.cash) / (price * 1.0003))
      : lotQuantity(selectedPosition?.quantity ?? 0)
    if (nextQuantity <= 0) {
      setError(side === 'buy' ? '可用现金不足以买入一手。' : '当前选中股票没有可卖持仓。')
      return
    }
    setQuantity(nextQuantity)
    await place(
      side,
      nextQuantity,
      reason.trim() || (side === 'buy' ? '综合训练全部买入' : '综合训练全部卖出'),
      plan.trim() || '按次日强弱执行去留，弱于预期则降低仓位或退出。',
      risk.trim() || '跌破关键均线、板块转弱或不及预期时卖出。',
    )
  }

  async function saveJournal() {
    if (!activeId || !journal.trim()) return
    setLoading(true)
    setError('')
    try {
      const data = await addComprehensiveTrainingJournal(activeId, {
        entry_type: 'review',
        content: journal,
        tags: [],
      })
      setJournal('')
      applyDetail(data)
    } catch (err) {
      setError(readError(err))
    } finally {
      setLoading(false)
    }
  }

  async function finishSession() {
    if (!activeId) return
    setLoading(true)
    setError('')
    try {
      const data = await finishComprehensiveTrainingSession(activeId, {
        review_notes: finishNotes,
        tags: [modeLabel(dataMode(detail))],
        discipline_score: null,
      })
      applyDetail(data)
      setSessions(await getComprehensiveTrainingSessions())
    } catch (err) {
      setError(readError(err))
    } finally {
      setLoading(false)
    }
  }

  async function loadAIReview() {
    if (!activeId) return
    setLoading(true)
    setError('')
    try {
      setAiReview(await getComprehensiveTrainingAIReview(activeId))
    } catch (err) {
      setError(readError(err))
    } finally {
      setLoading(false)
    }
  }

  async function downloadYearData() {
    setDownloading(true)
    setError('')
    try {
      await createDataDownloadTask({
        name: '综合训练最近一年全A数据',
        provider_name: 'tushare',
        data_kind: 'all',
        period: 'daily',
        recent_year: true,
        codes: [],
        incremental: true,
        resume_enabled: true,
      })
      setError('已创建下载任务，请到数据下载页查看进度和日志。')
    } catch (err) {
      setError(readError(err))
    } finally {
      setDownloading(false)
    }
  }

  const context = detail?.context
  const review = context?.review
  const sectorPool = useMemo(
    () => [...(context?.sector_ladder ?? [])].sort((a, b) => b.strength_score - a.strength_score),
    [context],
  )
  const sectorStocks = useMemo(
    () => [...(selectedSector?.stocks ?? [])].sort((a, b) => b.change_pct - a.change_pct),
    [selectedSector],
  )
  const selectedPosition = detail?.positions.find((item) => item.security_code === selected?.security_code)
  const sessionDate = detail?.session.current_date ?? reviewDates[0]?.trade_date ?? '-'
  const visibleDate = detail?.can_see_trade_date ?? '-'
  const selectedMode = detail?.session.mode ?? mode
  const modeRules = MODE_RULES[selectedMode]
  const sortedTrainingDates = useMemo(
    () => reviewDates.map((item) => item.trade_date).sort((a, b) => a.localeCompare(b)),
    [reviewDates],
  )
  const progressIndex = Math.max(0, sortedTrainingDates.findIndex((item) => item === sessionDate))
  const progressTotal = Math.max(1, sortedTrainingDates.length - 1)
  const replayProgress = Math.min(100, Math.max(0, (progressIndex / progressTotal) * 100))
  const suggestedQuantity = calcSuggestedQuantity(detail?.equity, selected?.close, stopPrice, riskPercent)
  const checklist = buildChecklist({
    selected,
    selectedSector,
    reason,
    plan,
    risk,
    quantity,
    suggestedQuantity,
  })
  const trainingScore = calcTrainingScore(detail)
  const report = calcSessionReport(detail)
  const earliestOrderDate = earliestTradeDate(detail)
  const canStepBack = detail?.session.status === 'active'
    && (!earliestOrderDate || sessionDate > earliestOrderDate)
  const exposureRate = detail?.equity ? Number(detail.market_value) / Number(detail.equity) : 0
  const selectedNotional = selected ? Number(selected.close) * quantity : 0
  const orderCashUsage = detail?.equity ? selectedNotional / Number(detail.equity) : 0
  const accountPnl = detail ? Number(detail.equity) - Number(detail.session.initial_cash) : 0
  const accountPnlClass = accountPnl >= 0 ? 'rise-text' : 'fall-text'
  const selectedPositionPnlClass = Number(selectedPosition?.floating_pnl ?? 0) >= 0 ? 'rise-text' : 'fall-text'

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">COMPREHENSIVE TRAINING</p>
          <h2>综合训练</h2>
          <p>只看训练日前一交易日的信息做决策；买入和卖出统一按当前训练日收盘价成交，所有记录保存到数据库。</p>
        </div>
        <div className="comprehensive-toolbar">
          <select value={activeId ?? ''} onChange={(event) => void loadSession(Number(event.target.value))}>
            <option value="" disabled>选择训练</option>
            {sessions.map((item) => (
              <option key={item.id} value={item.id}>{item.name} · {item.current_date}</option>
            ))}
          </select>
          <select value={mode} onChange={(event) => setMode(event.target.value as ComprehensiveTrainingMode)}>
            {TRAINING_MODES.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
          <input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
          <input type="number" value={initialCash} onChange={(event) => setInitialCash(Number(event.target.value))} />
          <button type="button" onClick={createSession}>新建训练</button>
          <Link className="table-action" to="/downloads">数据下载</Link>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载综合训练..." />}

      {context && !context.has_full_year_data && (
        <section className="training-data-warning">
          <div>
            <strong>最近一年全A数据不完整</strong>
            <span>当前覆盖 {context.coverage_days} 个交易日，训练需要日线、涨停、板块数据。数据后续补齐后，本页面会自动使用真实数据。</span>
          </div>
          <button type="button" onClick={downloadYearData} disabled={downloading}>
            {downloading ? '正在创建任务...' : '下载最近一年全A数据'}
          </button>
        </section>
      )}

      {!detail && !loading && (
        <section className="training-board">
          <div className="section-title">
            <div>
              <span>开始训练</span>
              <strong>先创建一个综合训练会话</strong>
            </div>
          </div>
          <p className="muted-copy">创建后会固定起始资金、训练模式和起始日期，后续买卖、日志、复盘都会持久化。</p>
        </section>
      )}

      {detail && context && (
        <div className="comprehensive-layout">
          <main className="comprehensive-main">
            <section className="metric-grid">
              <MetricCard label="训练日" value={sessionDate} sub={`可见信息：${visibleDate}`} />
              <MetricCard label="账户权益" value={money(detail.equity)} sub={`现金 ${money(detail.session.cash)}`} />
              <MetricCard label="收益 / 回撤" value={`${percent(detail.total_return)} / ${percent(detail.max_drawdown)}`} />
              <MetricCard label="训练质量" value={`${trainingScore}分`} sub={`${percent(detail.win_rate)} / ${detail.trade_count}笔`} />
            </section>

            <section className="training-board capital-panel">
              <div className="section-title">
                <div>
                  <span>资金池与日期推进</span>
                  <strong>{modeLabel(detail.session.mode)} · {detail.session.status}</strong>
                </div>
              </div>
              <div className="capital-grid">
                <div><span>起始资金</span><strong>{money(detail.session.initial_cash)}</strong></div>
                <div><span>可用现金</span><strong>{money(detail.session.cash)}</strong></div>
                <div><span>持仓市值</span><strong>{money(detail.market_value)}</strong></div>
                <button type="button" onClick={() => void stepDate(-1)} disabled={!canStepBack}>上一天</button>
                <button type="button" onClick={() => void stepDate(1)} disabled={detail.session.status !== 'active'}>下一天</button>
              </div>
              <div className="replay-control">
                <button type="button" onClick={() => setIsPlaying((value) => !value)} disabled={detail.session.status !== 'active'}>
                  {isPlaying ? '暂停' : '播放'}
                </button>
                <select value={replaySpeedMs} onChange={(event) => setReplaySpeedMs(Number(event.target.value))}>
                  <option value={1800}>慢速</option>
                  <option value={1200}>标准</option>
                  <option value={650}>快速</option>
                </select>
                <div className="training-progress">
                  <i style={{ width: `${replayProgress}%` }} />
                </div>
                <span>{progressIndex + 1} / {sortedTrainingDates.length || 1}</span>
              </div>
            </section>

            <section className="training-board selected-stock-chart comprehensive-kline-workbench">
              <div className="section-title">
                <div>
                  <span>日K线</span>
                  <strong>{selected ? `${selected.security_name} ${selected.security_code}` : '未选择'}</strong>
                </div>
                <span className="tag">红涨绿跌 · MA5 / MA10 / MA20</span>
              </div>
              {chartLoading
                ? <LoadingSpinner text="加载K线..." />
                : <CandlestickChart bars={selectedBars} hasSelection={Boolean(selected)} />}
            </section>

            <section className="training-board comprehensive-card">
              <div className="section-title">
                <div>
                  <span>模式手册与交易前清单</span>
                  <strong>{modeLabel(selectedMode)}</strong>
                </div>
              </div>
              <div className="training-playbook">
                <div>
                  {modeRules.map((item) => (
                    <span key={item}>{item}</span>
                  ))}
                </div>
                <div>
                  {checklist.map((item) => (
                    <span key={item.label} className={item.done ? 'done' : ''}>
                      <b>{item.done ? '✓' : '!'}</b>{item.label}
                    </span>
                  ))}
                </div>
              </div>
            </section>

            <section className="training-board comprehensive-card">
              <div className="section-title">
                <div>
                  <span>会话报告摘要</span>
                  <strong>{report.executionLabel}</strong>
                </div>
              </div>
              <div className="training-report-grid">
                <div><span>净收益</span><strong>{money(report.pnl)}</strong></div>
                <div><span>最大回撤</span><strong>{percent(detail.max_drawdown)}</strong></div>
                <div><span>日志覆盖</span><strong>{report.journalCoverage}</strong></div>
                <div><span>风险敞口</span><strong>{percent(exposureRate)}</strong></div>
              </div>
              <div className="training-diagnostics">
                {report.warnings.map((item) => <span key={item}>{item}</span>)}
                {report.warnings.length === 0 && <span className="done">当前没有明显训练记录缺口</span>}
              </div>
            </section>

            {review && (
              <section className="training-board comprehensive-card">
                <div className="section-title">
                  <div>
                    <span>前一日大盘与综合信息</span>
                    <strong>{context.previous_trade_date}</strong>
                  </div>
                  <EmotionBadge emotion={review.emotion} />
                </div>
                <div className="market-brief">
                  <span>涨停 {review.snapshot?.limit_up_count ?? review.limit_events.length}</span>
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
                    <span>涨停天梯</span>
                    <strong>按连板高度分块</strong>
                  </div>
                </div>
                <div className="ladder-list">
                  {Object.entries(context.limit_ladder).map(([level, events]) => (
                    <div key={level}>
                      <strong>{level}</strong>
                      <div>
                        {events.map((event) => (
                          <button type="button" key={event.security_code} onClick={() => void searchStocks(event.security_code)}>
                            {event.security_name} {event.security_code}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                  {Object.keys(context.limit_ladder).length === 0 && <p className="muted-copy">暂无涨停天梯数据</p>}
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
                      <button type="button" key={stock.security_code} onClick={() => void selectStock(stock)}>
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
                  <span>全A候选池</span>
                  <strong>{searchResults.length} 只</strong>
                </div>
              </div>
              <div className="stock-search">
                <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="输入代码或名称搜索全A" />
                <button type="button" onClick={() => void searchStocks()}>搜索</button>
              </div>
              <div className="stock-pool-table">
                {searchResults.map((stock) => (
                  <button
                    type="button"
                    key={stock.security_code}
                    className={selected?.security_code === stock.security_code ? 'active' : ''}
                    onClick={() => void selectStock(stock)}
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

          <aside className="comprehensive-side comprehensive-action-side">
            <section className="training-board">
              <div className="section-title">
                <div>
                  <span>下单面板</span>
                  <strong>{selected ? `${selected.security_name} ${selected.security_code}` : '未选择'}</strong>
                </div>
              </div>
              {selected ? (
                <div className="comprehensive-order">
                  <div className="training-return-summary comprehensive-return-summary">
                    <div>
                      <span>实时总收益</span>
                      <strong className={accountPnlClass}>{money(accountPnl)}</strong>
                    </div>
                    <div>
                      <span>收益率</span>
                      <strong className={accountPnlClass}>{percent(detail.total_return)}</strong>
                    </div>
                  </div>
                  <div className="quick-order-row comprehensive-quick-order">
                    <button type="button" onClick={() => void quickPlace('buy')} disabled={detail.session.status !== 'active'}>全部买入</button>
                    <button type="button" onClick={() => void quickPlace('sell')} disabled={detail.session.status !== 'active' || !selectedPosition}>全部卖出</button>
                  </div>
                  <div>
                    <span>可见收盘价</span>
                    <strong>{money(selected.close)}</strong>
                  </div>
                  <div>
                    <span>当前持仓</span>
                    <strong>{selectedPosition?.quantity ?? 0} 股</strong>
                  </div>
                  <div>
                    <span>本次占权益</span>
                    <strong>{percent(orderCashUsage)}</strong>
                  </div>
                  {selectedPosition && (
                    <div>
                      <span>持仓盈亏</span>
                      <strong className={selectedPositionPnlClass}>{money(selectedPosition.floating_pnl)} / {percent(selectedPosition.return_rate)}</strong>
                    </div>
                  )}
                  <label>数量<input type="number" value={quantity} onChange={(event) => setQuantity(Number(event.target.value))} /></label>
                  <div className="risk-sizing">
                    <label>风险比例<input type="number" value={riskPercent} min="0.1" max="10" step="0.1" onChange={(event) => setRiskPercent(Number(event.target.value))} /></label>
                    <label>止损价<input type="number" value={stopPrice} onChange={(event) => setStopPrice(event.target.value)} /></label>
                    <button type="button" onClick={() => setQuantity(suggestedQuantity)} disabled={!suggestedQuantity}>
                      建议 {suggestedQuantity || '-'} 股
                    </button>
                  </div>
                  <textarea value={reason} onChange={(event) => setReason(event.target.value)} placeholder="买卖理由：板块地位、盘口/形态信号" />
                  <textarea value={plan} onChange={(event) => setPlan(event.target.value)} placeholder="交易计划：目标、仓位、次日处理" />
                  <textarea value={risk} onChange={(event) => setRisk(event.target.value)} placeholder="风险条件：什么情况说明判断失败" />
                  <button type="button" onClick={() => void place('buy')} disabled={detail.session.status !== 'active' || !canBuy(checklist)}>按训练日收盘价买入</button>
                  <button type="button" onClick={() => void place('sell')} disabled={detail.session.status !== 'active' || !reason.trim()}>按训练日收盘价卖出</button>
                </div>
              ) : <p className="muted-copy">请选择股票</p>}
            </section>

            <section className="training-board selected-stock-chart comprehensive-side-kline-legacy">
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
                  <strong>{detail.positions.length} 只</strong>
                </div>
              </div>
              <div className="position-list">
                {detail.positions.map((item) => (
                  <button type="button" key={item.security_code} onClick={() => void searchStocks(item.security_code)}>
                    <strong>{item.security_name} {item.security_code}</strong>
                    <span>{item.quantity} 股 · 成本 {money(item.avg_cost)} · 盈亏 {money(item.floating_pnl)}</span>
                    <small className={Number(item.floating_pnl) >= 0 ? 'rise-text' : 'fall-text'}>{percent(item.return_rate)}</small>
                  </button>
                ))}
                {detail.positions.length === 0 && <p className="muted-copy">暂无持仓</p>}
              </div>
            </section>

            <section className="training-board compact">
              <div className="section-title">
                <div>
                  <span>成交</span>
                  <strong>{detail.orders.length} 笔</strong>
                </div>
              </div>
              <div className="fill-list">
                {detail.orders.map((order) => (
                  <div key={order.id}>
                    <span className={order.side === 'buy' ? 'rise-text' : 'fall-text'}>{order.side === 'buy' ? '买入' : '卖出'}</span>
                    <strong>{order.security_name} {order.quantity} 股</strong>
                    <small>{order.trade_date} · {money(order.price)} · {order.reason || '未写理由'}</small>
                  </div>
                ))}
                {detail.orders.length === 0 && <p className="muted-copy">暂无成交</p>}
              </div>
            </section>

            <section className="training-board compact">
              <div className="section-title">
                <div>
                  <span>训练日志</span>
                  <strong>{detail.journal_entries.length} 条</strong>
                </div>
              </div>
              <textarea value={journal} onChange={(event) => setJournal(event.target.value)} placeholder="记录今天看到的市场、选股理由和执行问题" />
              <button type="button" onClick={saveJournal} disabled={!journal.trim()}>保存日志</button>
              <div className="fill-list">
                {detail.journal_entries.slice(0, 5).map((entry) => (
                  <div key={entry.id}>
                    <strong>{entry.trade_date}</strong>
                    <small>{entry.content}</small>
                  </div>
                ))}
              </div>
            </section>

            <section className="training-board compact">
              <div className="section-title">
                <div>
                  <span>复盘评分</span>
                  <strong>{aiReview ? `${aiReview.execution_score}分` : '待生成'}</strong>
                </div>
              </div>
              <textarea value={finishNotes} onChange={(event) => setFinishNotes(event.target.value)} placeholder="结束训练时写总复盘" />
              <button type="button" onClick={loadAIReview}>AI复盘</button>
              <button type="button" onClick={finishSession} disabled={detail.session.status !== 'active'}>结束训练</button>
              {aiReview && (
                <div className="fill-list">
                  <div>
                    <strong>{aiReview.summary}</strong>
                    <small>{aiReview.repeated_errors.join('；')}</small>
                    <small>{aiReview.next_plan.join('；')}</small>
                  </div>
                </div>
              )}
            </section>
          </aside>
        </div>
      )}
    </div>
  )
}

function CandlestickChart({ bars, hasSelection }: { bars: Bar[]; hasSelection: boolean }) {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null)
  const visible = bars.slice(-120)
  if (visible.length === 0) {
    return <div className="kline-empty">{hasSelection ? '日线未下载或上游暂不可用' : '点击股票后显示日K线'}</div>
  }
  const width = 960
  const height = 430
  const left = 10
  const right = 58
  const topPad = 24
  const bottomPad = 22
  const volumeHeight = 82
  const chartWidth = width - left - right
  const priceBottom = height - volumeHeight - bottomPad - 14
  const priceHeight = priceBottom - topPad
  const prices = visible.flatMap((bar) => [Number(bar.high), Number(bar.low)])
  const maxPrice = Math.max(...prices)
  const minPrice = Math.min(...prices)
  const range = maxPrice - minPrice || 1
  const maxVolume = Math.max(...visible.map((bar) => Number(bar.volume))) || 1
  const gap = chartWidth / visible.length
  const candleWidth = Math.max(3, Math.min(9, gap * 0.62))
  const ma5 = movingAverage(visible, 5)
  const ma10 = movingAverage(visible, 10)
  const ma20 = movingAverage(visible, 20)
  const y = (price: number) => topPad + ((maxPrice - price) / range) * priceHeight
  const x = (index: number) => left + index * gap + gap / 2
  const volumeY = (volume: number) => height - bottomPad - (volume / maxVolume) * (volumeHeight - 10)
  const hover = hoverIndex === null ? null : visible[hoverIndex]
  const hoverMa5 = hoverIndex === null ? null : ma5[hoverIndex]
  const hoverMa10 = hoverIndex === null ? null : ma10[hoverIndex]
  const hoverMa20 = hoverIndex === null ? null : ma20[hoverIndex]
  const last = visible[visible.length - 1]
  const previous = visible[visible.length - 2]
  const lastClose = Number(last.close)
  const lastChange = previous && Number(previous.close)
    ? (lastClose - Number(previous.close)) / Number(previous.close)
    : 0
  const priceTicks = Array.from({ length: 5 }, (_, index) => {
    const ratio = index / 4
    const price = maxPrice - range * ratio
    return { y: y(price), price }
  })
  const tooltipX = hoverIndex === null ? left : Math.min(x(hoverIndex) + 12, width - right - 184)
  const tooltipY = hoverIndex !== null && x(hoverIndex) > width - 250 ? 34 : 52

  return (
    <div className="kline-chart compact-kline">
      <div className="kline-toolbar">
        <span className={lastChange >= 0 ? 'rise-text' : 'fall-text'}>{money(lastClose)}</span>
        <span className={lastChange >= 0 ? 'rise-text' : 'fall-text'}>{percent(lastChange)}</span>
        <span className="ma5-label">MA5 {money(ma5.at(-1))}</span>
        <span className="ma10-label">MA10 {money(ma10.at(-1))}</span>
        <span className="ma20-label">MA20 {money(ma20.at(-1))}</span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="综合训练日K线">
        {priceTicks.map((tick) => (
          <g key={tick.price}>
            <line x1={left} x2={width - right} y1={tick.y} y2={tick.y} className="grid-line" />
            <text x={width - right + 8} y={tick.y + 4} className="price-label">{money(tick.price)}</text>
          </g>
        ))}
        {[0, 1, 2, 3, 4].map((line) => (
          <line key={line} x1={left + line * (chartWidth / 4)} x2={left + line * (chartWidth / 4)} y1={topPad} y2={height - bottomPad} className="grid-line faint" />
        ))}
        <line x1={left} x2={width - right} y1={priceBottom + 8} y2={priceBottom + 8} className="grid-line strong" />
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
          const barVolumeY = volumeY(Number(bar.volume))
          return (
            <g key={bar.id}>
              <line x1={x(index)} x2={x(index)} y1={y(high)} y2={y(low)} className={colorClass} />
              <rect x={x(index) - candleWidth / 2} y={top} width={candleWidth} height={bodyHeight} className={colorClass} />
              <rect
                x={x(index) - candleWidth / 2}
                y={barVolumeY}
                width={candleWidth}
                height={height - bottomPad - barVolumeY}
                className={`volume ${rise ? 'rise' : 'fall'}`}
              />
              <rect
                x={left + index * gap}
                y="0"
                width={gap}
                height={height}
                className="kline-hit-area"
                onMouseEnter={() => setHoverIndex(index)}
                onMouseMove={() => setHoverIndex(index)}
                onMouseLeave={() => setHoverIndex(null)}
              />
            </g>
          )
        })}
        <line x1={left} x2={width - right} y1={y(lastClose)} y2={y(lastClose)} className="last-price-line" />
        <rect x={width - right + 3} y={y(lastClose) - 10} width="52" height="18" className={lastChange >= 0 ? 'last-price-tag rise' : 'last-price-tag fall'} />
        <text x={width - right + 8} y={y(lastClose) + 3} className="last-price-text">{money(lastClose)}</text>
        {hover && hoverIndex !== null && (
          <g className="kline-crosshair">
            <line x1={x(hoverIndex)} x2={x(hoverIndex)} y1={topPad} y2={height - bottomPad} />
            <line x1={left} x2={width - right} y1={y(Number(hover.close))} y2={y(Number(hover.close))} />
            <circle cx={x(hoverIndex)} cy={y(Number(hover.close))} r="4" />
            <rect x={tooltipX} y={tooltipY} width="174" height="150" rx="6" />
            <text x={tooltipX + 10} y={tooltipY + 20} className="kline-tooltip-title">{String(hover.observed_at).slice(0, 10)}</text>
            <text x={tooltipX + 10} y={tooltipY + 42}>开 {money(hover.open)} 高 {money(hover.high)}</text>
            <text x={tooltipX + 10} y={tooltipY + 62}>低 {money(hover.low)} 收 {money(hover.close)}</text>
            <text x={tooltipX + 10} y={tooltipY + 82}>涨跌 {percent(changeRate(visible, hoverIndex))}</text>
            <text x={tooltipX + 10} y={tooltipY + 102}>量 {compact(hover.volume)} 额 {compact(hover.amount)}</text>
            <text x={tooltipX + 10} y={tooltipY + 122}>MA5 {money(hoverMa5)} MA10 {money(hoverMa10)}</text>
            <text x={tooltipX + 10} y={tooltipY + 142}>MA20 {money(hoverMa20)}</text>
          </g>
        )}
        <text x={left} y={height - 6} className="price-label">{String(visible[0].observed_at).slice(5, 10)}</text>
        <text x={width / 2 - 24} y={height - 6} className="price-label">{String(visible[Math.floor(visible.length / 2)].observed_at).slice(5, 10)}</text>
        <text x={width - right - 44} y={height - 6} className="price-label">{String(last.observed_at).slice(5, 10)}</text>
      </svg>
      <div className="kline-meta">
        <span>显示最近 {visible.length} 根日K</span>
        <span>均线：5 / 10 / 20 日</span>
        <span>红涨绿跌 · 鼠标悬停查看明细</span>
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

function changeRate(bars: Bar[], index: number) {
  if (index <= 0) return 0
  const previous = Number(bars[index - 1]?.close)
  if (!previous) return 0
  return (Number(bars[index].close) - previous) / previous
}

function modeLabel(mode: string) {
  return TRAINING_MODES.find((item) => item.value === mode)?.label ?? mode
}

function dataMode(detail: ComprehensiveTrainingDetail | null) {
  return detail?.session.mode ?? 'dragon'
}

function money(value: number | string | null | undefined) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '-'
  return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function compact(value: number | string | null | undefined) {
  const numberValue = Number(value)
  if (!Number.isFinite(numberValue)) return '-'
  if (Math.abs(numberValue) >= 100000000) return `${(numberValue / 100000000).toFixed(2)}亿`
  if (Math.abs(numberValue) >= 10000) return `${(numberValue / 10000).toFixed(2)}万`
  return numberValue.toFixed(0)
}

function percent(value: number) {
  return `${(value * 100).toFixed(2)}%`
}

function calcSuggestedQuantity(
  equity: number | undefined,
  price: number | undefined,
  stopPrice: string,
  riskPercent: number,
) {
  const stop = Number(stopPrice)
  const currentPrice = Number(price)
  const accountEquity = Number(equity)
  if (!accountEquity || !currentPrice || !stop || stop >= currentPrice || riskPercent <= 0) return 0
  const riskCash = accountEquity * (riskPercent / 100)
  const rawQuantity = Math.floor(riskCash / (currentPrice - stop))
  return Math.max(0, Math.floor(rawQuantity / 100) * 100)
}

function lotQuantity(value: number) {
  if (!Number.isFinite(value) || value <= 0) return 0
  return Math.floor(value / 100) * 100
}

function buildChecklist(input: {
  selected: ComprehensiveStock | null
  selectedSector: ComprehensiveSector | null
  reason: string
  plan: string
  risk: string
  quantity: number
  suggestedQuantity: number
}) {
  return [
    { label: '已选择股票', done: Boolean(input.selected) },
    { label: '已确认板块强度', done: Boolean(input.selectedSector?.sector_code) },
    { label: '已写买卖理由', done: input.reason.trim().length >= 4 },
    { label: '已写交易计划', done: input.plan.trim().length >= 4 },
    { label: '已写风险条件', done: input.risk.trim().length >= 4 },
    {
      label: '仓位不超过风控建议',
      done: input.suggestedQuantity === 0 || input.quantity <= input.suggestedQuantity,
    },
  ]
}

function calcTrainingScore(detail: ComprehensiveTrainingDetail | null) {
  if (!detail) return 0
  const orders = detail.orders
  const reasonRate = orders.length
    ? orders.filter((item) => item.reason.trim() && item.plan.trim() && item.risk.trim()).length / orders.length
    : 0
  const journalRate = Math.min(1, detail.journal_entries.length / Math.max(1, Math.ceil(detail.trade_count / 2)))
  const returnScore = Math.max(-15, Math.min(15, detail.total_return * 100))
  const drawdownPenalty = Math.min(25, detail.max_drawdown * 200)
  return Math.round(Math.max(0, Math.min(100, 55 + reasonRate * 20 + journalRate * 15 + returnScore - drawdownPenalty)))
}

function calcSessionReport(detail: ComprehensiveTrainingDetail | null) {
  if (!detail) {
    return { pnl: 0, journalCoverage: '-', reasonCoverage: '-', executionLabel: '-', warnings: [] }
  }
  const pnl = Number(detail.equity) - Number(detail.session.initial_cash)
  const orders = detail.orders
  const fullReasonCount = orders.filter((item) => item.reason.trim() && item.plan.trim() && item.risk.trim()).length
  const reasonCoverage = orders.length ? percent(fullReasonCount / orders.length) : '0.00%'
  const journalCoverage = detail.trade_count
    ? percent(Math.min(1, detail.journal_entries.length / Math.ceil(detail.trade_count / 2)))
    : '0.00%'
  const executionLabel = calcTrainingScore(detail) >= 80 ? '执行较完整' : '需要补记录'
  const warnings: string[] = []
  if (orders.length > 0 && fullReasonCount / orders.length < 0.8) {
    warnings.push(`成交理由完整度 ${reasonCoverage}，需要补齐理由、计划、风险`)
  }
  if (detail.trade_count > 0 && detail.journal_entries.length < Math.ceil(detail.trade_count / 2)) {
    warnings.push('日志覆盖不足，至少每两笔成交写一次复盘')
  }
  if (detail.max_drawdown > 0.08) {
    warnings.push('最大回撤超过 8%，需要检查单笔仓位和止损执行')
  }
  if (detail.positions.length > 3) {
    warnings.push('持仓数量偏多，短线训练建议聚焦 1-3 只核心标的')
  }
  return { pnl, journalCoverage, reasonCoverage, executionLabel, warnings }
}

function earliestTradeDate(detail: ComprehensiveTrainingDetail | null) {
  if (!detail?.orders.length) return null
  return detail.orders.reduce((minDate, order) => (
    order.trade_date < minDate ? order.trade_date : minDate
  ), detail.orders[0].trade_date)
}

function canBuy(checklist: Array<{ done: boolean }>) {
  return checklist.every((item) => item.done)
}

function validateOrder(
  side: 'buy' | 'sell',
  input: {
    quantity: number
    reason: string
    plan: string
    risk: string
    selectedPositionQty: number
    selected: ComprehensiveStock | null
    detail: ComprehensiveTrainingDetail | null
    suggestedQuantity: number
  },
) {
  if (!input.selected || !input.detail) return '请先选择股票和训练会话。'
  if (!Number.isFinite(input.quantity) || input.quantity <= 0) return '下单数量必须大于 0。'
  if (input.quantity % 100 !== 0) return 'A股训练下单数量必须是 100 股的整数倍。'
  if (side === 'buy') {
    if (input.reason.trim().length < 4 || input.plan.trim().length < 4 || input.risk.trim().length < 4) {
      return '买入前必须写完整买入理由、交易计划和风险条件。'
    }
    if (input.suggestedQuantity > 0 && input.quantity > input.suggestedQuantity) {
      return `当前数量超过风控建议 ${input.suggestedQuantity} 股。`
    }
    const totalCost = Number(input.selected.close) * input.quantity * 1.0003
    if (totalCost > Number(input.detail.session.cash)) return '现金不足，无法按收盘价买入。'
  }
  if (side === 'sell') {
    if (input.reason.trim().length < 2) return '卖出前必须写清卖出理由。'
    if (input.selectedPositionQty < input.quantity) return '持仓不足，无法卖出。'
  }
  return ''
}

function readError(err: unknown) {
  return err instanceof Error ? err.message : String(err)
}

