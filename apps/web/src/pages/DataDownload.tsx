import { useEffect, useMemo, useState } from 'react'
import {
  cancelDataDownloadTask,
  createDataDownloadTask,
  deleteDataDownloadTask,
  getDataCoverage,
  getDataDownloadTaskDetail,
  getDataDownloadTasks,
  resumeDataDownloadTask,
  retryFailedDataDownloadTask,
} from '../api/client'
import type {
  DataCoverage,
  DataDownloadTask,
  DataDownloadTaskDetail,
  DownloadDataKind,
  DownloadTaskStatus,
} from '../api/types'
import { ErrorBox, LoadingSpinner, MetricCard } from '../components/EmotionBadge'

const dataKinds: { value: DownloadDataKind; label: string }[] = [
  { value: 'all', label: '全部数据' },
  { value: 'securities', label: '证券列表' },
  { value: 'calendar', label: '交易日历' },
  { value: 'bars', label: 'K线行情' },
  { value: 'snapshots', label: '市场快照' },
]

const periods = ['daily', '60m', '15m', '5m']
const beijingTimeZone = 'Asia/Shanghai'

const statusLabel: Record<DownloadTaskStatus, string> = {
  pending: '等待',
  running: '运行中',
  paused: '已暂停',
  success: '成功',
  failed: '失败',
  cancelled: '已停止',
}

function todayText() {
  return formatBeijingDateInput(new Date())
}

function yearAgoText() {
  const value = new Date()
  value.setFullYear(value.getFullYear() - 1)
  return formatBeijingDateInput(value)
}

function splitCodes(value: string) {
  return value
    .split(/[\s,，;；]+/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function parseJsonList(value: string) {
  try {
    const parsed = JSON.parse(value)
    return Array.isArray(parsed) ? parsed.map(String) : []
  } catch {
    return []
  }
}

function percent(value: number) {
  return `${Math.round(Math.min(1, Math.max(0, value)) * 100)}%`
}

function formatBeijingDateTime(value: string | null) {
  if (!value) return '-'
  const normalized = /(?:Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`
  const date = new Date(normalized)
  if (Number.isNaN(date.getTime())) return value.replace('T', ' ').slice(0, 19)
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: beijingTimeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date).replace(/\//g, '-')
}

function formatBarDate(value: string | null) {
  if (!value) return '-'
  return value.slice(0, 10)
}

function formatBeijingDateInput(value: Date) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: beijingTimeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(value)
  const pick = (type: string) => parts.find((part) => part.type === type)?.value ?? ''
  return `${pick('year')}-${pick('month')}-${pick('day')}`
}

function taskCanResume(task: DataDownloadTask) {
  return task.resume_enabled && !['running', 'pending', 'success'].includes(task.status)
}

function taskCanStop(task: DataDownloadTask) {
  return task.status === 'running' || task.status === 'pending'
}

function taskCanRetry(task: DataDownloadTask, detail: DataDownloadTaskDetail | null) {
  return task.status !== 'running' && (task.failed_items > 0 || (detail?.failed_codes.length ?? 0) > 0)
}

export function DataDownload() {
  const [name, setName] = useState('最近一年真实数据下载')
  const [providerName, setProviderName] = useState('tushare')
  const [dataKind, setDataKind] = useState<DownloadDataKind>('all')
  const [period, setPeriod] = useState('daily')
  const [recentYear, setRecentYear] = useState(true)
  const [startDate, setStartDate] = useState(yearAgoText())
  const [endDate, setEndDate] = useState(todayText())
  const [codesText, setCodesText] = useState('')
  const [incremental, setIncremental] = useState(true)
  const [resumeEnabled, setResumeEnabled] = useState(true)
  const [forceRefresh, setForceRefresh] = useState(false)
  const [tasks, setTasks] = useState<DataDownloadTask[]>([])
  const [coverage, setCoverage] = useState<DataCoverage[]>([])
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(null)
  const [detail, setDetail] = useState<DataDownloadTaskDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [detailLoading, setDetailLoading] = useState(false)
  const [busyTaskId, setBusyTaskId] = useState<number | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const activeTask = tasks.find((task) => task.status === 'running') ?? tasks[0] ?? null
  const selectedTask = tasks.find((task) => task.id === selectedTaskId) ?? activeTask

  const totals = useMemo(() => {
    return tasks.reduce(
      (acc, task) => ({
        rows: acc.rows + task.total_rows,
        upserted: acc.upserted + task.upserted_rows,
        failed: acc.failed + task.failed_items,
      }),
      { rows: 0, upserted: 0, failed: 0 },
    )
  }, [tasks])

  async function reload() {
    const [nextTasks, nextCoverage] = await Promise.all([
      getDataDownloadTasks(),
      getDataCoverage(period),
    ])
    setTasks(nextTasks)
    setCoverage(nextCoverage)
    if (!selectedTaskId && nextTasks[0]) setSelectedTaskId(nextTasks[0].id)
  }

  async function loadDetail(taskId: number | null) {
    if (!taskId) {
      setDetail(null)
      return
    }
    setDetailLoading(true)
    try {
      setDetail(await getDataDownloadTaskDetail(taskId))
    } finally {
      setDetailLoading(false)
    }
  }

  useEffect(() => {
    async function initialLoad() {
      try {
        await reload()
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err))
      } finally {
        setLoading(false)
      }
    }
    void initialLoad()
    const timer = window.setInterval(() => {
      void reload().catch(() => undefined)
      void loadDetail(selectedTaskId).catch(() => undefined)
    }, 5000)
    return () => window.clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [period, selectedTaskId])

  useEffect(() => {
    void loadDetail(selectedTask?.id ?? null).catch((err) => {
      setError(err instanceof Error ? err.message : String(err))
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedTask?.id])

  async function submitTask() {
    setSubmitting(true)
    setError('')
    try {
      const task = await createDataDownloadTask({
        name,
        provider_name: providerName,
        data_kind: dataKind,
        period,
        start_date: recentYear ? null : startDate,
        end_date: recentYear ? null : endDate,
        recent_year: recentYear,
        codes: splitCodes(codesText),
        incremental,
        resume_enabled: resumeEnabled,
        force_refresh: forceRefresh,
      })
      setSelectedTaskId(task.id)
      await reload()
      await loadDetail(task.id)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSubmitting(false)
    }
  }

  async function runTaskAction(taskId: number, action: () => Promise<unknown>) {
    setBusyTaskId(taskId)
    setError('')
    try {
      await action()
      await reload()
      await loadDetail(taskId)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusyTaskId(null)
    }
  }

  async function removeTask(taskId: number) {
    if (!window.confirm(`确定删除下载任务 #${taskId}？日志会一起删除，已入库的行情数据不会删除。`)) return
    setBusyTaskId(taskId)
    setError('')
    try {
      await deleteDataDownloadTask(taskId)
      if (selectedTaskId === taskId) {
        setSelectedTaskId(null)
        setDetail(null)
      }
      await reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusyTaskId(null)
    }
  }

  if (loading) return <LoadingSpinner text="正在加载下载任务..." />

  return (
    <section>
      <div className="panel-heading">
        <div>
          <h2>数据下载</h2>
          <p>真实数据源下载工作台：支持最近一年、区间下载、增量更新、断点续传、错误重传、停止、删除和任务日志。</p>
        </div>
        <button className="primary-action" type="button" onClick={() => void reload()}>
          刷新状态
        </button>
      </div>

      {error && <ErrorBox message={error} />}

      <div className="metric-grid">
        <MetricCard label="任务数" value={tasks.length} sub="历史下载批次" />
        <MetricCard label="已写入" value={totals.upserted} sub={`${totals.rows} 行扫描`} tone="rise" />
        <MetricCard label="失败项" value={totals.failed} sub="任务或代码级错误" tone={totals.failed ? 'fall' : 'neutral'} />
        <MetricCard label="覆盖股票" value={coverage.length} sub={`${period} 周期`} />
      </div>

      <div className="download-layout">
        <form
          className="download-form"
          onSubmit={(event) => {
            event.preventDefault()
            void submitTask()
          }}
        >
          <div className="section-title">
            <div>
              <span>DOWNLOAD TASK</span>
              <strong>创建下载任务</strong>
            </div>
            <span className="tag">{providerName}</span>
          </div>

          <label>
            任务名称
            <input value={name} onChange={(event) => setName(event.target.value)} />
          </label>

          <div className="download-form-row">
            <label>
              数据源
              <select value={providerName} onChange={(event) => setProviderName(event.target.value)}>
                <option value="tushare">tushare</option>
                <option value="akshare">akshare</option>
              </select>
            </label>
            <label>
              数据类型
              <select
                value={dataKind}
                onChange={(event) => setDataKind(event.target.value as DownloadDataKind)}
              >
                {dataKinds.map((item) => (
                  <option key={item.value} value={item.value}>{item.label}</option>
                ))}
              </select>
            </label>
            <label>
              周期
              <select value={period} onChange={(event) => setPeriod(event.target.value)}>
                {periods.map((item) => (
                  <option key={item} value={item}>{item}</option>
                ))}
              </select>
            </label>
          </div>

          <div className="download-switches">
            <label>
              <input
                type="checkbox"
                checked={recentYear}
                onChange={(event) => setRecentYear(event.target.checked)}
              />
              最近一年
            </label>
            <label>
              <input
                type="checkbox"
                checked={incremental}
                onChange={(event) => setIncremental(event.target.checked)}
              />
              增量下载
            </label>
            <label>
              <input
                type="checkbox"
                checked={resumeEnabled}
                onChange={(event) => setResumeEnabled(event.target.checked)}
              />
              断点续传
            </label>
            <label>
              <input
                type="checkbox"
                checked={forceRefresh}
                onChange={(event) => setForceRefresh(event.target.checked)}
              />
              强制刷新
            </label>
          </div>

          <div className="download-form-row">
            <label>
              开始日期
              <input
                type="date"
                value={startDate}
                disabled={recentYear}
                onChange={(event) => setStartDate(event.target.value)}
              />
            </label>
            <label>
              结束日期
              <input
                type="date"
                value={endDate}
                disabled={recentYear}
                onChange={(event) => setEndDate(event.target.value)}
              />
            </label>
          </div>

          <label>
            股票代码
            <textarea
              value={codesText}
              onChange={(event) => setCodesText(event.target.value)}
              placeholder="逗号、空格或换行分隔；留空则下载已知 A 股股票池"
            />
          </label>

          <button type="submit" disabled={submitting}>
            {submitting ? '下载中...' : '开始下载'}
          </button>
        </form>

        <div className="download-board">
          <div className="section-title">
            <div>
              <span>TRANSFER STATUS</span>
              <strong>传输状态监控</strong>
            </div>
            <span className="tag">{activeTask ? statusLabel[activeTask.status] : '无任务'}</span>
          </div>

          {activeTask ? (
            <>
              <div className="download-progress">
                <div>
                  <strong>{activeTask.name}</strong>
                  <span>{activeTask.current_item ?? '等待下一项'}</span>
                </div>
                <div className="download-progress-track">
                  <i style={{ width: percent(activeTask.progress) }} />
                </div>
                <small>
                  {activeTask.completed_items}/{activeTask.total_items || '-'} 项，
                  {percent(activeTask.progress)}，{activeTask.rows_per_second.toFixed(1)} 行/秒
                </small>
              </div>

              <div className="download-stat-grid">
                <div><span>扫描行</span><strong>{activeTask.total_rows}</strong></div>
                <div><span>写入行</span><strong>{activeTask.upserted_rows}</strong></div>
                <div><span>跳过行</span><strong>{activeTask.skipped_rows}</strong></div>
                <div><span>失败项</span><strong>{activeTask.failed_items}</strong></div>
              </div>
            </>
          ) : (
            <p className="muted-copy">还没有下载任务。</p>
          )}
        </div>
      </div>

      <div className="download-table-grid">
        <div className="download-board">
          <div className="section-title">
            <div>
              <span>TASKS</span>
              <strong>任务列表</strong>
            </div>
          </div>
          <div className="training-table-wrap">
            <table className="outcome-table">
              <thead>
                <tr>
                  <th>任务</th>
                  <th>状态</th>
                  <th>区间</th>
                  <th>进度</th>
                  <th>写入/跳过</th>
                  <th>更新时间</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((task) => {
                  const errors = parseJsonList(task.errors_json)
                  const selected = selectedTask?.id === task.id
                  return (
                    <tr key={task.id} className={selected ? 'is-selected-row' : undefined}>
                      <td>
                        <strong>#{task.id} {task.name}</strong>
                        <br />
                        <small>{task.provider_name} / {task.data_kind} / {task.period}</small>
                        {errors[0] && <small className="fall-text"> {errors[0]}</small>}
                      </td>
                      <td>{statusLabel[task.status]}</td>
                      <td>{task.start_date} - {task.end_date}</td>
                      <td>{percent(task.progress)}</td>
                      <td>{task.upserted_rows} / {task.skipped_rows}</td>
                      <td>{formatBeijingDateTime(task.updated_at)}</td>
                      <td>
                        <div className="download-actions">
                          <button className="table-action" type="button" onClick={() => setSelectedTaskId(task.id)}>
                            详情
                          </button>
                          <button
                            className="table-action"
                            type="button"
                            disabled={!taskCanResume(task) || busyTaskId === task.id}
                            onClick={() => void runTaskAction(task.id, () => resumeDataDownloadTask(task.id))}
                          >
                            续传
                          </button>
                          <button
                            className="table-action"
                            type="button"
                            disabled={!taskCanRetry(task, selected ? detail : null) || busyTaskId === task.id}
                            onClick={() => void runTaskAction(task.id, () => retryFailedDataDownloadTask(task.id))}
                          >
                            错误重传
                          </button>
                          <button
                            className="table-action danger"
                            type="button"
                            disabled={!taskCanStop(task) || busyTaskId === task.id}
                            onClick={() => void runTaskAction(task.id, () => cancelDataDownloadTask(task.id))}
                          >
                            停止
                          </button>
                          <button
                            className="table-action danger"
                            type="button"
                            disabled={task.status === 'running' || busyTaskId === task.id}
                            onClick={() => void removeTask(task.id)}
                          >
                            删除
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="download-board">
          <div className="section-title">
            <div>
              <span>COVERAGE</span>
              <strong>数据覆盖率</strong>
            </div>
          </div>
          <div className="training-table-wrap compact-table">
            <table className="outcome-table">
              <thead>
                <tr>
                  <th>代码</th>
                  <th>名称</th>
                  <th>首条</th>
                  <th>末条</th>
                  <th>行数</th>
                </tr>
              </thead>
              <tbody>
                {coverage.map((item) => (
                  <tr key={`${item.security_code}-${item.period}`}>
                    <td>{item.security_code}</td>
                    <td>{item.security_name}</td>
                    <td>{formatBarDate(item.first_bar)}</td>
                    <td>{formatBarDate(item.last_bar)}</td>
                    <td>{item.rows}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="download-detail">
        <div className="section-title">
          <div>
            <span>TASK DETAIL</span>
            <strong>任务详情与日志</strong>
          </div>
          <span className="tag">{detailLoading ? '加载中' : selectedTask ? `#${selectedTask.id}` : '未选择'}</span>
        </div>

        {selectedTask && detail ? (
          <>
            <div className="download-detail-grid">
              <div><span>状态</span><strong>{statusLabel[detail.status]}</strong></div>
              <div><span>断点完成</span><strong>{detail.done_codes.length}</strong></div>
              <div><span>失败代码</span><strong>{detail.failed_codes.length}</strong></div>
              <div><span>当前项</span><strong>{detail.current_item ?? '-'}</strong></div>
              <div><span>创建时间</span><strong>{formatBeijingDateTime(detail.created_at)}</strong></div>
              <div><span>开始时间</span><strong>{formatBeijingDateTime(detail.started_at)}</strong></div>
              <div><span>结束时间</span><strong>{formatBeijingDateTime(detail.finished_at)}</strong></div>
              <div><span>速度</span><strong>{detail.rows_per_second.toFixed(1)} 行/秒</strong></div>
            </div>

            <div className="download-detail-split">
              <div>
                <h3>错误与失败项</h3>
                <div className="download-chip-list">
                  {detail.failed_codes.length ? detail.failed_codes.slice(0, 80).map((code) => (
                    <span key={code}>{code}</span>
                  )) : <small>暂无失败代码。</small>}
                </div>
                <ul className="download-error-list">
                  {parseJsonList(detail.errors_json).slice(0, 8).map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h3>最近日志</h3>
                <div className="download-log-list">
                  {detail.logs.map((log) => (
                    <div key={log.id} className={`download-log-row ${log.level}`}>
                      <span>{formatBeijingDateTime(log.created_at)}</span>
                      <strong>{log.item ?? '-'}</strong>
                      <p>{log.message}</p>
                      <small>
                        rows {log.total_rows} / upsert {log.upserted_rows} / skip {log.skipped_rows}
                        {log.error ? ` / ${log.error}` : ''}
                      </small>
                    </div>
                  ))}
                  {!detail.logs.length && <small>暂无日志。</small>}
                </div>
              </div>
            </div>
          </>
        ) : (
          <p className="muted-copy">选择一个任务后查看断点、失败代码、错误信息和传输日志。</p>
        )}
      </div>
    </section>
  )
}

