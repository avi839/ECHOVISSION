// Dev check: all dashboard video cards share one style and the same size.
import { chromium } from 'playwright-core'
import { resolve } from 'node:path'

const OUT = resolve(import.meta.dirname, '../../docs/screenshots')
const browser = await chromium.launch({ channel: 'msedge', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
const errors = []
page.on('pageerror', (e) => errors.push(String(e)))
page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
await page.goto('http://127.0.0.1:5173/', { waitUntil: 'networkidle' })
const section = page.locator('section', { hasText: 'Your analyses' }).first()
await section.scrollIntoViewIfNeeded()
await page.waitForTimeout(2500)
const cards = section.locator('a.bg-brand-400')
const n = await cards.count()
const boxes = []
for (let i = 0; i < n; i++) boxes.push(await cards.nth(i).boundingBox())
console.log(`${n} cards:`, boxes.map((b) => `${Math.round(b.width)}x${Math.round(b.height)}`).join(', '))
const same = boxes.every((b) => Math.abs(b.width - boxes[0].width) < 1 && Math.abs(b.height - boxes[0].height) < 1)
console.log(same ? 'all cards are the same size' : 'SIZES DIFFER')
await section.screenshot({ path: `${OUT}/analyses_cards.png` })
console.log(errors.length ? 'ERRORS: ' + errors.join(' | ') : 'no console errors')
await browser.close()
