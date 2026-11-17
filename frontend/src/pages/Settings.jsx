import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Check, RotateCcw, Save } from 'lucide-react'
import { api, clearOptions, loadOptions, saveOptions } from '../services/api'
import { PageTitle, Reveal } from '../components/motion'

const GROUPS = [
  ['Sampling and alignment', [
    ['frame_interval_sec', 'Frame sampling interval', 's', 0.1,
      'How often a video frame is analysed. Smaller values give finer timing but take longer.'],
    ['analysis_window_sec', 'Analysis window', 's', 0.1,
      'Length of each interval that gets its own outcome.'],
    ['alignment_tolerance_sec', 'Alignment tolerance', 's', 0.1,
      'How far outside a window a visual detection can be and still count. This absorbs sampling gaps and small A/V sync offsets.'],
  ]],
  ['Model thresholds', [
    ['audio_event_threshold', 'Audio label threshold', '', 0.01,
      'Minimum YAMNet score for a sound label to become an event.'],
    ['visual_conf_threshold', 'Object detection confidence', '', 0.01,
      'Minimum YOLO confidence for an object detection.'],
    ['min_audio_salience', 'Minimum sound salience', '', 0.01,
      'Sounds weaker than this are ignored when making a decision.'],
  ]],
  ['Decision thresholds', [
    ['mismatch_threshold', 'Mismatch threshold', '', 0.01,
      'The mismatch score needed to flag an interval. Raising it gives fewer flags and more abstentions.'],
    ['consistent_support_threshold', 'Consistency threshold', '', 0.01,
      'The support score needed to call an interval consistent.'],
  ]],
]

export default function Settings() {
  const [cfg, setCfg] = useState(null)
  const [vals, setVals] = useState(null)
  const [saved, setSaved] = useState(false)
  const [err, setErr] = useState(null)

  useEffect(() => {
    api.config().then((c) => {
      setCfg(c)
      setVals({ ...c.defaults, ...(loadOptions() || {}) })
    }).catch((e) => setErr(e.message))
  }, [])

  if (err) return <p className="text-rose-300">Could not load settings: {err}</p>
  if (!cfg || !vals) return null
  const set = (k, v) => { setVals((o) => ({ ...o, [k]: v })); setSaved(false) }

  return (
    <div className="mx-auto max-w-4xl space-y-10 pb-16">
      <PageTitle eyebrow="Settings" title="Analysis options">
        These apply to new analyses from this browser. The default thresholds are starting hypotheses, not
        validated values. Tune them on a validation set with the scripts in <code className="text-ink-200">eval/</code>.
      </PageTitle>

      {GROUPS.map(([title, fields], gi) => (
        <Reveal key={title} delay={gi * 0.05} as="section">
          <h2 className="label mb-3">{title}</h2>
          <div className="grid gap-px overflow-hidden rounded-lg border border-ink-800 bg-ink-800 md:grid-cols-2">
            {fields.map(([key, label, unit, step, help]) => {
              const r = cfg.ranges[key]
              const changed = Number(vals[key]) !== Number(cfg.defaults[key])
              const pct = ((vals[key] - r.min) / (r.max - r.min)) * 100
              return (
                <div key={key} className="space-y-2 bg-ink-950 p-5 transition-colors hover:bg-ink-900 md:odd:last:col-span-2">
                  <div className="flex items-center justify-between">
                    <label htmlFor={key} className="text-sm font-semibold text-white">{label}</label>
                    <span className={`font-mono text-sm tabular-nums ${changed ? 'text-brand-400' : 'text-ink-300'}`}>
                      {Number(vals[key]).toFixed(2)}{unit}
                    </span>
                  </div>
                  <input id={key} type="range" min={r.min} max={r.max} step={step} value={vals[key]}
                    onChange={(e) => set(key, parseFloat(e.target.value))}
                    className="h-1.5 w-full cursor-pointer appearance-none rounded-full"
                    style={{ background: `linear-gradient(to right, var(--color-brand-400) ${pct}%, var(--color-ink-800) ${pct}%)` }} />
                  <div className="flex justify-between text-[11px] text-ink-600">
                    <span>{r.min}{unit}</span>
                    <button className={`transition-colors ${changed ? 'text-ink-400 hover:text-brand-400' : ''}`}
                      onClick={() => set(key, cfg.defaults[key])} disabled={!changed}>default {cfg.defaults[key]}{unit}</button>
                    <span>{r.max}{unit}</span>
                  </div>
                  <p className="text-xs leading-relaxed text-ink-400">{help}</p>
                </div>
              )
            })}
          </div>
        </Reveal>
      ))}

      <Reveal as="section">
        <h2 className="label mb-3">Speech-to-text (Whisper, runs locally)</h2>
        <div className="card space-y-4 p-5">
          <p className="text-sm text-ink-400">The transcript is shown as evidence only and never changes the outcome.</p>
          <Select id="transcription" label="When to transcribe" value={vals.transcription} onChange={(v) => set('transcription', v)}
            options={{ auto: 'Only when speech is heard (recommended)', always: 'Always (whole audio track)', off: 'Off' }} />
          <Select id="whisper_model" label="Model size" value={vals.whisper_model} onChange={(v) => set('whisper_model', v)}
            options={{ tiny: 'tiny: fastest, least accurate (about 75 MB)', base: 'base: balanced (about 140 MB, default)',
              small: 'small: more accurate, slower, about 1.1 GB RAM (about 460 MB download)' }} />
          <Select id="transcription_language" label="Spoken language" value={vals.transcription_language}
            onChange={(v) => set('transcription_language', v)} options={cfg.transcription.languages} />
          <Select id="transcription_task" label="Output" value={vals.transcription_task} onChange={(v) => set('transcription_task', v)}
            options={{ transcribe: 'Text in the spoken language', translate: 'Translate to English' }} />
          <Select id="indic_models" label="Indian languages" value={String(vals.indic_models)}
            onChange={(v) => set('indic_models', v === 'true')}
            options={{ true: 'Use fine-tuned models for Hindi, Tamil, Telugu, Kannada (recommended)', false: 'Use the general model only' }} />
          <Select id="hindustani_script" label="Hindi / Urdu script" value={vals.hindustani_script}
            onChange={(v) => set('hindustani_script', v)}
            options={{ devanagari: 'Devanagari (हिन्दी)', urdu: 'Urdu (اردو)' }} />
          <p className="text-xs text-ink-500">
            The general Whisper models are weak for Indian languages (measured Hindi word error rate: 103% with base,
            55% with small). Fine-tuned models are about 970 MB each, downloaded on first use, and need about 2 GB of RAM
            while running. Spoken Hindi and Urdu sound almost the same, so the script setting decides how either is written.
            Choose the spoken language if you know it; automatic detection can be wrong on short or noisy clips.
          </p>
        </div>
      </Reveal>

      {/* Sticky save bar */}
      <div className="sticky bottom-4 z-30 flex items-center gap-2 rounded-lg border border-ink-700 bg-ink-900/90 p-3 backdrop-blur-xl">
        <button className="btn-primary" onClick={() => { saveOptions(vals); setSaved(true) }}><Save size={16} /> Save settings</button>
        <button className="btn-ghost" onClick={() => { clearOptions(); setVals({ ...cfg.defaults }); setSaved(true) }}>
          <RotateCcw size={16} /> Reset all
        </button>
        <AnimatePresence>
          {saved && (
            <motion.span initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }}
              className="flex items-center gap-1 text-sm font-semibold text-emerald-300"><Check size={15} /> Saved</motion.span>
          )}
        </AnimatePresence>
      </div>

      <Reveal className="card p-5 text-sm text-ink-400">
        <div className="label mb-3">Server limits (set in backend/.env)</div>
        <ul className="grid gap-2 sm:grid-cols-2">
          <li>Maximum upload: <span className="text-ink-200">{cfg.limits.max_upload_mb} MB, {cfg.limits.max_duration_sec} s</span></li>
          <li>Formats: <span className="text-ink-200">{cfg.limits.allowed_extensions.join(', ')}</span></li>
          <li>Retention: <span className="text-ink-200">{cfg.limits.retention_days ? `deleted after ${cfg.limits.retention_days} days` : 'kept until deleted'}</span></li>
          <li>Optional modules: <span className="text-ink-200">Whisper available, CLIP not enabled</span></li>
        </ul>
      </Reveal>
    </div>
  )
}

function Select({ id, label, value, onChange, options }) {
  return (
    <div className="grid gap-1 sm:grid-cols-[180px_1fr] sm:items-center">
      <label htmlFor={id} className="text-sm font-medium text-ink-200">{label}</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)}
        className="rounded-[4px] border border-ink-700 bg-ink-950 px-3 py-2 text-sm transition-colors hover:border-ink-500 focus:border-brand-400 focus:outline-none">
        {Object.entries(options).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
    </div>
  )
}
