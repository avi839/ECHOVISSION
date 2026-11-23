import { useState } from 'react'
import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowRight, AudioLines, Clock3, FileVideo, Play, ScanEye } from 'lucide-react'
import { api } from '../services/api'
import OutcomeBadge, { StatusBadge } from './OutcomeBadge'
import { EASE } from './motion'
import { OUTCOMES, fmtDate } from '../lib/format'

const fmtDur = (s) => {
  const t = Math.round(s || 0)
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`
}

// Video cards for the dashboard: the newest analysis as a large yellow card
// (modelled on clickhouse.com's quote cards), the rest as smaller dark cards.
export default function AnalysisGallery({ jobs }) {
  if (!jobs.length) return null
  const [first, ...rest] = jobs
  return (
    <div className="space-y-4">
      <FeaturedCard job={first} />
      {rest.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2">
          {rest.map((j, i) => <SmallCard key={j.job_id} job={j} index={i} />)}
        </div>
      )}
    </div>
  )
}

function Thumb({ job, big = false }) {
  const [failed, setFailed] = useState(false)
  return (
    <div className={`relative aspect-video overflow-hidden bg-ink-950 ${big ? 'rounded-[3px] ring-1 ring-ink-950/25' : ''}`}>
      {failed ? (
        <div className="flex h-full items-center justify-center text-ink-600"><FileVideo size={34} /></div>
      ) : (
        <img src={api.thumbnailUrl(job.job_id)} alt={`Frame from ${job.original_filename}`} loading="lazy"
          onError={() => setFailed(true)}
          className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.06]" />
      )}
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-ink-950/55 via-transparent to-transparent" />
      <span className="absolute inset-0 flex items-center justify-center">
        <span className={`flex items-center justify-center rounded-full bg-ink-950/85 text-brand-400 shadow-xl ring-1 ring-white/10 transition-transform duration-300 group-hover:scale-110 ${big ? 'h-16 w-16' : 'h-12 w-12'}`}>
          <Play size={big ? 26 : 20} className="ml-1" fill="currentColor" />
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

function Highlights({ preview, dark }) {
  if (!preview) return null
  const chip = dark
    ? 'border-ink-950/25 text-ink-950'
    : 'border-ink-700 text-ink-200'
  const num = dark ? 'text-ink-950' : 'text-brand-400'
  return (
    <div className="flex flex-wrap gap-1">
      {preview.objects?.map((o) => (
        <span key={o.label} className={`inline-flex items-center gap-1 rounded-[3px] border px-1.5 py-0.5 text-[11px] ${chip}`}>
          <ScanEye size={11} /><b className={num}>{o.max_at_once}</b> {o.label}
        </span>
      ))}
      {preview.sounds?.slice(0, 2).map((s) => (
        <span key={s} className={`inline-flex items-center gap-1 rounded-[3px] border px-1.5 py-0.5 text-[11px] ${chip}`}>
          <AudioLines size={11} /> {s}
        </span>
      ))}
    </div>
  )
}

function FeaturedCard({ job }) {
  const p = job.preview
  const o = job.overall_outcome && OUTCOMES[job.overall_outcome]
  return (
    <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
      whileHover={{ y: -4 }} transition={{ duration: 0.4, ease: EASE }}>
      <Link to={`/jobs/${job.job_id}`}
        className="group grid gap-5 rounded-md bg-brand-400 p-5 text-ink-950 shadow-[0_0_0_1px_rgba(0,0,0,0.05)] transition-shadow hover:shadow-[0_18px_50px_-18px_rgba(250,255,105,0.55)] md:grid-cols-[1.2fr_1fr] md:p-6">
        <Thumb job={job} big />
        <div className="flex min-w-0 flex-col justify-center gap-3">
          <div className="text-[11px] font-bold uppercase tracking-[0.14em] opacity-60">Latest analysis</div>
          {p?.quote ? (
            <p className="line-clamp-4 text-[15px] leading-relaxed">
              &ldquo;{p.quote}&rdquo;
              {p.language && <span className="ml-1 text-xs opacity-60">({p.language})</span>}
            </p>
          ) : (
            <Highlights preview={p} dark />
          )}
          {p?.quote && <Highlights preview={p} dark />}
          <div className="line-clamp-2 text-lg font-bold leading-snug">{job.original_filename}</div>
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
            {p?.flagged_segments > 0 && <span className="font-semibold">{p.flagged_segments} flagged</span>}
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

function SmallCard({ job, index }) {
  const p = job.preview
  return (
    <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
      whileHover={{ y: -4 }} transition={{ duration: 0.4, ease: EASE, delay: 0.08 + index * 0.06 }}>
      <Link to={`/jobs/${job.job_id}`}
        className="group block h-full overflow-hidden rounded-md border border-ink-800 bg-ink-900 transition-colors hover:border-ink-600">
        <Thumb job={job} />
        <div className="space-y-2 p-3.5">
          <div className="line-clamp-2 text-sm font-semibold leading-snug text-white transition-colors group-hover:text-brand-400">
            {job.original_filename}
          </div>
          {p?.quote && <p className="line-clamp-2 text-xs italic text-ink-400">&ldquo;{p.quote}&rdquo;</p>}
          <Highlights preview={p} />
          <div className="flex flex-wrap items-center gap-2 pt-0.5 text-[11px] text-ink-500">
            {job.overall_outcome ? <OutcomeBadge outcome={job.overall_outcome} short /> : <StatusBadge status={job.status} />}
            <span className="inline-flex items-center gap-1"><Clock3 size={11} />{fmtDate(job.created_at)}</span>
          </div>
        </div>
      </Link>
    </motion.div>
  )
}
