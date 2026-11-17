import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Eye, Info, MessageSquareQuote, Volume2 } from 'lucide-react'
import { api } from '../services/api'
import OutcomeBadge from './OutcomeBadge'
import { REASONS, fmtTime, pct } from '../lib/format'

export default function EvidenceInspector({ jobId, segment, result, onSeek, onFeedback }) {
  if (!segment) {
    return <div className="card p-5 text-sm text-ink-400">Select a segment on the timeline to inspect its evidence.</div>
  }
  const s = segment
  return (
    <AnimatePresence mode="wait">
      <motion.div key={s.index} className="card space-y-4 p-4"
        initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }}>
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="label">Evidence inspector</div>
            <button className="mt-1 font-mono text-lg hover:text-brand-300" onClick={() => onSeek(s.start_time, s.index)}>
              {fmtTime(s.start_time)} to {fmtTime(s.end_time)}
            </button>
          </div>
          <OutcomeBadge outcome={s.outcome} />
        </div>

        {s.keyframe && (
          <img src={api.frameUrl(jobId, s.keyframe)} alt="Annotated keyframe with object detections"
            className="w-full rounded-lg border border-ink-800" />
        )}

        <p className="text-sm leading-relaxed text-ink-200">{s.explanation}</p>

        {s.speech_text && (
          <div className="rounded-lg border border-ink-800 bg-ink-950/60 p-3">
            <div className="label mb-1 flex items-center gap-1"><MessageSquareQuote size={13} /> What was said in this interval</div>
            <p className="text-sm italic text-ink-200">&ldquo;{s.speech_text}&rdquo;</p>
          </div>
        )}

        <div className="grid grid-cols-3 gap-2 text-center">
          <Score label="Mismatch" value={s.mismatch_score} color="text-rose-300" />
          <Score label="Support" value={s.support_score} color="text-emerald-300" />
          <Score label="Evidence" value={s.evidence_strength} color="text-brand-300" />
        </div>

        {s.uncertainty_reasons.length > 0 && (
          <div>
            <div className="label mb-1.5">Why this may be uncertain</div>
            <ul className="space-y-1 text-sm">
              {s.uncertainty_reasons.map((r) => (
                <li key={r} className="flex gap-2 text-amber-200/90"><Info size={14} className="mt-0.5 shrink-0" />{REASONS[r] || r}</li>
              ))}
            </ul>
          </div>
        )}

        {s.assessments.length > 0 && (
          <div>
            <div className="label mb-1.5">How each sound was judged</div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="text-left text-ink-500">
                  <tr className="[&>th]:px-1 [&>th]:py-1 [&>th]:font-medium">
                    <th className="!pl-0">Sound</th><th title="Sound salience">Score</th>
                    <th title="Best compatibility with a visible object">Support</th>
                    <th title="Prior chance the source is off-screen">Off-scr.</th>
                    <th title="Contribution to the mismatch score">Conflict</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-800">
                  {s.assessments.map((a) => (
                    <tr key={a.event_id + a.category} title={a.note} className="[&>td]:px-1">

                      <td className="py-1 pr-2"><div className="text-ink-200">{a.label}</div><div className="text-ink-500">{a.note}</div></td>
                      <td>{pct(a.salience)}</td>
                      <td>{a.groundable ? pct(a.support) : <span className="text-ink-500">n/a</span>}</td>
                      <td>{pct(a.offscreen_prior)}</td>
                      <td className={a.contradiction > 0.3 ? 'text-rose-300' : ''}>{pct(a.contradiction)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-2">
          <EventList icon={Eye} title="Visual detections" events={s.visual_events} color="bg-brand-400" onSeek={onSeek}
            counts={maxCounts(result.sampled_frames, s.start_time, s.end_time)} />
          <EventList icon={Volume2} title="Audio labels" events={s.audio_events} color="bg-violet-400" onSeek={onSeek} />
        </div>

        <Quality q={s.quality} />
        <Feedback jobId={jobId} segment={s} existing={result.feedback} onSaved={onFeedback} />
      </motion.div>
    </AnimatePresence>
  )
}

function Score({ label, value, color }) {
  return (
    <div className="rounded-lg bg-ink-800/60 p-2">
      <div className={`text-lg font-semibold ${color}`}>{value.toFixed(2)}</div>
      <div className="text-[11px] text-ink-400">{label}</div>
    </div>
  )
}

// Most detections of each class in a single sampled frame within [start, end).
function maxCounts(frames, start, end) {
  const out = {}
  for (const f of frames || []) {
    if (f.timestamp < start || f.timestamp >= end) continue
    const c = {}
    for (const d of f.detections) c[d.label] = (c[d.label] || 0) + 1
    for (const [k, v] of Object.entries(c)) out[k] = Math.max(out[k] || 0, v)
  }
  return out
}

function EventList({ icon: Icon, title, events: raw, color, onSeek, counts }) {
  // One row per label: a label can have several events inside a merged segment.
  const best = new Map()
  for (const e of raw) if (!best.has(e.label) || best.get(e.label).confidence < e.confidence) best.set(e.label, e)
  const events = [...best.values()].sort((a, b) => b.confidence - a.confidence)
  return (
    <div>
      <div className="label mb-1.5 flex items-center gap-1"><Icon size={13} />{title}</div>
      {events.length === 0 && <div className="text-xs text-ink-500">none</div>}
      <ul className="space-y-1">
        {events.slice(0, 10).map((e) => (
          <li key={e.event_id}>
            <button className="w-full text-left" onClick={() => onSeek(e.start_time)} title={`${fmtTime(e.start_time)}-${fmtTime(e.end_time)}`}>
              <div className="flex justify-between text-xs">
                <span className="truncate pr-2">
                  {counts?.[e.label] > 0 && <b className="mr-1 text-brand-400" title="Most detected in one frame of this interval">{counts[e.label]}×</b>}
                  {e.label}
                </span>
                <span className="text-ink-400">{pct(e.confidence)}</span>
              </div>
              <div className="mt-0.5 h-1 rounded bg-ink-800"><div className={`h-full rounded ${color}`} style={{ width: pct(e.confidence) }} /></div>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Quality({ q }) {
  const items = [
    ['Audio level', q.audio_rms_db != null ? `${q.audio_rms_db.toFixed(1)} dBFS` : 'n/a'],
    ['Clipping', q.audio_clipping_ratio != null ? pct(q.audio_clipping_ratio) : 'n/a'],
    ['Brightness', q.mean_brightness != null ? `${Math.round(q.mean_brightness)}/255` : 'n/a'],
    ['Sharpness', q.sharpness != null ? Math.round(q.sharpness) : 'n/a'],
  ]
  return (
    <div>
      <div className="label mb-1.5">Media quality (key window)</div>
      <div className="grid grid-cols-4 gap-2 text-xs">
        {items.map(([k, v]) => <div key={k}><div className="text-ink-500">{k}</div><div className="text-ink-200">{v}</div></div>)}
      </div>
    </div>
  )
}

function Feedback({ jobId, segment, existing, onSaved }) {
  const [saved, setSaved] = useState(null)
  const [comment, setComment] = useState('')
  const [err, setErr] = useState(null)
  useEffect(() => {
    const prev = [...(existing || [])].reverse().find((f) => f.segment_index === segment.index)
    setSaved(prev?.verdict ?? null)
    setComment('')
    setErr(null)
  }, [segment.index, existing])

  const send = async (verdict) => {
    try {
      const fb = await api.feedback(jobId, { segment_index: segment.index, verdict, comment })
      setSaved(verdict)
      onSaved?.(fb)
    } catch (e) { setErr(e.message) }
  }
  const opts = [['useful', 'Useful'], ['incorrect', 'Incorrect'], ['uncertain', 'Unsure']]
  return (
    <div className="border-t border-ink-800 pt-3">
      <div className="label mb-1.5">Reviewer feedback</div>
      <input value={comment} onChange={(e) => setComment(e.target.value)} maxLength={2000}
        placeholder="Optional comment" className="mb-2 w-full rounded-md border border-ink-700 bg-ink-950 px-2 py-1.5 text-sm" />
      <div className="flex gap-2">
        {opts.map(([v, l]) => (
          <button key={v} onClick={() => send(v)}
            className={`btn flex-1 justify-center border ${saved === v ? 'border-brand-400 bg-brand-500/10 text-brand-200' : 'border-ink-700 hover:bg-ink-800'}`}>{l}</button>
        ))}
      </div>
      {saved && <p className="mt-1.5 text-xs text-ink-500">Saved as "{saved}". Feedback is stored for later dataset review. It is not used to retrain the models automatically.</p>}
      {err && <p className="mt-1.5 text-xs text-rose-300">{err}</p>}
    </div>
  )
}
