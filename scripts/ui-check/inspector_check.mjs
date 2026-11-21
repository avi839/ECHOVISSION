// Dev check: screenshot the right-hand column below the transcript (evidence panel).
import { chromium } from 'playwright-core'
import { resolve } from 'node:path'

const OUT = resolve(import.meta.dirname, '../../docs/screenshots')
const browser = await chromium.launch({ channel: 'msedge', headless: true })
const page = await browser.newPage({ viewport: { width: 1500, height: 1000 } })
await page.goto(`http://127.0.0.1:5173/jobs/${process.argv[2]}`, { waitUntil: 'networkidle' })
await page.waitForTimeout(1500)
const card = page.locator('.card', { hasText: 'How each sound was judged' }).first()
await card.scrollIntoViewIfNeeded()
await page.waitForTimeout(800)
await card.screenshot({ path: `${OUT}/evidence_panel.png` })
console.log('has "Evidence inspector" heading:', (await page.getByText('Evidence inspector', { exact: true }).count()) > 0)
await browser.close()
