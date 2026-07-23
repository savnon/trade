import { useEffect, useState } from 'react'
import { NavLink, Route, Routes, useLocation } from 'react-router-dom'
import './App.css'

import { MarketDashboard } from './pages/MarketDashboard'
import { CandidatePool } from './pages/CandidatePool'
import { StockResearch } from './pages/StockResearch'
import { Messages } from './pages/Messages'
import { Review } from './pages/Review'
import { Strategy } from './pages/Strategy'
import { getHealth } from './api/client'
import type { HealthResponse } from './api/types'

type ServiceState = 'checking' | 'online' | 'offline'

const NAV_ITEMS = [
  { path: '/', label: '市场', icon: '市', page: 'MARKET' },
  { path: '/sectors', label: '板块', icon: '板', page: 'SECTORS' },
  { path: '/candidates', label: '候选池', icon: '选', page: 'CANDIDATES' },
  { path: '/messages', label: '消息', icon: '信', page: 'MESSAGES' },
  { path: '/review', label: '复盘', icon: '盘', page: 'REVIEW' },
  { path: '/strategy', label: '策略', icon: '略', page: 'STRATEGY' },
]

function App() {
  const [serviceState, setServiceState] = useState<ServiceState>('checking')
  const [health, setHealth] = useState<HealthResponse | null>(null)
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

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">TRADE WORKBENCH</p>
          <h1>A股短线研究工作台</h1>
        </div>
        <div className={`service-status ${serviceState}`}>
          <span className="status-dot" aria-hidden="true" />
          <div>
            <strong>
              {serviceState === 'online'
                ? '研究服务已连接'
                : serviceState === 'offline'
                  ? '研究服务未连接'
                  : '正在检查研究服务'}
            </strong>
            <small>{health ? `API v${health.version}` : '127.0.0.1:8000'}</small>
          </div>
        </div>
      </header>

      <div className="workspace">
        <aside className="sidebar" aria-label="主导航">
          <nav>
            {NAV_ITEMS.map((item) => (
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
          </nav>
          <div className="scope-card">
            <p>研究范围</p>
            <strong>沪深主板</strong>
            <small>规则筛选 · AI解释 · 人工决策</small>
          </div>
        </aside>

        <main className="main-panel">
          <Routes>
            <Route path="/" element={<MarketDashboard />} />
            <Route path="/sectors" element={<MarketDashboard />} />
            <Route path="/candidates" element={<CandidatePool />} />
            <Route path="/research/:candidateId" element={<StockResearch />} />
            <Route path="/messages" element={<Messages />} />
            <Route path="/review" element={<Review />} />
            <Route path="/strategy" element={<Strategy />} />
          </Routes>
        </main>

        <aside className="research-panel">
          <div className="section-title">
            <div>
              <span>研究助手</span>
              <strong>{currentNav?.label ?? '市场'}</strong>
            </div>
            <span className="tag">AI</span>
          </div>
          <div className="empty-state">
            <div className="empty-mark">证</div>
            <h3>证据链</h3>
            <p>
              选择候选后，这里会显示事实摘要、支持理由、反方风险、未知项和次日确认条件。
            </p>
          </div>
          <div className="principle">
            <span>产品原则</span>
            <p>规则产生候选，AI解释候选，最终由用户决定是否执行。</p>
          </div>
        </aside>
      </div>

      <footer className="statusbar">
        <span>阶段 M1-M3 后端完成 · M4-M6 开发中</span>
        <span>数据源：{serviceState === 'online' ? '已连接' : '未连接'}</span>
        <span>设计状态：执行中</span>
      </footer>
    </div>
  )
}

export default App
