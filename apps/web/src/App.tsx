import { useEffect, useState } from 'react'
import { Navigate, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import './App.css'

import { MarketDashboard } from './pages/MarketDashboard'
import { StockResearch } from './pages/StockResearch'
import { Review } from './pages/Review'
import { Training } from './pages/Training'
import { ComprehensiveTraining } from './pages/ComprehensiveTraining'
import { DataDownload } from './pages/DataDownload'
import { QuantBacktest } from './pages/QuantBacktest'
import { Settings } from './pages/Settings'
import { chatWithAssistant, getHealth } from './api/client'
import type { AssistantChatMessage, HealthResponse } from './api/types'

type ServiceState = 'checking' | 'online' | 'offline'

const NAV_ITEMS = [
  { path: '/market', label: '市场驾驶舱', icon: '市', group: '短线研究', page: 'MARKET' },
  { path: '/review', label: '复盘', icon: '盘', group: '复盘训练', page: 'REVIEW' },
  { path: '/training', label: '单股训练', icon: '练', group: '复盘训练', page: 'TRAINING' },
  { path: '/training/comprehensive', label: '综合训练', icon: '综', group: '复盘训练', page: 'COMPREHENSIVE_TRAINING' },
  { path: '/quant', label: 'AI量化', icon: '量', group: '策略实验', page: 'QUANT' },
  { path: '/downloads', label: '数据中心', icon: '数', group: '系统', page: 'DOWNLOADS' },
  { path: '/settings', label: '配置', icon: '配', group: '系统', page: 'SETTINGS' },
]

const NAV_GROUPS = Array.from(new Set(NAV_ITEMS.map((item) => item.group)))

function App() {
  const [serviceState, setServiceState] = useState<ServiceState>('checking')
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [assistantCollapsed, setAssistantCollapsed] = useState(() => {
    return window.localStorage.getItem('trade.assistantCollapsed') === 'true'
  })
  const [assistantMessages, setAssistantMessages] = useState<AssistantChatMessage[]>([
    {
      role: 'assistant',
      content: '你可以直接问我市场、板块、涨停天梯、候选股、交易训练相关的问题。配置真实模型后，我会调用你的大模型回答。',
    },
  ])
  const [assistantInput, setAssistantInput] = useState('')
  const [assistantBusy, setAssistantBusy] = useState(false)
  const [assistantError, setAssistantError] = useState('')
  const location = useLocation()

  useEffect(() => {
    const controller = new AbortController()
    getHealth()
      .then((payload) => {
        setHealth(payload)
        setServiceState('online')
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setServiceState('offline')
      })
    return () => controller.abort()
  }, [])

  const currentNav = location.pathname.startsWith('/research/')
    ? { label: '个股研究' }
    : NAV_ITEMS.find((item) => item.path === location.pathname)
      ?? (location.pathname === '/sectors' ? NAV_ITEMS.find((item) => item.path === '/market') : undefined)

  function toggleAssistant() {
    setAssistantCollapsed((current) => {
      const next = !current
      window.localStorage.setItem('trade.assistantCollapsed', String(next))
      return next
    })
  }

  async function sendAssistantMessage(text = assistantInput) {
    const message = text.trim()
    if (!message || assistantBusy) return
    const nextMessages: AssistantChatMessage[] = [
      ...assistantMessages,
      { role: 'user', content: message },
    ]
    setAssistantMessages(nextMessages)
    setAssistantInput('')
    setAssistantBusy(true)
    setAssistantError('')
    try {
      const response = await chatWithAssistant({
        message,
        page: currentNav?.label ?? '市场',
        path: location.pathname,
        history: assistantMessages,
      })
      setAssistantMessages([
        ...nextMessages,
        {
          role: 'assistant',
          content: [
            response.answer,
            response.data_sources.length ? `数据源：${response.data_sources.join(', ')}` : '',
            response.fallback_reason ?? '',
          ].filter(Boolean).join('\n\n'),
        },
      ])
    } catch (error) {
      setAssistantError(error instanceof Error ? error.message : String(error))
      setAssistantMessages([
        ...nextMessages,
        { role: 'assistant', content: '这次对话请求失败了，请检查后端服务或 AI 配置。' },
      ])
    } finally {
      setAssistantBusy(false)
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">TRADE WORKBENCH</p>
          <h1>Trade</h1>
        </div>
        <div className="topbar-actions">
          <div
            className={`service-status compact ${serviceState}`}
            title={
              serviceState === 'online'
                ? `研究服务已连接${health ? ` · API v${health.version}` : ''}`
                : serviceState === 'offline'
                  ? '研究服务未连接'
                  : '正在检查研究服务'
            }
            aria-label={
              serviceState === 'online'
                ? '研究服务已连接'
                : serviceState === 'offline'
                  ? '研究服务未连接'
                  : '正在检查研究服务'
            }
          >
            <span className="status-dot" aria-hidden="true" />
          </div>
          {assistantCollapsed && (
            <button
              className="assistant-top-button"
              type="button"
              onClick={toggleAssistant}
              aria-label="展开研究助手"
              title="展开研究助手"
            >
              <span>AI</span>
              助手
            </button>
          )}
        </div>
      </header>

      <div className={`workspace ${assistantCollapsed ? 'assistant-collapsed' : ''}`}>
        <aside className="sidebar" aria-label="主导航">
          <nav>
            {NAV_GROUPS.map((group) => (
              <div className="nav-group" key={group}>
                <small>{group}</small>
                {NAV_ITEMS.filter((item) => item.group === group).map((item) => (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    className={({ isActive }) => (isActive ? 'active' : '')}
                    style={{ textDecoration: 'none' }}
                  >
                    <button type="button" style={{ width: '100%', border: 0, background: 'inherit' }}>
                      <span>{item.icon}</span>
                      {item.label}
                    </button>
                  </NavLink>
                ))}
              </div>
            ))}
          </nav>
          <div className="scope-card">
            <p>研究范围</p>
            <strong>沪深主板</strong>
            <small>规则筛选 · AI解释 · 人工决策</small>
          </div>
        </aside>

        <main className="main-panel">
          <Routes>
            <Route path="/" element={<Navigate to="/market" replace />} />
            <Route path="/market" element={<MarketDashboard />} />
            <Route path="/sectors" element={<MarketDashboard />} />
            <Route path="/candidates" element={<Navigate to="/market" replace />} />
            <Route path="/research/:candidateId" element={<StockResearch />} />
            <Route path="/messages" element={<Navigate to="/market" replace />} />
            <Route path="/review" element={<Review />} />
            <Route path="/training" element={<Training />} />
            <Route path="/training/comprehensive" element={<ComprehensiveTraining />} />
            <Route path="/downloads" element={<DataDownload />} />
            <Route path="/quant" element={<QuantBacktest />} />
            <Route path="/settings" element={<Settings />} />
          </Routes>
        </main>

        {!assistantCollapsed && (
          <aside className="research-panel">
          <div className="section-title">
            <div>
              <span>研究助手</span>
              <strong>{currentNav?.label ?? '市场'}</strong>
            </div>
            <button
              className="assistant-toggle"
              type="button"
              onClick={toggleAssistant}
              aria-label="收起研究助手"
              title="收起研究助手"
            >
              收起
            </button>
          </div>
          <div className="assistant-chat">
            <div className="assistant-messages">
              {assistantMessages.map((message, index) => (
                <div key={`${message.role}-${index}`} className={`assistant-message ${message.role}`}>
                  <span>{message.role === 'user' ? '你' : 'AI'}</span>
                  <p>{message.content}</p>
                </div>
              ))}
              {assistantBusy && (
                <div className="assistant-message assistant">
                  <span>AI</span>
                  <p>正在分析...</p>
                </div>
              )}
            </div>
            {assistantError && <small className="assistant-error">{assistantError}</small>}
            <form
              className="assistant-form"
              onSubmit={(event) => {
                event.preventDefault()
                void sendAssistantMessage()
              }}
            >
              <textarea
                value={assistantInput}
                onChange={(event) => setAssistantInput(event.target.value)}
                placeholder="输入问题，例如：这个市场宽度说明什么？"
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault()
                    void sendAssistantMessage()
                  }
                }}
              />
              <div>
                <button type="button" onClick={() => setAssistantMessages([])}>
                  清空
                </button>
                <button type="submit" disabled={assistantBusy || !assistantInput.trim()}>
                  发送
                </button>
              </div>
            </form>
          </div>
          </aside>
        )}
      </div>

      <footer className="statusbar">
        <span>阶段 M1-M7 持续开发中</span>
        <span>数据源：{serviceState === 'online' ? '已连接' : '未连接'}</span>
        <span>设计状态：执行中</span>
      </footer>
    </div>
  )
}

export default App
