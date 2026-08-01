import { Link } from 'react-router-dom'

const workflow = [
  { title: '数据准备', path: '/downloads', detail: 'A股日线、市场快照、板块、涨停梯队' },
  { title: '盘面研究', path: '/market', detail: '市场温度、宽度、涨停天梯、板块强度' },
  { title: '个股决策', path: '/market', detail: '在市场驾驶舱内查看个股K线、梯队和计划' },
  { title: '训练验证', path: '/training/comprehensive', detail: '按交易日推进，资金池和复盘记录' },
  { title: '量化实验', path: '/quant', detail: '自然语言策略、保存策略、并发回测' },
  { title: '系统配置', path: '/settings', detail: 'AI模型、MySQL 8 数据源、运行参数' },
]

const modules = [
  {
    group: '短线驾驶舱',
    path: '/market',
    items: ['市场宽度', '板块强度排行', '涨停天梯', '个股K线弹窗'],
  },
  {
    group: '复盘训练',
    path: '/training/comprehensive',
    items: ['前一日信息', '资金池', '买卖记录', '日历复盘'],
  },
  {
    group: 'AI量化',
    path: '/quant',
    items: ['自然语言策略', 'Python风格预览', '多策略并发', '运行记录'],
  },
  {
    group: '数据中心',
    path: '/downloads',
    items: ['增量下载', '断点续传', '错误重试', '任务日志'],
  },
]

const roadmap = [
  { status: 'done', title: '真实数据源替换 Mock', detail: '下载任务和页面已使用真实数据源路径。' },
  { status: 'done', title: '综合训练产品化', detail: '资金池、上一天/下一天、板块和个股K线已接入。' },
  { status: 'done', title: 'AI量化实验室', detail: '自然语言编译、保存策略、并发回测、历史记录已完成。' },
  { status: 'doing', title: '全局体验统一', detail: '导航、总览、模块分层和页面视觉持续收敛。' },
  { status: 'next', title: '数据质量面板', detail: '后续补全下载覆盖率、缺口检测和因子可用性。' },
]

export function SystemWorkspace() {
  return (
    <section className="system-workspace">
      <div className="system-header">
        <div>
          <p className="eyebrow">TRADE OPERATING SYSTEM</p>
          <h2>短线研究与训练工作台</h2>
          <p>把数据下载、盘面研究、个股决策、训练复盘、AI量化和系统配置合并成一条工作流。</p>
        </div>
        <div className="system-health-card">
          <span>当前结构</span>
          <strong>6 个核心域</strong>
          <small>研究、训练、量化、数据、配置、AI助手</small>
        </div>
      </div>

      <div className="system-flow">
        {workflow.map((item, index) => (
          <Link to={item.path} key={item.title}>
            <span>{String(index + 1).padStart(2, '0')}</span>
            <strong>{item.title}</strong>
            <small>{item.detail}</small>
          </Link>
        ))}
      </div>

      <div className="system-layout">
        <main className="system-main">
          <section className="training-board">
            <div className="section-title">
              <div>
                <span>MODULE MAP</span>
                <strong>功能模块规划</strong>
              </div>
            </div>
            <div className="system-module-grid">
              {modules.map((module) => (
                <Link to={module.path} key={module.group}>
                  <strong>{module.group}</strong>
                  <div>
                    {module.items.map((item) => <span key={item}>{item}</span>)}
                  </div>
                </Link>
              ))}
            </div>
          </section>

          <section className="training-board">
            <div className="section-title">
              <div>
                <span>PRODUCT ROUTE</span>
                <strong>开发代办</strong>
              </div>
            </div>
            <div className="system-roadmap">
              {roadmap.map((item) => (
                <div key={item.title} className={item.status}>
                  <span>{item.status}</span>
                  <strong>{item.title}</strong>
                  <small>{item.detail}</small>
                </div>
              ))}
            </div>
          </section>
        </main>

        <aside className="system-side">
          <section className="training-board compact">
            <div className="section-title">
              <div>
                <span>PRIMARY ACTIONS</span>
                <strong>常用入口</strong>
              </div>
            </div>
            <div className="system-action-list">
              <Link to="/market">查看市场驾驶舱</Link>
              <Link to="/training/comprehensive">开始综合训练</Link>
              <Link to="/quant">创建AI量化策略</Link>
              <Link to="/downloads">检查数据下载</Link>
            </div>
          </section>

          <section className="training-board compact">
            <div className="section-title">
              <div>
                <span>DESIGN RULES</span>
                <strong>页面重构原则</strong>
              </div>
            </div>
            <div className="system-rule-list">
              <span>驾驶舱页面优先展示结论和异常。</span>
              <span>训练页面围绕日期推进和账户动作。</span>
              <span>量化页面围绕策略实验和运行记录。</span>
              <span>数据页面围绕任务、覆盖率和错误处理。</span>
            </div>
          </section>
        </aside>
      </div>
    </section>
  )
}
