import { useEffect, useMemo, useState } from 'react'
import {
  getDatabaseSourceConfig,
  getAIModelConfig,
  saveDatabaseSourceConfig,
  saveAIModelConfig,
  testDatabaseSourceConfig,
  testAIModelConfig,
} from '../api/client'
import type {
  AIModelConfig,
  AIModelConfigTestResponse,
  DatabaseSourceConfig,
  DatabaseSourceConfigTestResponse,
} from '../api/types'
import { ErrorBox, LoadingSpinner, MetricCard } from '../components/EmotionBadge'

const providerOptions = [
  { value: 'openai-compatible', label: 'OpenAI Compatible', baseUrl: 'https://api.openai.com/v1', model: 'gpt-4o-mini' },
  { value: 'deepseek', label: 'DeepSeek', baseUrl: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
  { value: 'qwen', label: '通义千问', baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
  { value: 'kimi', label: 'Kimi', baseUrl: 'https://api.moonshot.cn/v1', model: 'moonshot-v1-8k' },
  { value: 'siliconflow', label: '硅基流动', baseUrl: 'https://api.siliconflow.cn/v1', model: 'deepseek-ai/DeepSeek-V3' },
  { value: 'ollama', label: 'Ollama 本地', baseUrl: 'http://127.0.0.1:11434/v1', model: 'qwen2.5:7b' },
]

function emptyForm(): AIModelConfig {
  const now = new Date().toISOString()
  return {
    id: 1,
    provider: 'openai-compatible',
    base_url: 'https://api.deepseek.com/v1',
    model: 'deepseek-chat',
    api_key_masked: null,
    has_api_key: false,
    temperature: 0.2,
    max_tokens: 2000,
    timeout_seconds: 60,
    enabled: false,
    created_at: now,
    updated_at: now,
  }
}

function emptyDatabaseForm(): DatabaseSourceConfig {
  const now = new Date().toISOString()
  return {
    id: 1,
    engine: 'mysql8',
    host: '127.0.0.1',
    port: 3306,
    database: 'trade',
    username: 'root',
    password_masked: null,
    has_password: false,
    charset: 'utf8mb4',
    connect_timeout_seconds: 5,
    enabled: false,
    sqlalchemy_url_preview: 'mysql+pymysql://root:@127.0.0.1:3306/trade?charset=utf8mb4',
    restart_required: false,
    created_at: now,
    updated_at: now,
  }
}

function formatTime(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date).replace(/\//g, '-')
}

export function Settings() {
  const [form, setForm] = useState<AIModelConfig>(emptyForm())
  const [databaseForm, setDatabaseForm] = useState<DatabaseSourceConfig>(emptyDatabaseForm())
  const [apiKey, setApiKey] = useState('')
  const [databasePassword, setDatabasePassword] = useState('')
  const [clearApiKey, setClearApiKey] = useState(false)
  const [clearDatabasePassword, setClearDatabasePassword] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [savingDatabase, setSavingDatabase] = useState(false)
  const [testing, setTesting] = useState(false)
  const [testingDatabase, setTestingDatabase] = useState(false)
  const [error, setError] = useState('')
  const [savedAt, setSavedAt] = useState('')
  const [databaseSavedAt, setDatabaseSavedAt] = useState('')
  const [testResult, setTestResult] = useState<AIModelConfigTestResponse | null>(null)
  const [databaseTestResult, setDatabaseTestResult] = useState<DatabaseSourceConfigTestResponse | null>(null)

  const selectedProvider = useMemo(
    () => providerOptions.find((item) => item.value === form.provider) ?? providerOptions[0],
    [form.provider],
  )

  useEffect(() => {
    async function load() {
      try {
        const [aiConfig, databaseConfig] = await Promise.all([
          getAIModelConfig(),
          getDatabaseSourceConfig(),
        ])
        setForm(aiConfig)
        setDatabaseForm(databaseConfig)
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err))
      } finally {
        setLoading(false)
      }
    }
    void load()
  }, [])

  function patch(next: Partial<AIModelConfig>) {
    setForm((current) => ({ ...current, ...next }))
  }

  function patchDatabase(next: Partial<DatabaseSourceConfig>) {
    setDatabaseForm((current) => ({ ...current, ...next }))
  }

  async function submit() {
    setSaving(true)
    setError('')
    setSavedAt('')
    try {
      const hasUsableKey = clearApiKey ? false : Boolean(apiKey.trim() || form.has_api_key)
      const shouldEnable = Boolean(form.base_url.trim() && form.model.trim() && hasUsableKey)
      const updated = await saveAIModelConfig({
        provider: form.provider,
        base_url: form.base_url,
        model: form.model,
        api_key: apiKey.trim() ? apiKey.trim() : null,
        clear_api_key: clearApiKey,
        temperature: form.temperature,
        max_tokens: form.max_tokens,
        timeout_seconds: form.timeout_seconds,
        enabled: shouldEnable,
      })
      setForm(updated)
      setApiKey('')
      setClearApiKey(false)
      setSavedAt(formatTime(updated.updated_at))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSaving(false)
    }
  }

  async function runTest() {
    setTesting(true)
    setError('')
    setTestResult(null)
    try {
      const result = await testAIModelConfig({
        provider: form.provider,
        base_url: form.base_url,
        model: form.model,
        api_key: apiKey.trim() ? apiKey.trim() : null,
        temperature: form.temperature,
        max_tokens: Math.min(form.max_tokens, 512),
        timeout_seconds: form.timeout_seconds,
      })
      setTestResult(result)
      if (result.success) patch({ enabled: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setTesting(false)
    }
  }

  async function submitDatabase() {
    setSavingDatabase(true)
    setError('')
    setDatabaseSavedAt('')
    try {
      const updated = await saveDatabaseSourceConfig({
        engine: 'mysql8',
        host: databaseForm.host,
        port: databaseForm.port,
        database: databaseForm.database,
        username: databaseForm.username,
        password: databasePassword.trim() ? databasePassword.trim() : null,
        clear_password: clearDatabasePassword,
        charset: databaseForm.charset,
        connect_timeout_seconds: databaseForm.connect_timeout_seconds,
        enabled: databaseForm.enabled,
      })
      setDatabaseForm(updated)
      setDatabasePassword('')
      setClearDatabasePassword(false)
      setDatabaseSavedAt(formatTime(updated.updated_at))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSavingDatabase(false)
    }
  }

  async function runDatabaseTest() {
    setTestingDatabase(true)
    setError('')
    setDatabaseTestResult(null)
    try {
      const result = await testDatabaseSourceConfig({
        engine: 'mysql8',
        host: databaseForm.host,
        port: databaseForm.port,
        database: databaseForm.database,
        username: databaseForm.username,
        password: databasePassword.trim() ? databasePassword.trim() : null,
        charset: databaseForm.charset,
        connect_timeout_seconds: databaseForm.connect_timeout_seconds,
      })
      setDatabaseTestResult(result)
      if (result.success) patchDatabase({ enabled: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setTestingDatabase(false)
    }
  }

  if (loading) return <LoadingSpinner text="正在加载配置..." />

  return (
    <section>
      <div className="panel-heading">
        <div>
          <h2>系统配置</h2>
          <p>配置 MySQL 8 数据源和用于候选股证据分析、交易复盘总结的大模型连接。</p>
        </div>
        <button className="primary-action" type="button" onClick={() => void runTest()} disabled={testing}>
          {testing ? '测试中...' : '测试连接'}
        </button>
      </div>

      {error && <ErrorBox message={error} />}

      <div className="metric-grid">
        <MetricCard label="数据库" value={databaseForm.enabled ? 'MySQL 8' : 'SQLite'} sub={databaseForm.enabled ? databaseForm.host : '当前仍使用本地库'} tone={databaseForm.enabled ? 'rise' : 'neutral'} />
        <MetricCard label="状态" value={form.enabled ? '启用' : '停用'} sub="启用后用于真实 AI 分析" tone={form.enabled ? 'rise' : 'neutral'} />
        <MetricCard label="密钥" value={form.has_api_key ? '已配置' : '未配置'} sub={form.api_key_masked ?? '不会回传完整密钥'} />
        <MetricCard label="模型" value={form.model || '-'} sub={selectedProvider.label} />
      </div>

      <div className="settings-layout">
        <form
          className="settings-card settings-form"
          onSubmit={(event) => {
            event.preventDefault()
            void submitDatabase()
          }}
        >
          <div className="section-title">
            <div>
              <span>DATABASE SOURCE</span>
              <strong>MySQL 8 数据源</strong>
            </div>
            <label className="settings-toggle">
              <input
                type="checkbox"
                checked={databaseForm.enabled}
                onChange={(event) => patchDatabase({ enabled: event.target.checked })}
              />
              启用
            </label>
          </div>

          <div className="settings-row three">
            <label>
              Host
              <input value={databaseForm.host} onChange={(event) => patchDatabase({ host: event.target.value })} />
            </label>
            <label>
              Port
              <input type="number" value={databaseForm.port} onChange={(event) => patchDatabase({ port: Number(event.target.value) })} />
            </label>
            <label>
              Charset
              <input value={databaseForm.charset} onChange={(event) => patchDatabase({ charset: event.target.value })} />
            </label>
          </div>

          <div className="settings-row">
            <label>
              Database
              <input value={databaseForm.database} onChange={(event) => patchDatabase({ database: event.target.value })} />
            </label>
            <label>
              Username
              <input value={databaseForm.username} onChange={(event) => patchDatabase({ username: event.target.value })} />
            </label>
          </div>

          <div className="settings-row">
            <label>
              Password
              <input
                type="password"
                value={databasePassword}
                disabled={clearDatabasePassword}
                onChange={(event) => setDatabasePassword(event.target.value)}
                placeholder={databaseForm.has_password ? '留空保持不变' : '请输入 MySQL 密码'}
              />
            </label>
            <label>
              连接超时秒数
              <input
                type="number"
                min="1"
                max="60"
                value={databaseForm.connect_timeout_seconds}
                onChange={(event) => patchDatabase({ connect_timeout_seconds: Number(event.target.value) })}
              />
            </label>
          </div>

          <label className="settings-check">
            <input
              type="checkbox"
              checked={clearDatabasePassword}
              onChange={(event) => setClearDatabasePassword(event.target.checked)}
            />
            清空已保存的 MySQL 密码
          </label>

          <label>
            SQLAlchemy URL 预览
            <input value={databaseForm.sqlalchemy_url_preview} readOnly />
          </label>

          {databaseForm.restart_required && (
            <p className="settings-warning">
              已启用 MySQL 配置。要让应用实际切换数据库，需要用上面的连接串设置 DATABASE_URL，并执行迁移后重启服务。
            </p>
          )}

          <div className="settings-actions">
            <button type="submit" disabled={savingDatabase}>{savingDatabase ? '保存中...' : '保存 MySQL 配置'}</button>
            <button type="button" disabled={testingDatabase} onClick={() => void runDatabaseTest()}>
              {testingDatabase ? '测试中...' : '测试 MySQL'}
            </button>
            {databaseSavedAt && <span>已保存：{databaseSavedAt}</span>}
          </div>
        </form>

        <aside className="settings-card">
          <div className="section-title">
            <div>
              <span>MYSQL TEST</span>
              <strong>数据源验证</strong>
            </div>
            <span className={`tag ${databaseTestResult?.success ? 'rise-tag' : ''}`}>
              {databaseTestResult ? (databaseTestResult.success ? 'OK' : 'ERROR') : '未测试'}
            </span>
          </div>

          {databaseTestResult ? (
            <div className="settings-test-result">
              <div><span>地址</span><strong>{databaseTestResult.host}:{databaseTestResult.port}</strong></div>
              <div><span>数据库</span><strong>{databaseTestResult.database}</strong></div>
              <div><span>延迟</span><strong>{databaseTestResult.latency_ms} ms</strong></div>
              <div><span>版本</span><strong>{databaseTestResult.server_version ?? '-'}</strong></div>
              <p className={databaseTestResult.success ? 'rise-text' : 'fall-text'}>
                {databaseTestResult.success ? 'MySQL 连接成功。' : databaseTestResult.error}
              </p>
            </div>
          ) : (
            <p className="muted-copy">
              测试会执行 SELECT VERSION()。如果提示缺少 pymysql，需要先安装 MySQL 驱动后再切换数据库。
            </p>
          )}

          <div className="settings-guide">
            <h3>切换步骤</h3>
            <p>保存并测试成功后，把预览连接串作为 DATABASE_URL，运行 alembic upgrade head，再重启应用。当前页面保存配置本身不会热切换运行中的数据库连接。</p>
            <h3>建议</h3>
            <p>MySQL 8 建议使用 utf8mb4 字符集，数据库需提前创建，账号需要建表、读写和索引权限。</p>
          </div>
        </aside>
      </div>

      <div className="settings-layout">
        <form
          className="settings-card settings-form"
          onSubmit={(event) => {
            event.preventDefault()
            void submit()
          }}
        >
          <div className="section-title">
            <div>
              <span>MODEL CONNECTION</span>
              <strong>连接参数</strong>
            </div>
            <label className="settings-toggle">
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(event) => patch({ enabled: event.target.checked })}
              />
              启用
            </label>
          </div>

          <div className="settings-row">
            <label>
              供应商
              <select
                value={form.provider}
                onChange={(event) => {
                  const provider = providerOptions.find((item) => item.value === event.target.value)
                  patch({
                    provider: event.target.value,
                    base_url: provider?.baseUrl ?? form.base_url,
                    model: provider?.model ?? form.model,
                  })
                }}
              >
                {providerOptions.map((item) => (
                  <option key={item.value} value={item.value}>{item.label}</option>
                ))}
              </select>
            </label>
            <label>
              模型名称
              <input value={form.model} onChange={(event) => patch({ model: event.target.value })} />
            </label>
          </div>

          <label>
            Base URL
            <input
              value={form.base_url}
              onChange={(event) => patch({ base_url: event.target.value })}
              placeholder="https://api.example.com/v1"
            />
          </label>

          <label>
            API Key
            <input
              type="password"
              value={apiKey}
              disabled={clearApiKey}
              onChange={(event) => setApiKey(event.target.value)}
              placeholder={form.has_api_key ? '留空保持不变' : '请输入 API Key'}
            />
          </label>

          <label className="settings-check">
            <input
              type="checkbox"
              checked={clearApiKey}
              onChange={(event) => setClearApiKey(event.target.checked)}
            />
            清空已保存的 API Key
          </label>

          <div className="settings-row three">
            <label>
              Temperature
              <input
                type="number"
                min="0"
                max="2"
                step="0.1"
                value={form.temperature}
                onChange={(event) => patch({ temperature: Number(event.target.value) })}
              />
            </label>
            <label>
              Max Tokens
              <input
                type="number"
                min="64"
                max="32000"
                step="64"
                value={form.max_tokens}
                onChange={(event) => patch({ max_tokens: Number(event.target.value) })}
              />
            </label>
            <label>
              超时秒数
              <input
                type="number"
                min="5"
                max="300"
                value={form.timeout_seconds}
                onChange={(event) => patch({ timeout_seconds: Number(event.target.value) })}
              />
            </label>
          </div>

          <div className="settings-actions">
            <button type="submit" disabled={saving}>{saving ? '保存中...' : '保存配置'}</button>
            <button type="button" disabled={testing} onClick={() => void runTest()}>
              {testing ? '测试中...' : '测试连接'}
            </button>
            {savedAt && <span>已保存：{savedAt}</span>}
          </div>
        </form>

        <aside className="settings-card">
          <div className="section-title">
            <div>
              <span>TEST RESULT</span>
              <strong>连接验证</strong>
            </div>
            <span className={`tag ${testResult?.success ? 'rise-tag' : ''}`}>
              {testResult ? (testResult.success ? 'OK' : 'ERROR') : '未测试'}
            </span>
          </div>

          {testResult ? (
            <div className="settings-test-result">
              <div><span>供应商</span><strong>{testResult.provider}</strong></div>
              <div><span>模型</span><strong>{testResult.model || '-'}</strong></div>
              <div><span>延迟</span><strong>{testResult.latency_ms} ms</strong></div>
              <p className={testResult.success ? 'rise-text' : 'fall-text'}>
                {testResult.success ? testResult.response_preview : testResult.error}
              </p>
            </div>
          ) : (
            <p className="muted-copy">
              保存前可以先测试当前表单参数。测试接口不会把 API Key 写入日志或返回给前端。
            </p>
          )}

          <div className="settings-guide">
            <h3>分析接入范围</h3>
            <p>候选股详情里的 AI 证据分析会优先使用这里启用的模型；模型不可用时自动降级为本地规则输出，并在分析记录里标记 fallback。</p>
            <h3>兼容格式</h3>
            <p>当前按 OpenAI Chat Completions 协议调用：POST /chat/completions，使用 Bearer API Key。</p>
          </div>
        </aside>
      </div>
    </section>
  )
}
