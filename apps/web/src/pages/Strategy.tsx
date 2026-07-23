import { useState } from 'react'
import { getIngestTasks } from '../api/client'
import type { IngestTaskLog } from '../api/types'
import { ErrorBox, LoadingSpinner } from '../components/EmotionBadge'

const STATUS_COLORS: Record<string, string> = {
  SUCCESS: 'var(--fall)',
  FAILED: 'var(--rise)',
  RUNNING: '#d97706',
  PENDING: 'var(--muted)',
}

export function Strategy() {
  const [tasks, setTasks] = useState<IngestTaskLog[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function fetchTasks() {
    setLoading(true)
    setError('')
    try {
      const data = await getIngestTasks()
      setTasks(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  if (tasks.length === 0 && !loading && !error) {
    fetchTasks()
  }

  return (
    <div>
      <section className="panel-heading">
        <div>
          <p className="eyebrow">DATA & STRATEGY</p>
          <h2>策略与数据</h2>
          <p>采集任务日志、策略版本、数据质量</p>
        </div>
        <button
          type="button"
          onClick={fetchTasks}
          style={{
            padding: '8px 14px',
            cursor: 'pointer',
            background: 'var(--accent)',
            color: '#fff',
            borderRadius: '8px',
            fontWeight: 600,
            fontSize: '13px',
          }}
        >
          刷新
        </button>
      </section>

      {error && <ErrorBox message={error} />}
      {loading && <LoadingSpinner text="加载任务日志..." />}

      {!loading && (
        <>
          {/* Ingest Tasks */}
          <div
            style={{
              background: 'var(--surface)',
              border: '1px solid var(--border)',
              borderRadius: '12px',
              padding: '17px',
              boxShadow: 'var(--shadow)',
            }}
          >
            <div className="section-title">
              <div>
                <span>采集任务日志</span>
                <strong>{tasks.length} 条记录</strong>
              </div>
              <span className="tag">M1</span>
            </div>
            <div style={{ marginTop: '12px', overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px' }}>
                <thead>
                  <tr style={{ borderBottom: '2px solid var(--border)' }}>
                    <th style={th}>任务类型</th>
                    <th style={th}>数据源</th>
                    <th style={th}>状态</th>
                    <th style={th}>总数</th>
                    <th style={th}>写入</th>
                    <th style={th}>跳过</th>
                    <th style={th}>开始时间</th>
                    <th style={th}>结束时间</th>
                  </tr>
                </thead>
                <tbody>
                  {tasks.slice(0, 20).map((t) => (
                    <tr key={t.id} style={{ borderBottom: '1px solid var(--border)' }}>
                      <td style={td}>{t.task_type}</td>
                      <td style={td}>{t.provider_name}</td>
                      <td style={td}>
                        <span style={{ color: STATUS_COLORS[t.status] ?? 'var(--muted)', fontWeight: 600 }}>
                          {t.status}
                        </span>
                      </td>
                      <td style={td}>{t.total}</td>
                      <td style={td}>{t.upserted}</td>
                      <td style={td}>{t.skipped}</td>
                      <td style={td}>{t.started_at?.slice(0, 19) ?? '-'}</td>
                      <td style={td}>{t.finished_at?.slice(0, 19) ?? '-'}</td>
                    </tr>
                  ))}
                  {tasks.length === 0 && (
                    <tr>
                      <td colSpan={8} style={{ ...td, textAlign: 'center', padding: '20px' }}>
                        暂无采集任务日志
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Strategy versions */}
          <div
            style={{
              marginTop: '12px',
              background: 'var(--surface)',
              border: '1px solid var(--border)',
              borderRadius: '12px',
              padding: '17px',
              boxShadow: 'var(--shadow)',
            }}
          >
            <div className="section-title">
              <div>
                <span>策略定义</span>
                <strong>当前版本</strong>
              </div>
              <span className="tag">M3</span>
            </div>
            <div style={{ marginTop: '14px', display: 'grid', gap: '8px' }}>
              {[
                { name: '首板策略', type: 'FIRST_BOARD', version: 'v1.0', rules: '主板范围 · 价格≤50 · 非ST · 首次封板 · 换手>3%' },
                { name: '二进三', type: 'TWO_INTO_THREE', version: 'v1.0', rules: '二板身份 · 连续涨停 · 板块地位 · 梯队完整' },
                { name: '龙头观察', type: 'DRAGON_LEADER', version: 'v1.0', rules: '高度 · 辨识度 · 先手 · 板块带动 · 换手质量' },
              ].map((s) => (
                <div
                  key={s.type}
                  style={{
                    padding: '12px',
                    borderRadius: '8px',
                    background: 'var(--surface-muted)',
                    border: '1px solid #e7ebf2',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <strong style={{ fontSize: '13px' }}>{s.name}</strong>
                    <span
                      style={{
                        padding: '2px 6px',
                        borderRadius: '3px',
                        fontSize: '10px',
                        background: 'var(--accent-soft)',
                        color: 'var(--accent)',
                      }}
                    >
                      {s.version}
                    </span>
                  </div>
                  <p style={{ marginTop: '6px', fontSize: '11px', color: 'var(--muted)', lineHeight: 1.5 }}>
                    {s.rules}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  )
}

const th: React.CSSProperties = { textAlign: 'left', padding: '8px 10px', color: 'var(--muted)', fontWeight: 600, fontSize: '11px' }
const td: React.CSSProperties = { padding: '8px 10px', color: 'var(--text)' }
