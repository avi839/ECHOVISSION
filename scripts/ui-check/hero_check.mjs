// Dev check: capture the hero animation at three moments (one per scene) and at 1024 px.
import { chromium } from 'playwright-core'
import { resolve } from 'node:path'

const OUT = resolve(import.meta.dirname, '../../docs/screenshots')
const browser = await chromium.launch({ channel: 'msedge', headless: true })
const errors = []
for (const [width, shots] of [[1440, [4500, 10700, 16900]], [1024, [4500]]]) {
  const page = await browser.newPage({ viewport: { width, height: 760 } })
  page.on('pageerror', (e) => errors.push(String(e)))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  const t0 = Date.now()
  await page.goto('http://127.0.0.1:5173/', { waitUntil: 'networkidle' })
  for (const [n, at] of shots.entries()) {
    await page.waitForTimeout(Math.max(0, at - (Date.now() - t0)))
    await page.screenshot({ path: `${OUT}/hero_${width}_${n}.png` })
  }
  await page.close()
}
console.log(errors.length ? 'ERRORS: ' + errors.join(' | ') : 'no console errors')
await browser.close()
