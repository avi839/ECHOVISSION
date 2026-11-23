import { Link } from 'react-router-dom'
import { motion, useReducedMotion } from 'framer-motion'
import {
  ArrowRight, AudioLines, Captions, Clock3, FileText, GitMerge, ScanEye, ShieldCheck, UploadCloud,
} from 'lucide-react'
import { api } from '../services/api'
import usePolling from '../hooks/usePolling'
import OutcomeBadge, { StatusBadge } from '../components/OutcomeBadge'
import AnalysisGallery from '../components/AnalysisGallery'
import { BottomGlow, CountUp, EASE, Marquee, Reveal, Spotlight, Stagger } from '../components/motion'
import HeroWave from '../components/HeroWave'
import { fmtDate } from '../lib/format'

const CAPABILITIES = [
  [AudioLines, 'Sound events', '521 AudioSet classes per 0.48 s patch', 'YAMNet'],
  [ScanEye, 'Object detection', '80 COCO classes on sampled frames', 'YOLO11n'],
  [Captions, 'Speech to text', 'Timestamped transcript in about 100 languages', 'Whisper, local'],
  [GitMerge, 'Event alignment', 'Multi-event windows with sync tolerance', 'Custom'],
  [ShieldCheck, 'Uncertainty-aware fusion', 'Consistent, mismatch, or needs review', 'Custom'],
  [FileText, 'Evidence reports', 'Annotated frames, PDF and JSON export', 'ReportLab'],
]

// A small sample of the real label vocabularies the models use.
const SOUNDS = ['Speech', 'Dog', 'Bark', 'Car horn', 'Applause', 'Music', 'Siren', 'Rain', 'Meow',
  'Footsteps', 'Typing', 'Train horn', 'Laughter', 'Helicopter', 'Bird song', 'Glass shatter',
  'Engine idling', 'Crowd', 'Knock', 'Thunder']
const OBJECTS = ['person', 'dog', 'car', 'bus', 'bicycle', 'cat', 'laptop', 'cell phone', 'bird',
  'truck', 'horse', 'tv', 'train', 'airplane', 'boat', 'keyboard', 'cup', 'sink', 'clock', 'motorcycle']

const STEPS = [
  ['01', 'Validate', 'Magic bytes, FFprobe and a real decode check before anything runs.'],
  ['02', 'Listen', 'YAMNet labels sounds over time and Whisper transcribes any speech.'],
  ['03', 'Look', 'YOLO detects objects in frames sampled every half second.'],
  ['04', 'Align and fuse', 'Events are matched in time and scored for compatibility, off-screen sources and quality.'],
  ['05', 'Explain', 'Every interval gets an outcome, a reason, and the evidence behind it.'],
]

export default function Dashboard() {
  const jobs = usePolling(api.jobs, 3000)
  const health = usePolling(api.health, 15000)
  const list = jobs.data || []
  const count = (pred) => list.filter(pred).length

  return (
    <div>
      <Hero health={health} />

      {/* Capability grid with hairline dividers, like a product strip */}
      <section className="relative overflow-hidden border-b border-ink-800">
        <div className="mx-auto max-w-[1320px] px-5 pb-16 md:px-8">
          <Reveal className="mb-6 text-center label">What EchoVision checks in every video</Reveal>
          <Stagger className="grid grid-cols-2 border-t border-ink-800 md:grid-cols-3 lg:grid-cols-6" gap={0.05}>
            {CAPABILITIES.map(([Icon, title, text, tag]) => (
              <Spotlight key={title} className="group h-full border-b border-r border-ink-800 p-5 transition-colors hover:bg-ink-900/60 lg:border-b-0 [&:nth-child(6n)]:border-r-0">
                <Icon size={22} className="mb-4 text-ink-200 transition-colors group-hover:text-brand-400" strokeWidth={1.6} />
                <div className="text-sm font-semibold text-white">{title}</div>
                <div className="mt-1 text-sm text-ink-400">{text}</div>
                <div className="mt-3 text-[11px] text-ink-600">{tag}</div>
              </Spotlight>
            ))}
          </Stagger>
        </div>
        <BottomGlow />
      </section>

      {/* Vocabulary marquee */}
      <section className="border-b border-ink-800 py-10">
        <Reveal className="eyebrow mb-6 text-center">What the models can recognise</Reveal>
        <div className="space-y-3">
          <Marquee items={SOUNDS} duration={50} render={(t) => <Chip icon={AudioLines}>{t}</Chip>} />
          <Marquee items={OBJECTS} reverse duration={55} render={(t) => <Chip icon={ScanEye}>{t}</Chip>} />
        </div>
        <p className="mt-5 text-center text-xs text-ink-600">A sample of the 521 sound and 80 object classes. Anything outside them is reported as uncertain, not guessed.</p>
      </section>

      {/* Stats + recent analyses */}
      <section className="mx-auto max-w-[1320px] px-5 py-16 md:px-8">
        <div className="grid gap-10 lg:grid-cols-[320px_1fr]">
          <Reveal>
            <h2 className="text-2xl font-bold tracking-tight text-white">Your analyses</h2>
            <p className="mt-2 text-sm text-ink-400">Stored locally on this machine. Click a video to open its investigation workspace.</p>
            <div className="mt-6 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-ink-800 bg-ink-800">
              <Stat label="Total" value={list.length} />
              <Stat label="Consistent" value={count((j) => j.overall_outcome === 'consistent')} color="text-emerald-300" />
              <Stat label="Mismatch" value={count((j) => j.overall_outcome === 'potential_mismatch')} color="text-rose-300" />
              <Stat label="Needs review" value={count((j) => j.overall_outcome === 'insufficient_evidence')} color="text-amber-300" />
            </div>
            <Link to="/reports" className="link-arrow mt-5 text-sm">All reports <ArrowRight size={14} /></Link>
          </Reveal>
          <Reveal delay={0.1}>
            {jobs.error && <div className="card p-5 text-sm text-rose-300">Could not load jobs: {jobs.error.message}</div>}
            {jobs.loading && !jobs.data && <div className="card"><SkeletonRows /></div>}
            {!jobs.loading && list.length === 0 && !jobs.error && (
              <div className="card flex flex-col items-center gap-3 p-10 text-center">
                <UploadCloud className="text-ink-500" />
                <p className="text-sm text-ink-400">No analyses yet.</p>
                <Link to="/upload" className="btn-primary">Analyse your first video</Link>
              </div>
            )}
            <AnalysisGallery jobs={list.slice(0, 5)} />
          </Reveal>
        </div>
      </section>

      {/* How it works: yellow cards */}
      <section className="border-t border-ink-800 bg-ink-900/40">
        <div className="mx-auto max-w-[1320px] px-5 py-16 md:px-8">
          <Reveal className="mb-10 max-w-2xl">
            <div className="eyebrow mb-2">How it works</div>
            <h2 className="text-3xl font-bold tracking-tight text-white">Two independent witnesses, one careful judge.</h2>
            <p className="mt-3 text-ink-400">
              Sound and picture are analysed separately, then compared interval by interval. When the
              evidence is weak or a source could be off-screen, EchoVision abstains instead of guessing.
            </p>
          </Reveal>
          <Stagger className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5" gap={0.08}>
            {STEPS.map(([n, title, text]) => (
              <motion.div key={n} whileHover={{ y: -4 }} transition={{ duration: 0.25, ease: EASE }}
                className="group flex h-full flex-col rounded-md bg-brand-400 p-5 text-ink-950">
                <div className="font-mono text-xs font-semibold opacity-60">{n}</div>
                <div className="mt-6 text-lg font-bold leading-tight">{title}</div>
                <p className="mt-2 text-sm leading-snug opacity-80">{text}</p>
              </motion.div>
            ))}
          </Stagger>
          <Reveal className="mt-10 text-center text-sm text-ink-400">
            Ready to check a clip?{' '}
            <Link to="/upload" className="font-semibold text-brand-400 hover:underline">Upload a video <ArrowRight size={13} className="inline" /></Link>
          </Reveal>
        </div>
      </section>
    </div>
  )
}

function Hero({ health }) {
  const reduce = useReducedMotion()
  const line = (delay) => ({ initial: reduce ? false : { opacity: 0, y: 28 }, animate: { opacity: 1, y: 0 },
    transition: { duration: 0.8, ease: EASE, delay } })
  return (
    <section className="relative overflow-hidden bg-gradient-to-b from-ink-950 via-ink-900 to-ink-950">
      {/* Sound waves behind the headline: strongest on the right, fading out under the text */}
      <div aria-hidden className="pointer-events-none absolute inset-y-0 -right-[4%] w-full opacity-40 lg:w-[72%] lg:opacity-100"
        style={{ maskImage: 'linear-gradient(to right, transparent, #000 28%, #000 88%, transparent)',
          WebkitMaskImage: 'linear-gradient(to right, transparent, #000 28%, #000 88%, transparent)' }}>
        <HeroWave />
      </div>
      <div className="relative z-10 mx-auto max-w-[1320px] px-5 pb-24 pt-20 md:px-8 md:pt-28">
        <div className="min-w-0">
        <motion.h1 {...line(0.05)} className="max-w-4xl text-5xl font-extrabold leading-[1.02] tracking-[-0.035em] text-white md:text-7xl">
          Hear it. See it.
        </motion.h1>
        <motion.h1 {...line(0.18)} className="max-w-4xl text-5xl font-extrabold leading-[1.05] tracking-[-0.035em] text-white md:text-7xl">
          Check if they <span className="text-brand-400">agree.</span>
        </motion.h1>
        <motion.p {...line(0.32)} className="mt-6 max-w-xl text-lg leading-relaxed text-ink-300">
          EchoVision analyses the audio and the picture of a video separately, aligns their events in time,
          and shows you exactly where they match, where they conflict, and where it cannot tell.
        </motion.p>
        <motion.div {...line(0.44)} className="mt-8 flex flex-wrap gap-3">
          <Link to="/upload" className="btn-primary px-6 py-3 text-base">Analyse a video</Link>
          <Link to="/reports" className="btn-ghost px-6 py-3 text-base">View reports</Link>
        </motion.div>
        <motion.div {...line(0.56)} className="mt-8"><HealthLine health={health} /></motion.div>
        </div>
      </div>
    </section>
  )
}

function HealthLine({ health }) {
  if (health.error) {
    return <p className="text-sm text-rose-300">Backend not reachable. Start it with <code>backend\run.ps1</code>.</p>
  }
  const h = health.data
  if (!h) return <p className="text-sm text-ink-600">Checking backend...</p>
  const missing = Object.entries(h.checks).filter(([, v]) => v === false).map(([k]) => k)
  return (
    <div className="flex items-center gap-2 text-sm text-ink-400">
      <span className="relative flex h-2 w-2">
        <span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-60 ${missing.length ? 'bg-amber-400' : 'bg-emerald-400'}`} />
        <span className={`relative inline-flex h-2 w-2 rounded-full ${missing.length ? 'bg-amber-400' : 'bg-emerald-400'}`} />
      </span>
      {missing.length ? `Backend degraded: missing ${missing.join(', ')}` : 'Backend online. Models run locally on CPU.'}
    </div>
  )
}

function Chip({ icon: Icon, children }) {
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap rounded-full border border-ink-800 bg-ink-900 px-4 py-2 text-sm text-ink-200">
      <Icon size={14} className="text-brand-400" /> {children}
    </span>
  )
}

function Stat({ label, value, color = 'text-white' }) {
  return (
    <div className="bg-ink-950 p-4">
      <div className="label">{label}</div>
      <div className={`mt-1 text-3xl font-bold tabular-nums ${color}`}><CountUp value={value} /></div>
    </div>
  )
}

function SkeletonRows() {
  return (
    <div className="space-y-3 p-5">
      {[0, 1, 2].map((i) => <div key={i} className="h-8 animate-pulse rounded bg-ink-800/70" />)}
    </div>
  )
}

export function JobTable({ jobs, actions }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-ink-800 text-left">
          <tr className="[&>th]:label [&>th]:px-4 [&>th]:py-3">
            <th>File</th><th>Status</th><th>Outcome</th><th>Duration</th><th>Created</th>{actions && <th />}
          </tr>
        </thead>
        <tbody className="divide-y divide-ink-800">
          {jobs.map((j, i) => (
            <motion.tr key={j.job_id} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }}
              transition={{ delay: Math.min(i, 10) * 0.035, duration: 0.35, ease: EASE }}
              className="group transition-colors hover:bg-ink-800/40">
              <td className="max-w-xs truncate px-4 py-3">
                <Link to={`/jobs/${j.job_id}`} className="font-medium text-white group-hover:text-brand-400">
                  {j.original_filename}
                  <ArrowRight size={13} className="ml-1 inline -translate-x-1 opacity-0 transition-all group-hover:translate-x-0 group-hover:opacity-100" />
                </Link>
              </td>
              <td className="px-4 py-3">
                <StatusBadge status={j.status} />
                {j.status === 'running' && <span className="ml-2 text-xs text-ink-400">{Math.round(j.progress * 100)}%</span>}
              </td>
              <td className="px-4 py-3">{j.overall_outcome ? <OutcomeBadge outcome={j.overall_outcome} short /> : <span className="text-ink-600">-</span>}</td>
              <td className="px-4 py-3 tabular-nums text-ink-400"><Clock3 size={12} className="mr-1 inline" />{j.duration ? `${j.duration.toFixed(1)} s` : '-'}</td>
              <td className="px-4 py-3 text-ink-400">{fmtDate(j.created_at)}</td>
              {actions && <td className="px-4 py-3 text-right">{actions(j)}</td>}
            </motion.tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
