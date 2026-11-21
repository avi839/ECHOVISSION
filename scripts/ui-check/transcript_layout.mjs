// Dev check: transcript sits beside the video on wide screens and matches its height.
// Usage: node transcript_layout.mjs <jobId> [width]
import { chromium } from 'playwright-core'
import { resolve } from 'node:path'

const OUT = resolve(import.meta.dirname, '../../docs/screenshots')
const width = Number(process.argv[3] || 1500)
const browser = await chromium.launch({ channel: 'msedge', headless: true })
const page = await browser.newPage({ viewport: { width, height: 1000 } })
const errors = []
page.on('pageerror', (e) => errors.push(String(e)))
page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
await page.goto(`http://127.0.0.1:5173/jobs/${process.argv[2]}`, { waitUntil: 'networkidle' })
await page.waitForTimeout(1500)
const v = await page.locator('video').boundingBox()
const t = await page.locator('.card', { hasText: 'Speech transcript' }).first().boundingBox()
const list = page.locator('.card', { hasText: 'Speech transcript' }).first().locator('ol')
const scrollable = (await list.count()) ? await list.evaluate((el) => el.scrollHeight > el.clientHeight) : null
console.log(`width=${width} video x=${v.x|0} y=${v.y|0} h=${v.height|0} | transcript x=${t.x|0} y=${t.y|0} h=${t.height|0} | list scrolls=${scrollable}`)
console.log(t.x > v.x + v.width ? 'transcript is BESIDE the video' : 'transcript is BELOW the video')
await page.screenshot({ path: `${OUT}/workspace_top_${width}.png`, clip: { x: 0, y: 0, width, height: 1000 } })
console.log(errors.length ? 'ERRORS: ' + errors.join(' | ') : 'no console errors')
await browser.close()
