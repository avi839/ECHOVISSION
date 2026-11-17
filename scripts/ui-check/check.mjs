// Visits each page of the running app in headless Edge, scrolls to trigger
// scroll-reveal animations, waits for motion to settle, records console errors
// and saves full-page screenshots to docs/screenshots/.
// Usage: node check.mjs [jobId]
import { chromium } from 'playwright-core'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const BASE = process.env.BASE || 'http://127.0.0.1:5173'
const OUT = resolve(import.meta.dirname, '../../docs/screenshots')
mkdirSync(OUT, { recursive: true })
const jobId = process.argv[2]

const pages = [
  ['overview', '/', 1440],
  ['upload', '/upload', 1440],
  ['reports', '/reports', 1440],
  ['settings', '/settings', 1440],
  ...(jobId ? [['workspace', `/jobs/${jobId}`, 1500]] : []),
  ['overview_mobile', '/', 390],
]

const browser = await chromium.launch({ channel: 'msedge', headless: true })
let failures = 0
for (const [name, path, width] of pages) {
  const ctx = await browser.newContext({ viewport: { width, height: 900 }, deviceScaleFactor: 1 })
  const page = await ctx.newPage()
  const errors = []
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  page.on('pageerror', (e) => errors.push(String(e)))
  await page.goto(BASE + path, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  // Scroll through the page so every whileInView reveal fires, then return to top.
  const h = await page.evaluate(() => document.body.scrollHeight)
  for (let y = 0; y < h; y += 500) {
    await page.evaluate((yy) => window.scrollTo(0, yy), y)
    await page.waitForTimeout(180)
  }
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.waitForTimeout(1500)
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true, animations: 'allow' })
  console.log(`${name.padEnd(16)} ${errors.length ? 'ERRORS: ' + errors.join(' | ') : 'ok'}`)
  failures += errors.length
  await ctx.close()
}
await browser.close()
process.exit(failures ? 1 : 0)
