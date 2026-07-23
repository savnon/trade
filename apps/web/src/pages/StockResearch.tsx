import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getCandidateDetail, getOutcomes } from '../api/client'
import type { CandidateDetail, Outcome } from '../api/types'
import { ErrorBox, LoadingSpinner } from '../components/EmotionBadge'

const SCORE_LABELS: Record<string, string> = {
  market: '市场环境',
  sector: '板块强度',
  position: '市场地位',
  volume_price: '量价结构',
  catalyst: '事件催化',
  surprise: '预期差',
  total: '总分',
}

const STRATEGY_LABELS: Record<string, string> = {
  first_board: '首板策略',
  two_into_three: '二进三',
  dragon_leader: '龙头观察',
}

function parseRecord(value: string): Record<string, number> {
  try {
    const parsed: unknown = JSON.parse(value)
    return parsed && typeof parsed === 'object' ? (parsed as Record<string, number>) : {}
  } catch {
    return {}
  }
}

function parseList(value: string): string[] {
  try {
    const parsed: unknown = JSON.parse(value)
    return Array.isArray(parsed) ? parsed.map(String) : []
  } catch {
    return []
  }
}

function formatReturn(value: number | null): string {
  if (value === null) return '--'
  return `${value > 0 ? '+' : ''}${Number(value).toFixed(2)}%`
}

export function StockResearch() {
  const { candidateId } = useParams()
  const [candidate, setCandidate] = useState<CandidateDetail | null>(null)
  const [outcomes, setOutcomes] = useState<Outcome[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const id = Number(candidateId)
    if (!Number.isInteger(id) || id <= 0) {
      setError('候选编号无效')
      setLoading(false)
      return
    }

    let active = true
    setLoading(true)
    setError('')
    Promise.all([getCandidateDetail(id), getOutcomes(id)])
      .then(([detail, history]) => {
        if (!active) return
        setCandidate(detail)
        setOutcomes(history)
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
  }, [candidateId])

  const scores = useMemo(
    () => (candidate ? parseRecord(candidate.score_json) : {}),
    [candidate],
  )
  const vetoes = useMemo(
    () => (candidate ? parseList(candidate.veto_json) : []),
    [candidate],
  )

  return (
    <div>
      <section className="panel-heading research-heading">
        <div>
          <p className="eyebrow">STOCK RESEARCH</p>
          <h2>{candidate?.security_name ?? '个股研究'}</h2>
          <p>
            {candidate
              ? `${candidate.security_code} · ${candidate.trade_date} · ${STRATEGY_LABELS[candidate.strategy_type]}`
              : '候选事实、透明评分、观察计划与历史表现'}
          </p>
        </div>
        <Link className="back-link" to="/candidates">
          返回候选池
        </Link>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载研究数据..." />}

      {!loading && candidate && (
        <div className="stock-research-grid">
          <section className="research-section score-section">
            <div className="section-title">
              <div>
                <span>规则评分</span>
                <strong>分项依据</strong>
              </div>
              <span className="tag">{candidate.rule_version}</span>
            </div>
            <div className="score-list">
              {Object.entries(scores).map(([key, value]) => (
                <div className="score-item" key={key}>
                  <span>{SCORE_LABELS[key] ?? key}</span>
                  <div className="score-track" aria-hidden="true">
                    <i style={{ width: `${Math.min(100, Math.max(0, value))}%` }} />
                  </div>
                  <strong>{value}</strong>
                </div>
              ))}
              {Object.keys(scores).length === 0 && <p className="muted-copy">暂无评分明细</p>}
            </div>
          </section>

          <section className="research-section">
            <div className="section-title">
              <div>
                <span>研究结论</span>
                <strong>理由与风险</strong>
              </div>
            </div>
            <div className="research-copy">
              <div>
                <span>入选理由</span>
                <p>{candidate.inclusion_reason || '暂无入选理由'}</p>
              </div>
              <div>
                <span>风险否决</span>
                {vetoes.length > 0 ? (
                  <ul>{vetoes.map((item) => <li key={item}>{item}</li>)}</ul>
                ) : (
                  <p>当前规则未触发硬性否决，仍需人工复核。</p>
                )}
              </div>
            </div>
          </section>

          <section className="research-section plan-section">
            <div className="section-title">
              <div>
                <span>次日观察</span>
                <strong>确认与失效条件</strong>
              </div>
            </div>
            {candidate.plan ? (
              <dl className="plan-list">
                <div><dt>确认条件</dt><dd>{candidate.plan.confirm_conditions}</dd></div>
                <div><dt>失效条件</dt><dd>{candidate.plan.invalidation_conditions}</dd></div>
                <div><dt>风险说明</dt><dd>{candidate.plan.risk_notes}</dd></div>
              </dl>
            ) : (
              <p className="muted-copy">该候选暂无次日观察计划。</p>
            )}
          </section>

          <section className="research-section outcome-section">
            <div className="section-title">
              <div>
                <span>表现回写</span>
                <strong>T+1 / T+3 / T+5</strong>
              </div>
              <span className="tag">{outcomes.length} 条</span>
            </div>
            {outcomes.length > 0 ? (
              <div className="outcome-table-wrap">
                <table className="outcome-table">
                  <thead><tr><th>周期</th><th>开盘</th><th>最高</th><th>收盘</th><th>可成交</th></tr></thead>
                  <tbody>
                    {outcomes.map((item) => (
                      <tr key={item.id}>
                        <td>{item.t_label}</td>
                        <td className={(item.open_return ?? 0) >= 0 ? 'rise-text' : 'fall-text'}>{formatReturn(item.open_return)}</td>
                        <td className={(item.high_return ?? 0) >= 0 ? 'rise-text' : 'fall-text'}>{formatReturn(item.high_return)}</td>
                        <td className={(item.close_return ?? 0) >= 0 ? 'rise-text' : 'fall-text'}>{formatReturn(item.close_return)}</td>
                        <td>{item.is_tradable ? '是' : '否'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="muted-copy">尚未到达回写日期，或对应交易日行情尚未入库。</p>
            )}
          </section>
        </div>
      )}
    </div>
  )
}
