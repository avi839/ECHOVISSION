// Dev check: the "Objects in this video" panel starts collapsed and expands on click.
// Usage: node objects_toggle.mjs <jobId>
import { chromium } from 'playwright-core'
import { resolve } from 'node:path'

const OUT = resolve(import.meta.dirname, '../../docs/screenshots')
const browser = await chromium.launch({ channel: 'msedge', headless: true })
const page = await browser.newPage({ viewport: { width: 1500, height: 900 } })
const errors = []
page.on('pageerror', (e) => errors.push(String(e)))
page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
await page.goto(`http://127.0.0.1:5173/jobs/${process.argv[2]}`, { waitUntil: 'networkidle' })
const panel = page.locator('.card', { hasText: 'Objects in this video' }).first()
await panel.scrollIntoViewIfNeeded()
await page.waitForTimeout(1200)
const tableBefore = await panel.locator('table').count()
await panel.screenshot({ path: `${OUT}/objects_collapsed.png` })
await panel.getByRole('button', { name: /show object details/i }).click()
await page.waitForTimeout(800)
const tableAfter = await panel.locator('table').count()
await panel.screenshot({ path: `${OUT}/objects_expanded.png` })
await panel.getByRole('button', { name: /hide object details/i }).click()
await page.waitForTimeout(800)
const tableHidden = await panel.locator('table').count()
console.log(`table rows visible: before=${tableBefore} afterOpen=${tableAfter} afterClose=${tableHidden}`)
console.log(errors.length ? 'ERRORS: ' + errors.join(' | ') : 'no console errors')
await browser.close()
process.exit(tableBefore === 0 && tableAfter === 1 && tableHidden === 0 && !errors.length ? 0 : 1)
