import { chromium } from '@playwright/test'
import fs from 'node:fs'

const baseUrl = process.env.TRADE_WEB_URL ?? 'http://127.0.0.1:5173'
const screenshotPath = 'storage/training-smoke.png'

function assert(condition, message) {
  if (!condition) throw new Error(message)
}

const browser = await chromium.launch({ headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })

const consoleErrors = []
page.on('console', (message) => {
  if (message.type() === 'error') consoleErrors.push(message.text())
})
page.on('pageerror', (error) => consoleErrors.push(error.message))

await page.goto(`${baseUrl}/training`, { waitUntil: 'networkidle' })

const startPanel = page.locator('.training-start')
await startPanel.locator('input').nth(0).fill('002022')
await startPanel.locator('input').nth(1).fill('2026-07-21')
await startPanel.locator('button').nth(0).click()

await page.locator('.kline-chart svg').waitFor({ state: 'visible', timeout: 20_000 })
await page.waitForFunction(() => document.querySelectorAll('.kline-chart svg .candle').length > 20)

let bodyText = await page.locator('body').innerText()
assert(bodyText.includes('训练日'), 'new session did not mark the selected trade date')
assert(bodyText.includes('当前K'), 'K-line metadata is missing')

const candlesBefore = await page.locator('.kline-chart svg .candle').count()
assert(candlesBefore > 20, `expected K-line candles, got ${candlesBefore}`)

const replayStrip = page.locator('.replay-strip')
await replayStrip.locator('button', { hasText: '下一天' }).click()
await page.waitForTimeout(500)
bodyText = await page.locator('body').innerText()
assert(bodyText.includes('进度'), 'replay controls did not remain visible after stepping')

const orderForm = page.locator('.order-form')
await orderForm.locator('input').nth(0).fill('100')
await orderForm.locator('input').nth(1).fill('ui smoke buy')
await orderForm.locator('button', { hasText: '买入' }).click()
await page.waitForFunction(() => document.querySelectorAll('.fill-list > div').length >= 1)

await replayStrip.locator('button', { hasText: '下一天' }).click()
await page.waitForTimeout(500)
await orderForm.locator('input').nth(1).fill('ui smoke sell')
await orderForm.locator('button', { hasText: '卖出' }).click()
await page.waitForFunction(() => document.querySelectorAll('.fill-list > div').length >= 2)

const fillCount = await page.locator('.fill-list > div').count()
assert(fillCount >= 2, `expected at least 2 fills, got ${fillCount}`)

const journalBoard = page.locator('.training-lower-grid .training-board').nth(1)
await journalBoard.locator('textarea').fill('ui smoke journal')
await journalBoard.locator('button', { hasText: '保存日志' }).click()
await page.waitForLoadState('networkidle')

const finishCard = page.locator('.training-side .training-board.compact').filter({ hasText: '结束复盘' })
await finishCard.locator('textarea').fill('ui smoke finish')
await finishCard.locator('input[type="number"]').fill('92')
await finishCard.locator('button', { hasText: '结束训练' }).click()
await page.waitForLoadState('networkidle')

await page.screenshot({ path: screenshotPath, fullPage: true })
await browser.close()

fs.writeFileSync(
  'storage/training-smoke-result.json',
  JSON.stringify(
    {
      ok: true,
      candlesBefore,
      fillCount,
      consoleErrors,
      screenshotPath,
    },
    null,
    2,
  ),
  'utf8',
)

assert(consoleErrors.length === 0, `browser console errors: ${consoleErrors.join('\n')}`)
