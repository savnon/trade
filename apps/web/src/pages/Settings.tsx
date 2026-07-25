import { useEffect, useMemo, useState } from 'react'
import {
  getAIModelConfig,
  saveAIModelConfig,
  testAIModelConfig,
} from '../api/client'
import type { AIModelConfig, AIModelConfigTestResponse } from '../api/types'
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
  const [apiKey, setApiKey] = useState('')
  const [clearApiKey, setClearApiKey] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [error, setError] = useState('')
  const [savedAt, setSavedAt] = useState('')
  const [testResult, setTestResult] = useState<AIModelConfigTestResponse | null>(null)

  const selectedProvider = useMemo(
    () => providerOptions.find((item) => item.value === form.provider) ?? providerOptions[0],
    [form.provider],
  )

  useEffect(() => {
    async function load() {
      try {
        setForm(await getAIModelConfig())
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

  if (loading) return <LoadingSpinner text="正在加载配置..." />

  return (
    <section>
      <div className="panel-heading">
        <div>
          <h2>AI 模型配置</h2>
          <p>配置用于候选股证据分析和交易复盘总结的大模型连接。</p>
        </div>
        <button className="primary-action" type="button" onClick={() => void runTest()} disabled={testing}>
          {testing ? '测试中...' : '测试连接'}
        </button>
      </div>

      {error && <ErrorBox message={error} />}

      <div className="metric-grid">
        <MetricCard label="状态" value={form.enabled ? '启用' : '停用'} sub="启用后用于真实 AI 分析" tone={form.enabled ? 'rise' : 'neutral'} />
        <MetricCard label="密钥" value={form.has_api_key ? '已配置' : '未配置'} sub={form.api_key_masked ?? '不会回传完整密钥'} />
        <MetricCard label="模型" value={form.model || '-'} sub={selectedProvider.label} />
        <MetricCard label="更新时间" value={formatTime(form.updated_at).slice(5, 16)} sub="北京时间" />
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
