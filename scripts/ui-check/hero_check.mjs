// Dev check: capture the hero wave at two moments (to see it move) and on mobile.
import { chromium } from 'playwright-core'
import { resolve } from 'node:path'

const OUT = resolve(import.meta.dirname, '../../docs/screenshots')
const browser = await chromium.launch({ channel: 'msedge', headless: true })
const errors = []
for (const [width, height, shots] of [[1440, 760, [2500, 4000]], [390, 760, [2500]]]) {
  const page = await browser.newPage({ viewport: { width, height } })
  page.on('pageerror', (e) => errors.push(String(e)))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  const t0 = Date.now()
  await page.goto('http://127.0.0.1:5173/', { waitUntil: 'networkidle' })
  for (const [n, at] of shots.entries()) {
    await page.waitForTimeout(Math.max(0, at - (Date.now() - t0)))
    await page.screenshot({ path: `${OUT}/wave_${width}_${n}.png` })
  }
  await page.close()
}
console.log(errors.length ? 'ERRORS: ' + errors.join(' | ') : 'no console errors')
await browser.close()
