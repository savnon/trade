import { useEffect, useMemo, useState } from 'react'
import {
  compileQuantStrategy,
  createQuantStrategy,
  deleteQuantStrategy,
  getQuantBacktest,
  getQuantBacktests,
  getQuantFactors,
  getQuantStrategyAssistantCapabilities,
  getQuantStrategies,
  runQuantBacktest,
  updateQuantStrategy,
} from '../api/client'
import type {
  FactorDefinition,
  QuantBacktestDetail,
  QuantBacktestRun,
  QuantStrategyAssistantCapabilities,
  QuantStrategyAssistantResponse,
  QuantStrategy,
  QuantStrategyConfig,
} from '../api/types'
import { ErrorBox, LoadingSpinner, MetricCard } from '../components/EmotionBadge'

const defaultConfig: QuantStrategyConfig = {
  factors: {
    momentum_5d: 0.16,
    momentum_20d: 0.12,
    ma5_bias: 0.1,
    volume_ratio_5: 0.1,
    amount_rank: 0.1,
    sector_strength: 0.1,
    low_volatility_20d: 0.08,
    atr_14: 0.06,
    ma20_slope: 0.08,
    price_volume_corr_10d: 0.04,
    liquidity_shock: 0.04,
    intraday_strength: 0.02,
  },
  top_n: 5,
  max_positions: 5,
  max_position_pct: 0.2,
  min_amount: 50000000,
  min_price: 3,
  max_price: 200,
  holding_days: 5,
  rebalance_interval: 1,
  stop_loss_pct: 0.08,
  take_profit_pct: 0.2,
  fee_rate: 0.0003,
  tax_rate: 0.0005,
  slippage_rate: 0.0005,
  exclude_st: true,
}

export function QuantBacktest() {
  const [factors, setFactors] = useState<FactorDefinition[]>([])
  const [strategies, setStrategies] = useState<QuantStrategy[]>([])
  const [runs, setRuns] = useState<QuantBacktestRun[]>([])
  const [detail, setDetail] = useState<QuantBacktestDetail | null>(null)
  const [config, setConfig] = useState<QuantStrategyConfig>(defaultConfig)
  const [assistantPrompt, setAssistantPrompt] = useState(
    '选最近5日强势、板块也强、成交额大于5000万的股票，最多5只，单票20%，持有5天，止损8%，止盈20%。',
  )
  const [assistantCapabilities, setAssistantCapabilities] =
    useState<QuantStrategyAssistantCapabilities | null>(null)
  const [compiledStrategy, setCompiledStrategy] =
    useState<QuantStrategyAssistantResponse | null>(null)
  const [strategyId, setStrategyId] = useState<number | null>(null)
  const [selectedFactorCode, setSelectedFactorCode] = useState<string | null>(null)
  const [selectedStrategyIds, setSelectedStrategyIds] = useState<number[]>([])
  const [batchResults, setBatchResults] = useState<string[]>([])
  const [name, setName] = useState('短线多因子回测')
  const [strategyDescription, setStrategyDescription] = useState('')
  const [startDate, setStartDate] = useState('2025-08-01')
  const [endDate, setEndDate] = useState(new Date().toISOString().slice(0, 10))
  const [initialCash, setInitialCash] = useState(1000000)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    void load()
  }, [])

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [factorData, strategyData, runData] = await Promise.all([
        getQuantFactors(),
        getQuantStrategies(),
        getQuantBacktests(),
      ])
      setFactors(factorData)
      setSelectedFactorCode((current) => current ?? factorData[0]?.code ?? null)
      setStrategies(strategyData)
      setSelectedStrategyIds((current) =>
        current.filter((id) => strategyData.some((strategy) => strategy.id === id)),
      )
      setRuns(runData)
      void getQuantStrategyAssistantCapabilities().then(setAssistantCapabilities)
    } catch (err) {
      setError(readError(err))
    } finally {
      setLoading(false)
    }
  }

  async function saveStrategy() {
    setRunning(true)
    setError('')
    try {
      const payload = {
        name,
        description: strategyDescription || '由量化回测页面保存的短线多因子策略',
        universe: 'all_a',
        config,
        enabled: true,
      }
      const strategy = strategyId
        ? await updateQuantStrategy(strategyId, payload)
        : await createQuantStrategy(payload)
      const nextStrategies = await getQuantStrategies()
      setStrategies(nextStrategies)
      setStrategyId(strategy.id)
      setSelectedStrategyIds((current) => Array.from(new Set([...current, strategy.id])))
    } catch (err) {
      setError(readError(err))
    } finally {
      setRunning(false)
    }
  }

  async function compileAssistantStrategy() {
    setRunning(true)
    setError('')
    try {
      const compiled = await compileQuantStrategy({
        prompt: assistantPrompt,
        base_config: config,
        strategy_name: name,
        use_ai: true,
      })
      setCompiledStrategy(compiled)
      setName(compiled.name)
      setStrategyDescription(compiled.description)
      setConfig(compiled.config)
    } catch (err) {
      setError(readError(err))
    } finally {
      setRunning(false)
    }
  }

  function applyExample(example: string) {
    setAssistantPrompt(example)
    setCompiledStrategy(null)
  }

  async function saveCompiledStrategy() {
    if (!compiledStrategy) return
    setRunning(true)
    setError('')
    try {
      const strategy = await createQuantStrategy({
        name: compiledStrategy.name,
        description: compiledStrategy.description,
        universe: 'all_a',
        config: compiledStrategy.config,
        enabled: true,
      })
      setStrategies(await getQuantStrategies())
      setStrategyId(strategy.id)
      setStrategyDescription(compiledStrategy.description)
      setSelectedStrategyIds((current) => Array.from(new Set([...current, strategy.id])))
    } catch (err) {
      setError(readError(err))
    } finally {
      setRunning(false)
    }
  }

  async function runBacktest() {
    setRunning(true)
    setError('')
    try {
      const result = await runQuantBacktest({
        strategy_id: strategyId,
        name,
        start_date: startDate,
        end_date: endDate,
        initial_cash: initialCash,
        config,
      })
      setBatchResults([
        `${result.run.name}: 已保存运行记录，收益 ${percent(result.run.total_return)} / 回撤 ${percent(result.run.max_drawdown)}`,
      ])
      setRuns(await getQuantBacktests())
    } catch (err) {
      setError(readError(err))
    } finally {
      setRunning(false)
    }
  }

  async function runSelectedStrategies() {
    if (selectedStrategyIds.length === 0) {
      setError('请先在右侧选择要并发运行的已保存策略。')
      return
    }
    setRunning(true)
    setError('')
    setBatchResults([])
    try {
      const selected = strategies.filter((strategy) => selectedStrategyIds.includes(strategy.id))
      const results = await Promise.allSettled(
        selected.map((strategy) =>
          runQuantBacktest({
            strategy_id: strategy.id,
            name: `并发回测 - ${strategy.name}`,
            start_date: startDate,
            end_date: endDate,
            initial_cash: initialCash,
            config,
          }),
        ),
      )
      const messages = results.map((result, index) => {
        const strategy = selected[index]
        if (result.status === 'fulfilled') {
          return `${strategy.name}: ${percent(result.value.run.total_return)} / 回撤 ${percent(result.value.run.max_drawdown)}`
        }
        return `${strategy.name}: 失败 ${readError(result.reason)}`
      })
      setBatchResults(messages)
      setRuns(await getQuantBacktests())
    } catch (err) {
      setError(readError(err))
    } finally {
      setRunning(false)
    }
  }

  async function loadRun(id: number) {
    setLoading(true)
    setError('')
    try {
      setDetail(await getQuantBacktest(id))
    } catch (err) {
      setError(readError(err))
    } finally {
      setLoading(false)
    }
  }

  function patchConfig(next: Partial<QuantStrategyConfig>) {
    setConfig((current) => ({ ...current, ...next }))
  }

  function patchFactor(code: string, value: number) {
    setConfig((current) => ({
      ...current,
      factors: { ...current.factors, [code]: value },
    }))
  }

  function removeFactor(code: string) {
    setConfig((current) => {
      const nextFactors = { ...current.factors }
      delete nextFactors[code]
      return { ...current, factors: nextFactors }
    })
  }

  function addFactorToStrategy(code: string) {
    setConfig((current) => ({
      ...current,
      factors: { ...current.factors, [code]: current.factors[code] ?? 0.05 },
    }))
    setSelectedFactorCode(code)
  }

  function toggleStrategySelection(id: number) {
    setSelectedStrategyIds((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    )
  }

  function resetStrategyEditor() {
    setStrategyId(null)
    setName('短线多因子回测')
    setStrategyDescription('')
    setConfig(defaultConfig)
    setCompiledStrategy(null)
    setDetail(null)
  }

  function applySavedStrategy(strategy: QuantStrategy) {
    try {
      setConfig(JSON.parse(strategy.config_json) as QuantStrategyConfig)
      setName(strategy.name)
      setStrategyDescription(strategy.description)
      setStrategyId(strategy.id)
      setSelectedStrategyIds((current) => Array.from(new Set([...current, strategy.id])))
      setDetail(null)
    } catch {
      setError('策略配置解析失败，无法载入到当前编辑器。')
    }
  }

  async function removeStrategy(strategy: QuantStrategy) {
    const ok = window.confirm(`确认删除策略「${strategy.name}」？历史运行记录会保留。`)
    if (!ok) return
    setRunning(true)
    setError('')
    try {
      await deleteQuantStrategy(strategy.id)
      const nextStrategies = await getQuantStrategies()
      setStrategies(nextStrategies)
      setSelectedStrategyIds((current) => current.filter((id) => id !== strategy.id))
      if (strategyId === strategy.id) {
        setStrategyId(null)
        setName('短线多因子回测')
        setStrategyDescription('')
        setConfig(defaultConfig)
      }
      setRuns(await getQuantBacktests())
    } catch (err) {
      setError(readError(err))
    } finally {
      setRunning(false)
    }
  }

  const factorMap = useMemo(() => new Map(factors.map((item) => [item.code, item])), [factors])
  const selectedFactor =
    factors.find((factor) => factor.code === selectedFactorCode) ?? factors[0] ?? null

  if (loading) return <LoadingSpinner text="加载量化回测模块..." />

  return (
    <section className="quant-page">
      <div className="quant-hero">
        <div>
          <p className="eyebrow">QUANT BACKTEST</p>
          <h2>AI 量化策略实验室</h2>
          <p>用自然语言描述选股、仓位和风控条件，AI 翻译成受控策略配置，再保存、并发回测和复盘运行记录。</p>
          <div className="quant-platform-row">
            <span>自然语言策略</span>
            <span>Python 风格预览</span>
            <span>多策略并发回测</span>
            <span>历史记录保留</span>
          </div>
        </div>
        <div className="quant-actions">
          <button type="button" onClick={saveStrategy} disabled={running}>保存策略</button>
          <button type="button" onClick={runBacktest} disabled={running}>{running ? '运行中...' : '运行回测'}</button>
          <button type="button" onClick={() => void runSelectedStrategies()} disabled={running || selectedStrategyIds.length === 0}>
            并发运行 {selectedStrategyIds.length || ''}
          </button>
        </div>
      </div>

      {error && <ErrorBox message={error} />}

      {detail && (
        <div className="metric-grid">
          <MetricCard label="总收益" value={percent(detail.run.total_return)} tone={detail.run.total_return >= 0 ? 'rise' : 'fall'} />
          <MetricCard label="年化 / 回撤" value={`${percent(detail.run.annual_return)} / ${percent(detail.run.max_drawdown)}`} />
          <MetricCard label="Sharpe / Sortino" value={`${detail.run.sharpe.toFixed(2)} / ${detail.analytics.risk_stats.sortino.toFixed(2)}`} />
          <MetricCard label="胜率 / 盈亏比" value={`${percent(detail.run.win_rate)} / ${detail.analytics.trade_stats.profit_factor.toFixed(2)}`} />
          <MetricCard label="超额收益" value={percent(lastBenchmark(detail).excess_return)} tone={lastBenchmark(detail).excess_return >= 0 ? 'rise' : 'fall'} />
          <MetricCard label="交易 / 换手" value={`${detail.run.trade_count} / ${detail.run.turnover.toFixed(2)}x`} />
        </div>
      )}

      <div className="quant-layout">
        <main className="quant-main">
          {detail ? (
            <>
              <section className="training-board">
                <div className="section-title">
                  <div>
                    <span>RUN DETAIL</span>
                    <strong>{detail.run.name}</strong>
                  </div>
                  <button className="quant-link-button" type="button" onClick={() => setDetail(null)}>
                    返回策略列表
                  </button>
                </div>
                <EquityChart detail={detail} />
                {detail.diagnostics.length > 0 && (
                  <div className="training-diagnostics">
                    {detail.diagnostics.map((item) => <span key={item}>{item}</span>)}
                  </div>
                )}
              </section>
              <BacktestAnalyticsPanel detail={detail} />
              <section className="training-board">
                <div className="section-title">
                  <div>
                    <span>TRADES</span>
                    <strong>{detail.trades.length} 笔交易</strong>
                  </div>
                </div>
                <div className="quant-trade-table">
                  {detail.trades.slice(0, 120).map((trade) => (
                    <div key={trade.id}>
                      <span>{trade.trade_date}</span>
                      <strong>{trade.security_name} {trade.security_code}</strong>
                      <span className={trade.side === 'buy' ? 'rise-text' : 'fall-text'}>{trade.side === 'buy' ? '买入' : '卖出'}</span>
                      <span>{trade.quantity}</span>
                      <span>{money(trade.price)}</span>
                      <span>{money(trade.pnl)}</span>
                      <small>{summarizeReason(trade.reason)}</small>
                    </div>
                  ))}
                </div>
              </section>
            </>
          ) : (
            <>
          <section className="training-board">
            <div className="section-title">
              <div>
                <span>AI STRATEGY BUILDER</span>
                <strong>用中文写 Python 风格量化策略</strong>
              </div>
              <span className="tag">{compiledStrategy?.ai_used ? 'AI增强' : '本地编译'}</span>
            </div>
            <div className="quant-assistant-layout">
              <div className="quant-assistant-editor">
                <textarea
                  value={assistantPrompt}
                  onChange={(event) => setAssistantPrompt(event.target.value)}
                  placeholder="例如：选最近5日强势、板块也强、成交额大于5000万的股票，最多5只，单票20%，持有5天，止损8%，止盈20%。"
                />
                <div className="quant-assistant-actions">
                  <button type="button" onClick={() => void compileAssistantStrategy()} disabled={running}>
                    {running ? '编译中...' : '生成策略'}
                  </button>
                  <button type="button" onClick={() => void saveCompiledStrategy()} disabled={running || !compiledStrategy}>
                    保存生成策略
                  </button>
                  <button type="button" onClick={runBacktest} disabled={running}>
                    按当前区间回测
                  </button>
                </div>
                {assistantCapabilities && (
                  <div className="quant-example-row">
                    {assistantCapabilities.examples.map((example) => (
                      <button type="button" key={example} onClick={() => applyExample(example)}>
                        {example}
                      </button>
                    ))}
                  </div>
                )}
              </div>
              <div className="quant-assistant-guide">
                {assistantCapabilities?.capabilities.map((item) => (
                  <div key={item.title}>
                    <strong>{item.title}</strong>
                    {item.items.map((capability) => <span key={capability}>{capability}</span>)}
                  </div>
                ))}
              </div>
            </div>
            {compiledStrategy && (
              <div className="quant-compiled">
                <div className="quant-rule-list">
                  <strong>{compiledStrategy.name}</strong>
                  <p>{compiledStrategy.description}</p>
                  <div>
                    {compiledStrategy.rules.map((rule) => (
                      <span key={`${rule.kind}-${rule.label}-${rule.value}`}>
                        {rule.kind} · {rule.label}: {rule.value}
                      </span>
                    ))}
                  </div>
                  {[...compiledStrategy.diagnostics, ...compiledStrategy.warnings].map((item) => (
                    <small key={item}>{item}</small>
                  ))}
                </div>
                <pre className="quant-code-preview"><code>{compiledStrategy.python_code}</code></pre>
              </div>
            )}
          </section>

          <section className="training-board">
            <div className="section-title">
              <div>
                <span>BACKTEST SETUP</span>
                <strong>回测参数</strong>
              </div>
            </div>
            <div className="quant-form-grid">
              <label>名称<input value={name} onChange={(event) => setName(event.target.value)} /></label>
              <label>描述<input value={strategyDescription} onChange={(event) => setStrategyDescription(event.target.value)} /></label>
              <label>
                已保存策略
                <select
                  value={strategyId ?? ''}
                  onChange={(event) => {
                    const id = event.target.value ? Number(event.target.value) : null
                    const strategy = strategies.find((item) => item.id === id)
                    if (strategy) applySavedStrategy(strategy)
                    else setStrategyId(null)
                  }}
                >
                  <option value="">使用当前参数</option>
                  {strategies.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </label>
              <label>开始日期<input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} /></label>
              <label>结束日期<input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} /></label>
              <label>初始资金<input type="number" value={initialCash} onChange={(event) => setInitialCash(Number(event.target.value))} /></label>
              <label>最小成交额<input type="number" value={config.min_amount} onChange={(event) => patchConfig({ min_amount: Number(event.target.value) })} /></label>
            </div>
            <div className="quant-form-grid compact">
              <label>选股数量<input type="number" value={config.top_n} onChange={(event) => patchConfig({ top_n: Number(event.target.value) })} /></label>
              <label>最大持仓<input type="number" value={config.max_positions} onChange={(event) => patchConfig({ max_positions: Number(event.target.value) })} /></label>
              <label>单票仓位<input type="number" step="0.01" value={config.max_position_pct} onChange={(event) => patchConfig({ max_position_pct: Number(event.target.value) })} /></label>
              <label>持有天数<input type="number" value={config.holding_days} onChange={(event) => patchConfig({ holding_days: Number(event.target.value) })} /></label>
              <label>止损<input type="number" step="0.01" value={config.stop_loss_pct} onChange={(event) => patchConfig({ stop_loss_pct: Number(event.target.value) })} /></label>
              <label>止盈<input type="number" step="0.01" value={config.take_profit_pct} onChange={(event) => patchConfig({ take_profit_pct: Number(event.target.value) })} /></label>
              <label>最低股价<input type="number" value={config.min_price} onChange={(event) => patchConfig({ min_price: Number(event.target.value) })} /></label>
              <label>最高股价<input type="number" value={config.max_price} onChange={(event) => patchConfig({ max_price: Number(event.target.value) })} /></label>
              <label>调仓间隔<input type="number" value={config.rebalance_interval} onChange={(event) => patchConfig({ rebalance_interval: Number(event.target.value) })} /></label>
              <label>手续费<input type="number" step="0.0001" value={config.fee_rate} onChange={(event) => patchConfig({ fee_rate: Number(event.target.value) })} /></label>
              <label>印花税<input type="number" step="0.0001" value={config.tax_rate} onChange={(event) => patchConfig({ tax_rate: Number(event.target.value) })} /></label>
              <label>滑点<input type="number" step="0.0001" value={config.slippage_rate} onChange={(event) => patchConfig({ slippage_rate: Number(event.target.value) })} /></label>
            </div>
            <label className="quant-check">
              <input type="checkbox" checked={config.exclude_st} onChange={(event) => patchConfig({ exclude_st: event.target.checked })} />
              <span>排除 ST / 风险警示股票</span>
            </label>
          </section>

          <section className="training-board">
            <div className="section-title">
              <div>
                <span>FACTOR LIBRARY</span>
                <strong>因子库与当前策略</strong>
              </div>
            </div>
            <div className="factor-workbench">
              <div>
                <div className="factor-panel-title">
                  <span>当前策略因子</span>
                  <strong>{Object.keys(config.factors).length}</strong>
                </div>
                <div className="factor-grid">
                  {Object.entries(config.factors).map(([code, weight]) => {
                    const factor = factorMap.get(code)
                    return (
                      <label key={code}>
                        <span>{factor?.name ?? code}</span>
                        <small>{factor?.description ?? '-'}</small>
                        <div className="factor-control-row">
                          <input type="number" step="0.01" value={weight} onChange={(event) => patchFactor(code, Number(event.target.value))} />
                          <button className="danger-button" type="button" onClick={() => removeFactor(code)}>删除</button>
                        </div>
                      </label>
                    )
                  })}
                  {Object.keys(config.factors).length === 0 && (
                    <div className="factor-empty">当前策略没有启用因子，请从右侧内置因子列表加入。</div>
                  )}
                </div>
              </div>

              <div className="builtin-factor-panel">
                <div className="factor-panel-title">
                  <span>内置因子列表</span>
                  <strong>{factors.length}</strong>
                </div>
                <div className="builtin-factor-layout">
                  <div className="builtin-factor-list">
                    {factors.map((factor) => (
                      <button
                        key={factor.code}
                        type="button"
                        className={factor.code === selectedFactor?.code ? 'active' : ''}
                        onClick={() => setSelectedFactorCode(factor.code)}
                      >
                        <strong>{factor.name}</strong>
                        <small>{factor.code}</small>
                      </button>
                    ))}
                  </div>
                  <div className="factor-detail-card">
                    {selectedFactor ? (
                      <>
                        <div>
                          <span>{selectedFactor.category}</span>
                          <strong>{selectedFactor.name}</strong>
                        </div>
                        <p>{selectedFactor.description}</p>
                        <dl>
                          <div><dt>因子代码</dt><dd>{selectedFactor.code}</dd></div>
                          <div><dt>方向</dt><dd>{selectedFactor.direction > 0 ? '数值越高越优先' : '数值越低越优先'}</dd></div>
                          <div><dt>版本</dt><dd>{selectedFactor.version}</dd></div>
                          <div><dt>状态</dt><dd>{selectedFactor.enabled ? '启用' : '停用'}</dd></div>
                        </dl>
                        <button
                          type="button"
                          onClick={() => addFactorToStrategy(selectedFactor.code)}
                          disabled={Boolean(config.factors[selectedFactor.code])}
                        >
                          {config.factors[selectedFactor.code] ? '已在当前策略' : '加入当前策略'}
                        </button>
                      </>
                    ) : (
                      <p>暂无内置因子</p>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </section>

          </>
          )}
        </main>

        <aside className="quant-side">
          <section className="training-board compact">
            <div className="section-title">
              <div>
                <span>STRATEGIES</span>
                <strong>{strategies.length} 个已保存策略</strong>
              </div>
              <button className="quant-link-button" type="button" onClick={resetStrategyEditor}>
                新建
              </button>
            </div>
            <div className="quant-strategy-list">
              {strategies.map((strategy) => (
                <div key={strategy.id} className={strategy.id === strategyId ? 'active' : ''}>
                  <label>
                    <input
                      type="checkbox"
                      checked={selectedStrategyIds.includes(strategy.id)}
                      onChange={() => toggleStrategySelection(strategy.id)}
                    />
                    <span>{strategy.name}</span>
                  </label>
                  <small>{strategy.description || '未填写描述'}</small>
                  <div className="quant-strategy-actions">
                    <button type="button" onClick={() => applySavedStrategy(strategy)}>载入编辑</button>
                    <button className="danger-button" type="button" onClick={() => void removeStrategy(strategy)}>删除</button>
                  </div>
                </div>
              ))}
              {strategies.length === 0 && <p className="muted-copy">先用左侧自然语言生成并保存策略。</p>}
            </div>
            <button
              className="quant-run-all"
              type="button"
              onClick={() => void runSelectedStrategies()}
              disabled={running || selectedStrategyIds.length === 0}
            >
              并发运行已选策略
            </button>
            {batchResults.length > 0 && (
              <div className="quant-batch-results">
                {batchResults.map((item) => <span key={item}>{item}</span>)}
              </div>
            )}
          </section>

          <section className="training-board compact">
            <div className="section-title">
              <div>
                <span>HISTORY</span>
                <strong>{runs.length} 次回测</strong>
              </div>
            </div>
            <div className="fill-list">
              {runs.map((run) => (
                <button type="button" key={run.id} onClick={() => void loadRun(run.id)}>
                  <strong>{run.name}</strong>
                  <small>{run.start_date} 至 {run.end_date}</small>
                  <small>收益 {percent(run.total_return)} · 回撤 {percent(run.max_drawdown)}</small>
                </button>
              ))}
              {runs.length === 0 && <p className="muted-copy">暂无回测历史</p>}
            </div>
          </section>

          <section className="training-board compact">
            <div className="section-title">
              <div>
                <span>PRODUCT RULES</span>
                <strong>撮合约束</strong>
              </div>
            </div>
            <div className="settings-guide">
              <p>信号使用当日收盘后可见数据，下一交易日开盘成交，避免未来函数。</p>
              <p>买入按100股整数手，包含手续费、印花税和滑点，停牌或缺少K线自动跳过。</p>
              <p>因子权重可以保存为策略，回测历史会保留参数、交易和净值曲线。</p>
              <p>基准采用当前数据库区间全市场等权日收益，数据补齐后可作为策略超额收益参考。</p>
            </div>
          </section>
        </aside>
      </div>
    </section>
  )
}

function EquityChart({ detail }: { detail: QuantBacktestDetail }) {
  const width = 980
  const height = 260
  const points = detail.equity
  if (points.length === 0) return <div className="kline-empty">暂无净值数据</div>
  const benchmark = detail.analytics.benchmark
  const strategyReturns = benchmark.map((item) => item.strategy_return)
  const benchmarkReturns = benchmark.map((item) => item.benchmark_return)
  const values = points.map((item) => Number(item.equity))
  const max = Math.max(...values)
  const min = Math.min(...values)
  const range = max - min || 1
  const returnMin = Math.min(...strategyReturns, ...benchmarkReturns, 0)
  const returnMax = Math.max(...strategyReturns, ...benchmarkReturns, 0)
  const returnRange = returnMax - returnMin || 1
  const x = (index: number) => (index / Math.max(1, points.length - 1)) * (width - 24) + 12
  const y = (value: number) => 16 + ((max - value) / range) * 160
  const returnY = (value: number) => 16 + ((returnMax - value) / returnRange) * 160
  const equityLine = points.map((item, index) => `${x(index)},${y(Number(item.equity))}`).join(' ')
  const benchmarkLine = benchmark.map((item, index) => `${x(index)},${returnY(item.benchmark_return)}`).join(' ')
  const drawdownLine = points.map((item, index) => `${x(index)},${220 - item.drawdown * 180}`).join(' ')
  return (
    <div className="quant-chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="回测净值曲线">
        {[0, 1, 2, 3].map((line) => (
          <line key={line} x1="12" x2={width - 12} y1={24 + line * 48} y2={24 + line * 48} className="grid-line" />
        ))}
        <polyline points={equityLine} fill="none" className="quant-equity-line" />
        <polyline points={benchmarkLine} fill="none" className="quant-benchmark-line" />
        <polyline points={drawdownLine} fill="none" className="quant-drawdown-line" />
        <text x="16" y="18" className="price-label">权益 {money(max)}</text>
        <text x="150" y="18" className="price-label">基准 {percent(lastBenchmark(detail).benchmark_return)}</text>
        <text x="16" y="238" className="price-label">回撤</text>
        <text x={width - 110} y="18" className="price-label">{points.at(-1)?.trade_date}</text>
      </svg>
    </div>
  )
}

function BacktestAnalyticsPanel({ detail }: { detail: QuantBacktestDetail }) {
  const { analytics } = detail
  return (
    <>
      <section className="training-board">
        <div className="section-title">
          <div>
            <span>RISK ANALYZER</span>
            <strong>风险与交易分析</strong>
          </div>
        </div>
        <div className="quant-analysis-grid">
          <div>
            <span>年化波动</span>
            <strong>{percent(analytics.risk_stats.volatility)}</strong>
          </div>
          <div>
            <span>下行波动</span>
            <strong>{percent(analytics.risk_stats.downside_volatility)}</strong>
          </div>
          <div>
            <span>Calmar</span>
            <strong>{analytics.risk_stats.calmar.toFixed(2)}</strong>
          </div>
          <div>
            <span>最好 / 最差单日</span>
            <strong>{percent(analytics.risk_stats.best_day)} / {percent(analytics.risk_stats.worst_day)}</strong>
          </div>
          <div>
            <span>平均持仓数</span>
            <strong>{analytics.risk_stats.avg_position_count.toFixed(1)}</strong>
          </div>
          <div>
            <span>最大连续亏损</span>
            <strong>{analytics.trade_stats.max_consecutive_losses}</strong>
          </div>
          <div>
            <span>平均盈利 / 亏损</span>
            <strong>{money(analytics.trade_stats.avg_win)} / {money(analytics.trade_stats.avg_loss)}</strong>
          </div>
          <div>
            <span>平均持有天数</span>
            <strong>{analytics.trade_stats.avg_holding_days.toFixed(1)}</strong>
          </div>
        </div>
      </section>

      <section className="training-board">
        <div className="section-title">
          <div>
            <span>FACTOR EXPLAIN</span>
            <strong>因子贡献与月度收益</strong>
          </div>
        </div>
        <div className="quant-split">
          <div className="quant-factor-rank">
            {analytics.factor_contributions.map((item) => (
              <div key={item.code}>
                <span>{item.name}</span>
                <strong>{item.contribution.toFixed(4)}</strong>
                <small>权重 {item.weight.toFixed(2)} · 均值 {item.avg_value.toFixed(4)}</small>
              </div>
            ))}
          </div>
          <div className="quant-month-table">
            {analytics.monthly_returns.map((item) => (
              <div key={item.month}>
                <span>{item.month}</span>
                <strong className={item.return_rate >= 0 ? 'rise-text' : 'fall-text'}>{percent(item.return_rate)}</strong>
                <small>{item.trade_count} 笔 · 胜率 {percent(item.win_rate)}</small>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="training-board">
        <div className="section-title">
          <div>
            <span>DATA QA</span>
            <strong>数据覆盖与回测可靠性</strong>
          </div>
        </div>
        <div className="quant-analysis-grid compact">
          <div>
            <span>交易日</span>
            <strong>{analytics.data_quality.trade_days}</strong>
          </div>
          <div>
            <span>覆盖证券</span>
            <strong>{analytics.data_quality.securities_seen}</strong>
          </div>
          <div>
            <span>价格异常交易</span>
            <strong>{analytics.data_quality.missing_price_trades}</strong>
          </div>
          <div>
            <span>基准可用</span>
            <strong>{analytics.data_quality.benchmark_available ? '是' : '否'}</strong>
          </div>
        </div>
      </section>
    </>
  )
}

function money(value: number | string | null | undefined) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '-'
  return Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function percent(value: number) {
  return `${(value * 100).toFixed(2)}%`
}

function lastBenchmark(detail: QuantBacktestDetail) {
  return detail.analytics.benchmark.at(-1) ?? {
    trade_date: '',
    strategy_return: 0,
    benchmark_return: 0,
    excess_return: 0,
  }
}

function summarizeReason(reason: string) {
  if (!reason.includes('factors=')) return reason
  const score = reason.match(/score=([-0-9.]+)/)?.[1]
  return score ? `score ${score}` : '因子买入'
}

function readError(err: unknown) {
  return err instanceof Error ? err.message : String(err)
}
