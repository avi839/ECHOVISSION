// Takes all screenshots used in the project report (desktop only).
// Usage: node report_shots.mjs <hindiJobId> <path-to-mismatch-clip>
import { chromium } from 'playwright-core'
import { resolve } from 'node:path'

const OUT = resolve(import.meta.dirname, '../../docs/screenshots')
const BASE = 'http://127.0.0.1:5173'
const [hindiId, clip] = process.argv.slice(2)
const browser = await chromium.launch({ channel: 'msedge', headless: true })
const errors = []
const log = (m) => console.log(m)

async function newPage(width = 1440, height = 900) {
  const p = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  p.on('pageerror', (e) => errors.push(String(e)))
  p.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  return p
}
async function shotEl(page, text, name, sel = '.card') {
  const el = page.locator(sel, { hasText: text }).first()
  await el.scrollIntoViewIfNeeded()
  await page.waitForTimeout(900)
  await el.screenshot({ path: `${OUT}/${name}.png` })
  log(`saved ${name}`)
}

// --- Upload + processing + mismatch workspace -----------------------------
let page = await newPage(1500, 1000)
await page.goto(`${BASE}/upload`, { waitUntil: 'networkidle' })
await page.waitForTimeout(1200)
await page.screenshot({ path: `${OUT}/06_upload_page.png` }); log('saved 06_upload_page')
await page.setInputFiles('input[type=file]', clip)
await page.waitForTimeout(900)
await page.screenshot({ path: `${OUT}/07_upload_file_selected.png` }); log('saved 07_upload_file_selected')
await page.getByRole('button', { name: 'Analyse', exact: true }).click()
await page.waitForURL(/\/jobs\//, { timeout: 60000 })
await page.waitForSelector('text=Analysing', { timeout: 20000 }).catch(() => {})
await page.waitForTimeout(700)
await page.screenshot({ path: `${OUT}/08_processing.png` }); log('saved 08_processing')
await page.waitForSelector('text=Investigation workspace', { timeout: 300000 })
const mismatchId = page.url().split('/jobs/')[1]
await page.waitForTimeout(2500)
await page.screenshot({ path: `${OUT}/09_workspace_mismatch.png` }); log('saved 09_workspace_mismatch')
await shotEl(page, 'How each sound was judged', '10_evidence_panel_mismatch')
await shotEl(page, 'Event timeline', '11_timeline_mismatch')
await page.close()

// --- Hindi workspace: transcript + translation, objects, charts ------------
page = await newPage(1500, 1000)
await page.goto(`${BASE}/jobs/${hindiId}`, { waitUntil: 'networkidle' })
await page.waitForSelector('text=Investigation workspace')
await page.waitForTimeout(2000)
const english = page.getByRole('button', { name: 'English', exact: true })
if (await english.count()) { await english.click(); await page.waitForTimeout(1200) }
await page.screenshot({ path: `${OUT}/12_workspace_hindi.png` }); log('saved 12_workspace_hindi')
await shotEl(page, 'Speech transcript', '13_transcript_translation')
await shotEl(page, 'Objects in this video', '14_objects_collapsed')
await page.locator('.card', { hasText: 'Objects in this video' }).first()
  .getByRole('button', { name: /show object details/i }).click()
await page.waitForTimeout(1200)
await shotEl(page, 'Objects in this video', '15_objects_expanded')
await shotEl(page, 'Event timeline', '16_timeline_hindi')
await shotEl(page, 'Sound classifier confidence over time', '17_sound_chart')
await shotEl(page, 'How each sound was judged', '18_evidence_panel_hindi')
await shotEl(page, 'Analysis summary', '19_summary_panel')
await page.close()

// --- Reports, Settings, API docs -------------------------------------------
page = await newPage(1440, 900)
await page.goto(`${BASE}/reports`, { waitUntil: 'networkidle' }); await page.waitForTimeout(1500)
await page.screenshot({ path: `${OUT}/20_reports_page.png` }); log('saved 20_reports_page')
await page.goto(`${BASE}/settings`, { waitUntil: 'networkidle' }); await page.waitForTimeout(1500)
await page.screenshot({ path: `${OUT}/21_settings_page.png`, fullPage: true }); log('saved 21_settings_page')
await page.goto('http://127.0.0.1:8000/docs', { waitUntil: 'networkidle' }); await page.waitForTimeout(2500)
await page.screenshot({ path: `${OUT}/22_api_docs.png`, fullPage: true }); log('saved 22_api_docs')
await page.close()

// --- Home page (last, so the new analysis is in the cards) ------------------
page = await newPage(1440, 900)
await page.goto(`${BASE}/`, { waitUntil: 'networkidle' })
await page.waitForTimeout(3500)
await page.screenshot({ path: `${OUT}/01_home_hero.png` }); log('saved 01_home_hero')
const sec = async (text, name) => {
  const el = page.locator('section', { hasText: text }).first()
  await el.scrollIntoViewIfNeeded(); await page.waitForTimeout(1500)
  await el.screenshot({ path: `${OUT}/${name}.png` }); log(`saved ${name}`)
}
await sec('What EchoVision checks in every video', '02_home_capabilities')
await sec('What the models can recognise', '03_home_marquee')
await sec('Your analyses', '04_home_analyses')
await sec('How it works', '05_home_how_it_works')
await page.close()

console.log('MISMATCH_JOB=' + mismatchId)
console.log(errors.length ? 'ERRORS: ' + errors.join(' | ') : 'no console errors')
await browser.close()
