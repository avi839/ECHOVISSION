import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { Check, Download, FileJson, Loader2, Trash2, XCircle } from 'lucide-react'
import { api } from '../services/api'
import usePolling from '../hooks/usePolling'
import OutcomeBadge from '../components/OutcomeBadge'
import Timeline from '../components/Timeline'
import EvidenceInspector from '../components/EvidenceInspector'
import AudioChart from '../components/AudioChart'
import SummaryPanel from '../components/SummaryPanel'
import TranscriptPanel from '../components/TranscriptPanel'
import ObjectReportPanel from '../components/ObjectReportPanel'
import { EASE, Reveal } from '../components/motion'
import { OUTCOMES, STAGES } from '../lib/format'

export default function JobPage() {
  const { jobId } = useParams()
  const job = usePolling(() => api.job(jobId), 1000,
    (j) => j.status === 'queued' || j.status === 'running', [jobId])

  if (job.error && !job.data) return <p className="text-rose-300">Could not load job: {job.error.message}</p>
  if (!job.data) return <Loader2 className="animate-spin text-ink-500" />
  const j = job.data
  return (
    <AnimatePresence mode="wait">
      {j.status === 'completed'
        ? <motion.div key="ws" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.4 }}><Workspace job={j} /></motion.div>
        : <motion.div key="proc" exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.3 }}><Processing job={j} /></motion.div>}
    </AnimatePresence>
  )
}

function Processing({ job }) {
  const idx = STAGES.findIndex(([k]) => k === job.stage)
  const failed = job.status === 'failed'
  return (
    <div className="mx-auto max-w-2xl space-y-8">
      <Reveal y={14}>
        <div className="eyebrow mb-2">{failed ? 'Analysis failed' : 'Analysing'}</div>
        <h1 className="truncate text-3xl font-bold tracking-tight text-white">{job.original_filename}</h1>
        <p className="mt-1 font-mono text-xs text-ink-500">Job {job.job_id}</p>
      </Reveal>
      <div className="card overflow-hidden">
        <div className="border-b border-ink-800 p-5">
          <div className="mb-3 flex items-end justify-between">
            <span className="text-sm font-semibold text-white">{failed ? 'Stopped' : STAGES[idx]?.[1] || 'Working'}</span>
            <span className="font-mono text-3xl font-bold tabular-nums text-brand-400">{Math.round(job.progress * 100)}<span className="text-lg text-ink-500">%</span></span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-ink-800">
            <motion.div className={`stripes h-full ${failed ? 'bg-rose-500' : 'animate-shimmer bg-brand-400'}`}
              animate={{ width: `${Math.max(2, job.progress * 100)}%` }} transition={{ duration: 0.6, ease: EASE }} />
          </div>
        </div>
        <ol className="divide-y divide-ink-800/70">
          {STAGES.slice(0, -1).map(([key, label], i) => {
            const done = !failed && idx > i
            const current = idx === i && !failed
            return (
              <motion.li key={key} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.03, duration: 0.3 }}
                className={`relative flex items-center gap-3 px-5 py-2.5 text-sm transition-colors ${
                  done ? 'text-ink-300' : current ? 'text-white' : 'text-ink-600'}`}>
                {current && <motion.span layoutId="stage-bar" className="absolute inset-y-0 left-0 w-0.5 bg-brand-400" />}
                <span className={`flex h-5 w-5 items-center justify-center rounded-full border ${
                  done ? 'border-brand-400 bg-brand-400 text-ink-950' : current ? 'border-brand-400' : 'border-ink-700'}`}>
                  {done ? <Check size={12} strokeWidth={3} /> : current ? <Loader2 size={12} className="animate-spin text-brand-400" /> : null}
                </span>
                {label}
              </motion.li>
            )
          })}
        </ol>
        {failed && (
          <div className="flex gap-2 border-t border-rose-900 bg-rose-950/40 p-4 text-sm text-rose-200">
            <XCircle size={18} className="shrink-0" /> {job.error || 'Unknown error'}
          </div>
        )}
      </div>
      {failed && <Link to="/upload" className="btn-ghost">Try another file</Link>}
      {!failed && <p className="text-xs text-ink-500">Analysis runs on the CPU, one job at a time. Short clips usually finish within seconds; the first run also loads models from disk.</p>}
    </div>
  )
}

function Workspace({ job }) {
  const [res, setRes] = useState(null)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)
  const [time, setTime] = useState(0)
  const video = useRef(null)
  const navigate = useNavigate()

  useEffect(() => {
    api.results(job.job_id).then((r) => {
      setRes(r)
      const first = r.segments.find((s) => s.outcome === 'potential_mismatch') || r.segments[0]
      setSelected(first?.index ?? null)
    }).catch((e) => setError(e.message))
  }, [job.job_id])

  const seek = (t, segIndex) => {
    if (segIndex != null) setSelected(segIndex)
    if (video.current) {
      video.current.currentTime = t
      setTime(t)
    }
  }
  const activeSeg = useMemo(
    () => res?.segments.find((s) => time >= s.start_time && time < s.end_time)?.index, [res, time])

  const remove = async () => {
    if (!confirm('Delete this analysis and its stored media? This cannot be undone.')) return
    try { await api.deleteJob(job.job_id); navigate('/reports') } catch (e) { alert(e.message) }
  }

  if (error) return <p className="text-rose-300">Could not load results: {error}</p>
  if (!res) return <Loader2 className="animate-spin text-ink-500" />
  const seg = res.segments.find((s) => s.index === selected)
  const flagged = res.segments.filter((s) => s.outcome === 'potential_mismatch')

  return (
    <div className="space-y-5">
      <Reveal y={12} className="flex flex-wrap items-end justify-between gap-4 border-b border-ink-800 pb-5">
        <div className="min-w-0">
          <div className="eyebrow mb-2">Investigation workspace</div>
          <h1 className="truncate text-3xl font-bold tracking-tight text-white">{res.original_filename}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <OutcomeBadge outcome={res.overall_outcome} />
            <span className="text-sm text-ink-400">{res.overall_explanation}</span>
          </div>
        </div>
        <div className="flex gap-2">
          <a className="btn-ghost" href={api.reportUrl(job.job_id, 'pdf')}><Download size={16} /> PDF</a>
          <a className="btn-ghost" href={api.reportUrl(job.job_id, 'json')}><FileJson size={16} /> JSON</a>
          <button className="btn-danger px-3" onClick={remove} aria-label="Delete analysis"><Trash2 size={16} /></button>
        </div>
      </Reveal>

      {/* Row 1: video + transcript side by side. The transcript is absolutely
          positioned on wide screens so it takes the video's height and scrolls
          internally instead of stretching the row. */}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_430px]">
        <div className="min-w-0 space-y-3">
          <Reveal delay={0.05} className="card overflow-hidden">
            <video ref={video} src={api.videoUrl(job.job_id)} controls preload="metadata"
              className="aspect-video w-full bg-black" onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)} />
          </Reveal>
          {flagged.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="text-ink-400">Jump to a flagged interval:</span>
              {flagged.map((s) => (
                <motion.button key={s.index} whileHover={{ y: -2 }} whileTap={{ scale: 0.96 }} onClick={() => seek(s.start_time, s.index)}
                  className={`rounded-[4px] border px-2 py-0.5 font-mono text-xs ${OUTCOMES.potential_mismatch.soft} ${OUTCOMES.potential_mismatch.text}`}>
                  {s.start_time.toFixed(1)}s
                </motion.button>
              ))}
            </div>
          )}
        </div>
        <Reveal delay={0.08} className="min-w-0 xl:relative">
          <div className="xl:absolute xl:inset-0">
            <TranscriptPanel jobId={job.job_id} transcript={res.transcript} time={time} onSeek={(t) => seek(t)} fill />
          </div>
        </Reveal>
      </div>

      {/* Row 2: details on the left, evidence inspector + summary on the right */}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_430px]">
        <div className="min-w-0 space-y-5">
          <Reveal delay={0.09}><ObjectReportPanel jobId={job.job_id} report={res.object_report} time={time} onSeek={(t) => seek(t)} /></Reveal>
          <Reveal delay={0.1}><Timeline result={res} time={time} selected={selected} active={activeSeg} onSeek={seek} /></Reveal>
          <Reveal><AudioChart result={res} time={time} onSeek={(t) => seek(t)} /></Reveal>
        </div>
        <div className="space-y-5">
          <Reveal delay={0.12}>
            <EvidenceInspector jobId={job.job_id} segment={seg} result={res} onSeek={seek}
              onFeedback={(fb) => setRes((r) => ({ ...r, feedback: [...r.feedback, fb] }))} />
          </Reveal>
          <Reveal><SummaryPanel result={res} /></Reveal>
        </div>
      </div>
    </div>
  )
}
