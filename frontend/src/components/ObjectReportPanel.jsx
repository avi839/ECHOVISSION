import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Boxes, ChevronDown, Download, Info, Minus, Plus, TrendingUp } from 'lucide-react'
import { api } from '../services/api'
import { EASE } from './motion'
import { fmtTime } from '../lib/format'

const sortCounts = (c) => Object.entries(c).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))

// Object inventory over time: counts per interval, what appeared or left, and keyframes.
export default function ObjectReportPanel({ jobId, report, time, onSeek }) {
  const strip = useRef(null)
  const [open, setOpen] = useState(false) // collapsed by default to keep the page short
  const scenes = report?.scenes || []
  const current = scenes.findIndex((s) => time >= s.start_time && time < s.end_time)

  useEffect(() => {
    if (current < 0 || !strip.current) return
    const el = strip.current.querySelector(`[data-scene="${current}"]`)
    if (!el) return
    const box = strip.current
    const left = el.offsetLeft
    if (left < box.scrollLeft || left + el.offsetWidth > box.scrollLeft + box.clientWidth) {
      box.scrollTo({ left: left - 16, behavior: 'smooth' })
    }
  }, [current, open])

  if (!report) {
    return <div className="card p-4 text-sm text-ink-400">This analysis was made before the object report existed. Re-upload the video to get one.</div>
  }

  const top = report.classes.filter((c) => !c.brief_only).slice(0, 4)
  const hasObjects = report.classes.length > 0

  return (
    <div className="card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button onClick={() => hasObjects && setOpen((o) => !o)} aria-expanded={open}
          className="group flex min-w-0 flex-1 items-center gap-3 text-left" disabled={!hasObjects}>
          <span className="flex shrink-0 items-center gap-2 text-sm font-medium"><Boxes size={16} /> Objects in this video</span>
          {hasObjects && !open && (
            <span className="hidden min-w-0 flex-wrap gap-1 sm:flex">
              {top.map((c) => (
                <span key={c.label} className="rounded-[3px] border border-ink-700 px-1.5 py-0.5 text-[11px] text-ink-200">
                  <b className="text-brand-400">{c.max_at_once}</b> {c.label}
                </span>
              ))}
              <span className="self-center text-[11px] text-ink-500">
                {report.classes.length} types · {scenes.length} intervals
              </span>
            </span>
          )}
        </button>
        <div className="flex items-center gap-2">
          <a className="btn-ghost px-3 py-1 text-xs" href={api.reportUrl(jobId, 'objects')}>
            <Download size={13} /> Object report PDF
          </a>
          {hasObjects && (
            <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
              aria-label={open ? 'Hide object details' : 'Show object details'}
              className="btn-ghost px-2 py-1 text-xs">
              {open ? 'Hide' : 'Show all'}
              <motion.span animate={{ rotate: open ? 180 : 0 }} transition={{ duration: 0.25, ease: EASE }} className="flex">
                <ChevronDown size={14} />
              </motion.span>
            </button>
          )}
        </div>
      </div>

      {!hasObjects ? (
        <p className="mt-3 text-sm text-ink-400">No supported objects were detected.</p>
      ) : (
        <AnimatePresence initial={false}>
          {open && (
        <motion.div key="body" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }}
          exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.3, ease: EASE }} className="overflow-hidden">
          <div className="pt-3">
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="text-left">
                <tr className="[&>th]:label [&>th]:py-1.5 [&>th]:pr-3">
                  <th>Object</th><th title="Most detections of this object in a single frame">Max at once</th>
                  <th>Present</th><th>First seen</th><th>Last seen</th><th>Avg conf.</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-800">
                {report.classes.map((c) => (
                  <tr key={c.label} className={`[&>td]:py-1.5 [&>td]:pr-3 ${c.brief_only ? 'text-ink-500' : 'text-ink-200'}`}>
                    <td className="font-semibold">
                      {c.label}
                      {c.brief_only && <span className="ml-1 text-[10px] font-normal text-amber-300/80" title="Seen only in isolated single frames; possibly a false detection">brief</span>}
                    </td>
                    <td><span className="font-mono text-sm font-bold text-brand-400">{c.max_at_once}</span></td>
                    <td className="tabular-nums">{c.seconds_present.toFixed(1)} s</td>
                    <td><button className="font-mono hover:text-brand-400" onClick={() => onSeek(c.first_seen)}>{fmtTime(c.first_seen)}</button></td>
                    <td className="font-mono">{fmtTime(c.last_seen)}</td>
                    <td className="tabular-nums">{Math.round(c.mean_confidence * 100)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mb-2 mt-4 flex items-center justify-between">
            <span className="label">Intervals ({scenes.length})</span>
            <span className="text-[11px] text-ink-500">A new interval starts when an object appears, leaves, or its count changes</span>
          </div>
          <div ref={strip} className="relative flex snap-x gap-3 overflow-x-auto pb-2">
            {scenes.map((s, i) => (
              <motion.button key={s.index} data-scene={i} onClick={() => onSeek(s.keyframe_time)}
                initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                transition={{ delay: Math.min(i, 12) * 0.04, duration: 0.35, ease: EASE }}
                whileHover={{ y: -3 }}
                className={`w-60 shrink-0 snap-start overflow-hidden rounded-md border text-left transition-colors ${
                  i === current ? 'border-brand-400 bg-ink-900' : 'border-ink-800 bg-ink-950 hover:border-ink-600'}`}>
                <div className="relative">
                  <img src={api.frameUrl(jobId, s.keyframe)} alt={`Detections at ${fmtTime(s.keyframe_time)}`}
                    loading="lazy" className="aspect-video w-full object-cover" />
                  <span className="absolute left-1.5 top-1.5 rounded-[3px] bg-ink-950/85 px-1.5 py-0.5 font-mono text-[10px] text-white">
                    {fmtTime(s.start_time)}–{fmtTime(s.end_time)}
                  </span>
                  <span className="absolute right-1.5 top-1.5 rounded-[3px] bg-brand-400 px-1.5 py-0.5 text-[10px] font-bold text-ink-950">
                    {s.total_objects} objects
                  </span>
                </div>
                <div className="space-y-1.5 p-2.5">
                  <div className="flex flex-wrap gap-1">
                    {sortCounts(s.counts).map(([lab, n]) => (
                      <span key={lab} className="rounded-[3px] border border-ink-700 px-1.5 py-0.5 text-[11px] text-ink-100">
                        <b className="text-brand-400">{n}</b> {lab}
                      </span>
                    ))}
                    {Object.keys(s.counts).length === 0 && <span className="text-[11px] text-ink-500">no objects</span>}
                  </div>
                  {s.appeared.length > 0 && (
                    <div className="flex items-start gap-1 text-[11px] text-emerald-300"><Plus size={12} className="mt-px shrink-0" /> new: {s.appeared.join(', ')}</div>
                  )}
                  {s.disappeared.length > 0 && (
                    <div className="flex items-start gap-1 text-[11px] text-rose-300"><Minus size={12} className="mt-px shrink-0" /> gone: {s.disappeared.join(', ')}</div>
                  )}
                  {Object.keys(s.count_changes).length > 0 && (
                    <div className="flex items-start gap-1 text-[11px] text-amber-300">
                      <TrendingUp size={12} className="mt-px shrink-0" />
                      {Object.entries(s.count_changes).map(([lab, [a, b]]) => `${lab} ${a}→${b}`).join(', ')}
                    </div>
                  )}
                </div>
              </motion.button>
            ))}
          </div>
          <p className="mt-2 flex gap-1.5 text-[11px] text-ink-500"><Info size={12} className="mt-px shrink-0" />{report.note}</p>
          </div>
        </motion.div>
          )}
        </AnimatePresence>
      )}
    </div>
  )
}
