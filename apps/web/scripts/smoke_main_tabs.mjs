import { chromium } from '@playwright/test'
import { spawn, spawnSync } from 'node:child_process'
import { writeFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

const useRunning = process.env.SMOKE_USE_RUNNING === '1'
const baseUrl = process.env.SMOKE_BASE_URL ?? (useRunning ? 'http://127.0.0.1:5173' : 'http://127.0.0.1:5174')
const apiUrl = process.env.SMOKE_API_URL ?? (useRunning ? 'http://127.0.0.1:8000' : 'http://127.0.0.1:8010')
const rootDir = fileURLToPath(new URL('../../..', import.meta.url))

async function waitForFrontend(timeoutMs = 30_000) {
  const started = Date.now()
  while (Date.now() - started < timeoutMs) {
    try {
      const res = await fetch(baseUrl)
      if (res.ok) return
    } catch {
      // Vite is still starting.
    }
    await new Promise((resolve) => setTimeout(resolve, 500))
  }
  throw new Error('Timed out waiting for Vite frontend')
}

async function waitForBackend(timeoutMs = 30_000) {
  const started = Date.now()
  while (Date.now() - started < timeoutMs) {
    try {
      const res = await fetch(`${apiUrl}/api/v1/health`)
      if (res.ok) return
    } catch {
      // Uvicorn is still starting.
    }
    await new Promise((resolve) => setTimeout(resolve, 500))
  }
  throw new Error('Timed out waiting for FastAPI backend')
}

function startBackend() {
  const python = process.platform === 'win32'
    ? `${rootDir}\\.venv\\Scripts\\python.exe`
    : `${rootDir}/.venv/bin/python`
  return spawn(
    python,
    ['-m', 'uvicorn', 'trade_workbench.main:app', '--host', '127.0.0.1', '--port', '8010'],
    {
      cwd: `${rootDir}\\services\\api`,
      env: { ...process.env },
      shell: process.platform === 'win32',
      stdio: 'ignore',
    },
  )
}

function startVite() {
  const command = process.platform === 'win32' ? 'npm.cmd' : 'npm'
  return spawn(
    command,
    ['--prefix', 'apps/web', 'run', 'dev', '--', '--host', '127.0.0.1', '--port', '5174'],
    {
      cwd: rootDir,
      env: { ...process.env, BROWSER: 'none', TRADE_WORKBENCH_API_URL: apiUrl },
      shell: process.platform === 'win32',
      stdio: 'ignore',
    },
  )
}

async function assertPage(page, path, checks) {
  await page.goto(`${baseUrl}${path}`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(500)
  const text = await page.locator('body').innerText()
  for (const check of checks.mustContain) {
    if (!text.includes(check)) {
      throw new Error(`${path} missing expected text: ${check}`)
    }
  }
  for (const check of checks.mustNotContain ?? []) {
    if (text.includes(check)) {
      throw new Error(`${path} still shows empty state: ${check}`)
    }
  }
  return { path, ok: true }
}

const backend = useRunning ? null : startBackend()
const server = useRunning ? null : startVite()
let browser

function stopTree(child) {
  if (!child?.pid) return
  if (process.platform === 'win32') {
    spawnSync('taskkill', ['/pid', String(child.pid), '/T', '/F'], { stdio: 'ignore' })
  } else {
    child.kill()
  }
}

try {
  await waitForBackend()
  await waitForFrontend()
  browser = await chromium.launch({ headless: true })
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } })

  const results = []
  results.push(await assertPage(page, '/', {
    mustContain: ['市场驾驶舱', '板块梯队', '涨停事件'],
    mustNotContain: ['暂无板块数据', '暂无涨停事件'],
  }))
  results.push(await assertPage(page, '/sectors', {
    mustContain: ['市场驾驶舱', '板块梯队'],
    mustNotContain: ['暂无板块数据'],
  }))
  results.push(await assertPage(page, '/candidates', {
    mustContain: ['候选池', '首板策略'],
    mustNotContain: ['暂无候选'],
  }))
  results.push(await assertPage(page, '/messages', {
    mustContain: ['消息中心', 'Trade'],
    mustNotContain: ['暂无消息'],
  }))
  results.push(await assertPage(page, '/review', {
    mustContain: ['复盘', '历史交易日', '板块情况', '活跃标的'],
    mustNotContain: ['暂无复盘历史'],
  }))

  await page.screenshot({ path: 'storage/main-tabs-smoke.png', fullPage: true })
  await writeFile('storage/main-tabs-smoke-result.json', JSON.stringify(results, null, 2))
  console.log(JSON.stringify(results, null, 2))
} finally {
  if (browser) await browser.close()
  if (!useRunning) {
    stopTree(server)
    stopTree(backend)
  }
}
