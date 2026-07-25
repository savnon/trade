import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getCandidates, getCandidateDetail, getReviewDates, runMarketReview, triggerStrategyRun } from '../api/client'
import type { Candidate, CandidateDetail, StrategyType } from '../api/types'
import { ErrorBox, LoadingSpinner } from '../components/EmotionBadge'
import { getLocalDateString } from '../utils/date'

const STRATEGY_LABELS: Record<string, string> = {
  first_board: '首板策略',
  two_into_three: '二进三',
  dragon_leader: '龙头观察',
}

const STATUS_LABELS: Record<string, string> = {
  active: '观察中',
  confirmed: '已确认',
  failed: '已否决',
  archived: '已归档',
}

export function CandidatePool() {
  const navigate = useNavigate()
  const [date, setDate] = useState('')
  const [strategy, setStrategy] = useState('')
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState<CandidateDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [running, setRunning] = useState(false)
  const autoPreparedDates = useRef(new Set<string>())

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

  async function fetchCandidates() {
    if (!date) return
    setLoading(true)
    setError('')
    try {
      const params = strategy ? { strategy_type: strategy } : undefined
      const data = await getCandidates(date, params)
      if (data.length === 0 && !strategy && !autoPreparedDates.current.has(date)) {
        autoPreparedDates.current.add(date)
        await prepareCandidates(date)
        const prepared = await getCandidates(date, params)
        setCandidates(prepared)
      } else {
        setCandidates(data)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void fetchCandidates()
    setSelected(null)
    // fetchCandidates is intentionally scoped to the selected filters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [date, strategy])

  async function showDetail(id: number) {
    setDetailLoading(true)
    setError('')
    try {
      const detail = await getCandidateDetail(id)
      setSelected(detail)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setDetailLoading(false)
    }
  }

  async function runAllStrategies() {
    setRunning(true)
    setError('')
    try {
      await prepareCandidates(date)
      await fetchCandidates()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setRunning(false)
    }
  }

  async function prepareCandidates(tradeDate: string) {
    const types: StrategyType[] = ['first_board', 'two_into_three', 'dragon_leader']
    await runMarketReview(tradeDate)
    for (const t of types) {
      await triggerStrategyRun({ strategy_type: t, trade_date: tradeDate })
    }
  }

  function parseScore(scoreJson: string): Record<string, number> {
    try {
      return JSON.parse(scoreJson)
    } catch {
      return {}
    }
  }

  function parseVeto(vetoJson: string): string[] {
    try {
      const v = JSON.parse(vetoJson)
      return Array.isArray(v) ? v : [String(v)]
    } catch {
      return []
    }
  }

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">CANDIDATE POOL</p>
          <h2>候选池</h2>
          <p>规则筛选 · 透明评分 · 风险否决</p>
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
          <input
            type="date"
            value={date}
            onChange={(e) => {
              setDate(e.target.value)
              setCandidates([])
            }}
            style={{
              padding: '8px 10px',
              border: '1px solid var(--border)',
              borderRadius: '8px',
              fontSize: '13px',
            }}
          />
          <select
            value={strategy}
            onChange={(e) => {
              setStrategy(e.target.value)
              setCandidates([])
            }}
            style={{
              padding: '8px 10px',
              border: '1px solid var(--border)',
              borderRadius: '8px',
              fontSize: '13px',
            }}
          >
            <option value="">全部策略</option>
            <option value="first_board">首板策略</option>
            <option value="two_into_three">二进三</option>
            <option value="dragon_leader">龙头观察</option>
          </select>
          <button
            type="button"
            onClick={runAllStrategies}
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
            {running ? '运行中...' : '运行策略'}
          </button>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载候选数据..." />}

      {!loading && (
        <div className="candidate-layout">
          {/* Candidate List */}
          <div>
            {candidates.length === 0 ? (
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
                <p style={{ fontSize: '14px' }}>暂无候选</p>
                <p style={{ fontSize: '12px', marginTop: '6px' }}>
                  请确认已执行复盘和策略运行
                </p>
              </div>
            ) : (
              <div style={{ display: 'grid', gap: '8px' }}>
                {candidates.map((c) => {
                  const scores = parseScore(c.score_json)
                  const vetos = parseVeto(c.veto_json)
                  const totalScore =
                    scores.total ??
                    Object.entries(scores)
                      .filter(([dimension]) => dimension !== 'total')
                      .reduce((sum, [, value]) => sum + value, 0)
                  return (
                    <button
                      type="button"
                      key={c.id}
                      onClick={() => showDetail(c.id)}
                      style={{
                        padding: '14px',
                        background: 'var(--surface)',
                        border: '1px solid var(--border)',
                        borderRadius: '10px',
                        cursor: 'pointer',
                        boxShadow: 'var(--shadow)',
                        transition: 'transform 0.15s',
                      }}
                      className="candidate-row"
                    >
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'flex-start',
                        }}
                      >
                        <div>
                          <span style={{ fontWeight: 700, fontSize: '14px' }}>
                            {c.security_name}
                          </span>
                          <span
                            style={{
                              marginLeft: '8px',
                              color: 'var(--muted)',
                              fontSize: '12px',
                            }}
                          >
                            {c.security_code}
                          </span>
                          <span
                            style={{
                              marginLeft: '8px',
                              padding: '2px 6px',
                              borderRadius: '3px',
                              fontSize: '10px',
                              background: 'var(--accent-soft)',
                              color: 'var(--accent)',
                            }}
                          >
                            {STRATEGY_LABELS[c.strategy_type] ?? c.strategy_type}
                          </span>
                        </div>
                        <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                          <span
                            style={{
                              padding: '2px 8px',
                              borderRadius: '4px',
                              fontSize: '11px',
                              fontWeight: 700,
                              background:
                                c.status === 'confirmed'
                                  ? 'var(--fall-soft)'
                                  : c.status === 'failed'
                                    ? 'var(--rise-soft)'
                                    : '#f0f3f8',
                              color:
                                c.status === 'confirmed'
                                  ? 'var(--fall)'
                                  : c.status === 'failed'
                                    ? 'var(--rise)'
                                    : 'var(--muted)',
                            }}
                          >
                            {STATUS_LABELS[c.status] ?? c.status}
                          </span>
                          <span
                            style={{
                              fontWeight: 800,
                              fontSize: '18px',
                              color: 'var(--accent)',
                            }}
                          >
                            {totalScore}
                          </span>
                        </div>
                      </div>

                      {/* Score breakdown */}
                      <div
                        style={{
                          display: 'flex',
                          gap: '12px',
                          marginTop: '8px',
                          fontSize: '11px',
                          color: 'var(--muted)',
                        }}
                      >
                        {Object.entries(scores).map(([dim, val]) => (
                          <span key={dim}>
                            {dim}: <strong style={{ color: 'var(--text)' }}>{val}</strong>
                          </span>
                        ))}
                      </div>

                      {/* Veto indicators */}
                      {vetos.length > 0 && (
                        <div
                          style={{
                            marginTop: '6px',
                            display: 'flex',
                            gap: '4px',
                            flexWrap: 'wrap',
                          }}
                        >
                          {vetos.map((v, i) => (
                            <span
                              key={i}
                              style={{
                                padding: '1px 6px',
                                borderRadius: '3px',
                                fontSize: '10px',
                                background: 'var(--rise-soft)',
                                color: 'var(--rise)',
                              }}
                            >
                              否决: {v}
                            </span>
                          ))}
                        </div>
                      )}

                      <p
                        style={{
                          marginTop: '6px',
                          fontSize: '11px',
                          color: 'var(--muted)',
                          lineHeight: 1.5,
                        }}
                      >
                        {c.inclusion_reason}
                      </p>
                    </button>
                  )
                })}
              </div>
            )}
          </div>

          {/* Detail Panel */}
          <aside
            style={{
              background: 'var(--surface)',
              border: '1px solid var(--border)',
              borderRadius: '12px',
              padding: '16px',
              boxShadow: 'var(--shadow)',
              maxHeight: 'calc(100vh - 200px)',
              overflow: 'auto',
            }}
          >
            {detailLoading && <LoadingSpinner text="加载详情..." />}
            {!detailLoading && !selected && (
              <div style={{ color: 'var(--muted)', fontSize: '13px', textAlign: 'center', padding: '20px' }}>
                点击左侧候选查看详情
              </div>
            )}
            {selected && !detailLoading && (
              <div>
                <div style={{ marginBottom: '12px' }}>
                  <span style={{ fontWeight: 700, fontSize: '15px' }}>
                    {selected.security_name}
                  </span>
                  <span style={{ marginLeft: '8px', color: 'var(--muted)', fontSize: '12px' }}>
                    {selected.security_code}
                  </span>
                </div>

                {/* Score table */}
                <div style={{ marginBottom: '16px' }}>
                  <p style={{ fontSize: '10px', color: 'var(--muted)', fontWeight: 700 }}>
                    分项评分
                  </p>
                  <table style={{ width: '100%', fontSize: '12px', marginTop: '6px' }}>
                    <tbody>
                      {Object.entries(parseScore(selected.score_json)).map(([dim, val]) => (
                        <tr key={dim}>
                          <td style={{ padding: '3px 0', color: 'var(--muted)' }}>{dim}</td>
                          <td style={{ textAlign: 'right', fontWeight: 600 }}>{val}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* Veto */}
                {parseVeto(selected.veto_json).length > 0 && (
                  <div style={{ marginBottom: '16px' }}>
                    <p
                      style={{
                        fontSize: '10px',
                        color: 'var(--rise)',
                        fontWeight: 700,
                      }}
                    >
                      风险否决
                    </p>
                    <ul style={{ margin: '4px 0 0', paddingLeft: '16px', fontSize: '12px' }}>
                      {parseVeto(selected.veto_json).map((v, i) => (
                        <li key={i} style={{ color: 'var(--rise)' }}>
                          {v}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Inclusion reason */}
                <div style={{ marginBottom: '12px' }}>
                  <p style={{ fontSize: '10px', color: 'var(--muted)', fontWeight: 700 }}>
                    入选理由
                  </p>
                  <p
                    style={{
                      fontSize: '12px',
                      marginTop: '4px',
                      lineHeight: 1.6,
                      color: '#4d5c80',
                    }}
                  >
                    {selected.inclusion_reason}
                  </p>
                </div>

                {/* Trade Plan */}
                {selected.plan && (
                  <div
                    style={{
                      padding: '12px',
                      borderRadius: '8px',
                      background: 'var(--accent-soft)',
                    }}
                  >
                    <p
                      style={{
                        fontSize: '10px',
                        color: 'var(--accent)',
                        fontWeight: 700,
                      }}
                    >
                      次日交易计划
                    </p>
                    <div style={{ marginTop: '8px', fontSize: '12px', lineHeight: 1.6 }}>
                      <p>
                        <strong>确认条件：</strong>
                        {selected.plan.confirm_conditions}
                      </p>
                      <p style={{ marginTop: '6px' }}>
                        <strong>失效条件：</strong>
                        {selected.plan.invalidation_conditions}
                      </p>
                      <p style={{ marginTop: '6px' }}>
                        <strong>风险说明：</strong>
                        {selected.plan.risk_notes}
                      </p>
                    </div>
                  </div>
                )}

                {/* Rule version */}
                <p
                  style={{
                    marginTop: '12px',
                    fontSize: '10px',
                    color: 'var(--muted)',
                  }}
                >
                  规则版本: {selected.rule_version}
                </p>
                <button
                  type="button"
                  className="research-link"
                  onClick={() => navigate(`/research/${selected.id}`)}
                >
                  打开完整研究页
                </button>
                <button
                  type="button"
                  className="research-link secondary"
                  onClick={() =>
                    navigate(
                      `/training?code=${selected.security_code}&date=${selected.trade_date}&candidate=${selected.id}&start=1`,
                    )
                  }
                >
                  训练该候选
                </button>
              </div>
            )}
          </aside>
        </div>
      )}
    </div>
  )
}
