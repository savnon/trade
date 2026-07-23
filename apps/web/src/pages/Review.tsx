import { useState } from 'react'
import { getStrategyStats } from '../api/client'
import type { StrategyStats as StrategyStatsType } from '../api/types'
import { ErrorBox, LoadingSpinner } from '../components/EmotionBadge'

export function Review() {
  const [stats, setStats] = useState<StrategyStatsType[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function fetchStats() {
    setLoading(true)
    setError('')
    try {
      const data = await getStrategyStats()
      setStats(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  if (stats.length === 0 && !loading && !error) {
    fetchStats()
  }

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">REVIEW & ANALYTICS</p>
          <h2>复盘统计</h2>
          <p>策略表现、胜率、盈亏比、可成交率</p>
        </div>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载统计数据..." />}

      {!loading && stats.length === 0 && !error && (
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
          <p style={{ fontSize: '14px' }}>暂无统计数据</p>
          <p style={{ fontSize: '12px', marginTop: '6px' }}>
            需要回写 T+1/T+3/T+5 表现数据后生成统计（M5 功能）
          </p>
        </div>
      )}

      {!loading && stats.length > 0 && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: '12px' }}>
          {stats.map((s) => (
            <div
              key={s.strategy_type}
              style={{
                padding: '16px',
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: '12px',
                boxShadow: 'var(--shadow)',
              }}
            >
              <div style={{ marginBottom: '12px' }}>
                <strong style={{ fontSize: '15px' }}>{s.strategy_type}</strong>
                <span style={{ marginLeft: '8px', fontSize: '11px', color: 'var(--muted)' }}>
                  样本 {s.sample_size} 笔
                </span>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px', fontSize: '12px' }}>
                <StatItem label="胜率" value={`${(s.win_rate * 100).toFixed(1)}%`} tone={s.win_rate >= 0.5 ? 'rise' : 'fall'} />
                <StatItem label="盈亏比" value={s.profit_loss_ratio.toFixed(2)} />
                <StatItem label="平均盈利" value={`${s.avg_profit.toFixed(2)}%`} tone="rise" />
                <StatItem label="平均亏损" value={`${s.avg_loss.toFixed(2)}%`} tone="fall" />
                <StatItem label="最大回撤" value={`${s.max_drawdown.toFixed(2)}%`} tone="fall" />
                <StatItem label="可成交率" value={`${(s.tradable_rate * 100).toFixed(1)}%`} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function StatItem({ label, value, tone = 'neutral' }: { label: string; value: string; tone?: 'rise' | 'fall' | 'neutral' }) {
  const color = tone === 'rise' ? 'var(--rise)' : tone === 'fall' ? 'var(--fall)' : 'var(--text)'
  return (
    <div style={{ padding: '8px', borderRadius: '6px', background: 'var(--surface-muted)' }}>
      <span style={{ display: 'block', fontSize: '10px', color: 'var(--muted)' }}>{label}</span>
      <strong style={{ fontSize: '16px', color }}>{value}</strong>
    </div>
  )
}
