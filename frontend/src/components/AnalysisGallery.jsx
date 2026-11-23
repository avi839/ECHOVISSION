import { useState } from 'react'
import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowRight, AudioLines, FileVideo, Play, ScanEye } from 'lucide-react'
import { api } from '../services/api'
import { EASE } from './motion'
import { OUTCOMES, fmtDate } from '../lib/format'

const fmtDur = (s) => {
  const t = Math.round(s || 0)
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`
}

// Video cards for the dashboard, modelled on clickhouse.com's yellow quote cards.
// Every card has the same layout and the same height: each text slot reserves a
// fixed number of lines, whether or not the video has a transcript or many objects.
export default function AnalysisGallery({ jobs }) {
  if (!jobs.length) return null
  return (
    <div className="space-y-4">
      {jobs.map((j, i) => <VideoCard key={j.job_id} job={j} index={i} latest={i === 0} />)}
    </div>
  )
}

function Thumb({ job }) {
  const [failed, setFailed] = useState(false)
  return (
    <div className="relative aspect-video overflow-hidden rounded-[3px] bg-ink-950 ring-1 ring-ink-950/25">
      {failed ? (
        <div className="flex h-full items-center justify-center text-ink-600"><FileVideo size={34} /></div>
      ) : (
        <img src={api.thumbnailUrl(job.job_id)} alt={`Frame from ${job.original_filename}`} loading="lazy"
          onError={() => setFailed(true)}
          className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.06]" />
      )}
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-ink-950/55 via-transparent to-transparent" />
      <span className="absolute inset-0 flex items-center justify-center">
        <span className="flex h-16 w-16 items-center justify-center rounded-full bg-ink-950/85 text-brand-400 shadow-xl ring-1 ring-white/10 transition-transform duration-300 group-hover:scale-110">
          <Play size={26} className="ml-1" fill="currentColor" />
        </span>
      </span>
      {job.duration ? (
        <span className="absolute bottom-2 right-2 rounded-[3px] bg-ink-950/85 px-1.5 py-0.5 font-mono text-[11px] text-white">
          {fmtDur(job.duration)}
        </span>
      ) : null}
      {(job.status === 'running' || job.status === 'queued') && (
        <div className="absolute inset-x-0 bottom-0 h-1 bg-ink-950/60">
          <motion.div className="stripes h-full animate-shimmer bg-brand-400"
            animate={{ width: `${Math.max(3, job.progress * 100)}%` }} transition={{ duration: 0.5 }} />
        </div>
      )}
    </div>
  )
}

function Highlights({ preview }) {
  const items = [
    ...(preview?.objects || []).map((o) => ({ k: 'o' + o.label, icon: ScanEye, n: o.max_at_once, label: o.label })),
    ...(preview?.sounds || []).slice(0, 2).map((s) => ({ k: 's' + s, icon: AudioLines, label: s })),
  ]
  // One fixed-height row; anything that doesn't fit is clipped so all cards stay the same height.
  return (
    <div className="flex h-[22px] flex-wrap gap-1 overflow-hidden">
      {items.map(({ k, icon: Icon, n, label }) => (
        <span key={k} className="inline-flex items-center gap-1 rounded-[3px] border border-ink-950/25 px-1.5 py-0.5 text-[11px]">
          <Icon size={11} />{n != null && <b>{n}</b>} {label}
        </span>
      ))}
    </div>
  )
}

function quoteFor(job) {
  const p = job.preview
  if (p?.quote) return { text: `“${p.quote}”`, lang: p.language, muted: false }
  if (job.status === 'failed') return { text: job.error || 'Analysis failed.', muted: true }
  if (job.status !== 'completed') return { text: 'Analysing sound, speech and picture…', muted: true }
  return { text: 'No speech was transcribed in this video.', muted: true }
}

function VideoCard({ job, index, latest }) {
  const o = job.overall_outcome && OUTCOMES[job.overall_outcome]
  const q = quoteFor(job)
  return (
    <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
      whileHover={{ y: -4 }} transition={{ duration: 0.4, ease: EASE, delay: Math.min(index, 6) * 0.06 }}>
      <Link to={`/jobs/${job.job_id}`}
        className="group grid items-center gap-5 rounded-md bg-brand-400 p-5 text-ink-950 shadow-[0_0_0_1px_rgba(0,0,0,0.05)] transition-shadow hover:shadow-[0_18px_50px_-18px_rgba(250,255,105,0.55)] md:grid-cols-[1.2fr_1fr] md:p-6">
        <Thumb job={job} />
        <div className="flex min-w-0 flex-col gap-3">
          <div className="text-[11px] font-bold uppercase tracking-[0.14em] opacity-60">
            {latest ? 'Latest analysis' : `Analysis · ${fmtDate(job.created_at).split(',')[0]}`}
          </div>
          {/* 3 lines reserved */}
          <p className={`line-clamp-3 min-h-[calc(3*1.625em)] text-[15px] leading-relaxed ${q.muted ? 'italic opacity-60' : ''}`}>
            {q.text}
            {q.lang && <span className="ml-1 text-xs opacity-60">({q.lang})</span>}
          </p>
          <Highlights preview={job.preview} />
          {/* 2 lines reserved */}
          <div className="line-clamp-2 min-h-[calc(2*1.375em)] text-lg font-bold leading-snug" title={job.original_filename}>
            {job.original_filename}
          </div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs">
            {o ? (
              <span className="inline-flex items-center gap-1.5 rounded-[4px] bg-ink-950 px-2 py-0.5 font-semibold text-white">
                <span className={`h-2 w-2 rounded-full ${o.bg}`} /> {o.short}
              </span>
            ) : (
              <span className="rounded-[4px] bg-ink-950 px-2 py-0.5 font-semibold text-white">
                {job.status}{job.status === 'running' ? ` ${Math.round(job.progress * 100)}%` : ''}
              </span>
            )}
            {job.preview?.flagged_segments > 0 && <span className="font-semibold">{job.preview.flagged_segments} flagged</span>}
            <span className="opacity-70">{fmtDate(job.created_at)}</span>
          </div>
          <span className="inline-flex items-center gap-1 text-sm font-semibold underline decoration-2 underline-offset-4">
            Open workspace <ArrowRight size={14} className="transition-transform group-hover:translate-x-1" />
          </span>
        </div>
      </Link>
    </motion.div>
  )
}
