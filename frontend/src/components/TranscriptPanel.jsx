import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Captions, Info, Languages, Loader2 } from 'lucide-react'
import { api } from '../services/api'
import { fmtTime } from '../lib/format'

const FLAG_TEXT = {
  low_avg_logprob: 'low decoding confidence',
  possible_no_speech: 'may not be speech',
  repetitive_text: 'repetitive output (possible hallucination)',
  overlaps_music: 'spoken over loud music',
  wrong_script: 'mostly in an unexpected script (likely garbled)',
}

// Time-synced transcript: the current line is highlighted and clicking a line seeks the video.
// Translations are requested on demand and shown under each original line.
// `fill`: stretch to the parent's height (used beside the video); the line list
// then takes the remaining space and scrolls.
export default function TranscriptPanel({ jobId, transcript, time, onSeek, fill = false }) {
  const list = useRef(null)
  const segs = transcript?.segments || []
  const current = segs.findIndex((s) => time >= s.start && time < s.end)
  const tr = useTranslations(jobId, transcript)

  useEffect(() => {
    if (current < 0 || !list.current) return
    const el = list.current.querySelector(`[data-seg="${current}"]`)
    if (!el) return
    // Scroll inside the panel only, never the whole page.
    const box = list.current
    const top = el.offsetTop // the <ol> is `relative`, so this is relative to the list
    if (top < box.scrollTop || top + el.offsetHeight > box.scrollTop + box.clientHeight) {
      box.scrollTo({ top: top - box.clientHeight / 3, behavior: 'smooth' })
    }
  }, [current])

  const shown = tr.shown ? tr.states[tr.shown]?.result : null
  const byId = new Map((shown?.segments || []).map((s) => [s.id, s]))

  return (
    <div className={`card flex flex-col p-4 ${fill ? 'xl:h-full' : ''}`}>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-sm font-medium"><Captions size={16} /> Speech transcript</span>
        {transcript?.status === 'completed' && (
          <span className="text-xs text-ink-400">
            {transcript.language_name}
            {transcript.language_probability != null && ` (detected, ${Math.round(transcript.language_probability * 100)}%)`}
            {transcript.task === 'translate' && ', translated to English'}
            {' · '}{transcript.model}
          </span>
        )}
      </div>

      {!transcript && <p className="text-sm text-ink-400">This analysis was made before speech-to-text was added. Re-upload the video to get a transcript.</p>}
      {transcript && transcript.status !== 'completed' && (
        <p className={`text-sm ${transcript.status === 'failed' ? 'text-rose-300' : 'text-ink-400'}`}>{transcript.reason}</p>
      )}
      {transcript?.status === 'completed' && segs.length === 0 && (
        <p className="text-sm text-ink-400">Whisper ran on the speech regions but produced no text.</p>
      )}

      {transcript?.notes?.length > 0 && (
        <ul className="mb-2 space-y-1">
          {transcript.notes.map((n) => (
            <li key={n} className="flex gap-1.5 text-xs text-ink-400"><Info size={12} className="mt-0.5 shrink-0 text-brand-400" />{n}</li>
          ))}
        </ul>
      )}

      {segs.length > 0 && <TranslateBar tr={tr} source={transcript.language} />}

      {segs.length > 0 && (
        <>
          <ol ref={list} className={`relative max-h-80 space-y-1 overflow-y-auto pr-1 ${fill ? 'xl:max-h-none xl:min-h-0 xl:flex-1' : ''}`}>
            {segs.map((s, i) => (
              <li key={s.id} data-seg={i}>
                <button onClick={() => onSeek(s.start)}
                  className={`flex w-full gap-3 rounded-md px-2 py-1.5 text-left text-sm transition ${
                    i === current ? 'bg-brand-500/15 text-white' : 'text-ink-300 hover:bg-ink-800/60'}`}>
                  <span className="shrink-0 pt-0.5 font-mono text-xs text-ink-500">{fmtTime(s.start)}</span>
                  <span className="min-w-0 flex-1">
                    <span className={s.low_confidence ? 'text-ink-400 italic' : ''}>{s.text}</span>
                    <AnimatePresence>
                      {byId.has(s.id) && (
                        <motion.span initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
                          className="mt-1 block border-l-2 border-brand-400 pl-2 text-ink-100">
                          {byId.get(s.id).text}
                          {byId.get(s.id).repetitive && (
                            <span className="ml-1 text-[11px] text-amber-300/80">(repetitive translation, may be a model loop)</span>
                          )}
                        </motion.span>
                      )}
                    </AnimatePresence>
                    {s.flags.length > 0 && (
                      <span className="mt-0.5 flex items-center gap-1 text-[11px] text-amber-300/80">
                        <Info size={11} /> {s.flags.map((f) => FLAG_TEXT[f] || f).join(', ')}
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 pt-0.5 text-[11px] text-ink-500" title="exp(average token log-probability); not a calibrated accuracy">
                    {Math.round(s.confidence * 100)}%
                  </span>
                </button>
              </li>
            ))}
          </ol>
          <p className="mt-2 text-xs text-ink-500">
            Generated locally by Whisper. Word errors are likely with accents, music, overlapping voices or
            non-English speech. Grey italic lines have low decoding confidence. The transcript is evidence
            for review only and does not change the outcome.
            {shown && ` Translation by ${shown.model}; machine translation can change meaning, and errors in the transcript carry over.`}
          </p>
        </>
      )}
    </div>
  )
}

function useTranslations(jobId, transcript) {
  const [langs, setLangs] = useState(null)
  const [states, setStates] = useState({})
  const [shown, setShown] = useState(null)
  const [error, setError] = useState(null)
  const ok = transcript?.status === 'completed' && transcript.segments?.length > 0

  useEffect(() => {
    if (!ok) return
    api.translationLanguages().then(setLangs).catch(() => {})
    api.translations(jobId).then((s) => {
      setStates(s)
      const done = Object.keys(s).find((k) => s[k]?.status === 'completed')
      if (done) setShown(done)
    }).catch(() => {})
  }, [jobId, ok])

  // Poll while any translation is queued or running.
  const busy = Object.values(states).some((s) => s && (s.status === 'queued' || s.status === 'running'))
  useEffect(() => {
    if (!busy) return
    const t = setInterval(() => {
      api.translations(jobId).then((s) => {
        setStates(s)
        const justDone = Object.keys(s).find((k) => s[k]?.status === 'completed' && states[k]?.status !== 'completed')
        if (justDone) setShown(justDone)
      }).catch(() => {})
    }, 1500)
    return () => clearInterval(t)
  }, [busy, jobId, states])

  const request = async (lang) => {
    setError(null)
    if (states[lang]?.status === 'completed') { setShown(lang); return }
    try {
      const st = await api.translate(jobId, lang)
      setStates((o) => ({ ...o, [lang]: st }))
    } catch (e) { setError(e.message) }
  }
  return { langs, states, shown, setShown, request, error, busy }
}

function TranslateBar({ tr, source }) {
  const [target, setTarget] = useState('en')
  if (!tr.langs) return null
  const options = Object.entries(tr.langs.languages).filter(([k]) => k !== source)
  if (!tr.langs.languages[source]) {
    return <p className="mb-2 text-xs text-ink-500">Translation is not available for this transcript language.</p>
  }
  const st = tr.states[target]
  const running = st && (st.status === 'queued' || st.status === 'running')
  const done = Object.entries(tr.states).filter(([, s]) => s?.status === 'completed')

  return (
    <div className="mb-3 rounded-md border border-ink-800 bg-ink-950/60 p-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <Languages size={15} className="text-brand-400" />
        <span className="text-xs font-semibold text-ink-200">Translate to</span>
        <select value={options.some(([k]) => k === target) ? target : options[0]?.[0]}
          onChange={(e) => setTarget(e.target.value)}
          className="rounded-[4px] border border-ink-700 bg-ink-950 px-2 py-1 text-xs focus:border-brand-400 focus:outline-none">
          {options.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <button className="btn-primary px-3 py-1 text-xs" disabled={running} onClick={() => tr.request(target)}>
          {running ? <><Loader2 size={13} className="animate-spin" /> {st.stage} {Math.round((st.progress || 0) * 100)}%</>
            : st?.status === 'completed' ? 'Show' : 'Translate'}
        </button>
        {done.length > 0 && (
          <div className="ml-auto flex flex-wrap gap-1">
            {done.map(([k]) => (
              <button key={k} onClick={() => tr.setShown(tr.shown === k ? null : k)}
                className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold transition-colors ${
                  tr.shown === k ? 'border-brand-400 bg-brand-400 text-ink-950' : 'border-ink-700 text-ink-300 hover:border-ink-500'}`}>
                {tr.langs.languages[k] || k}
              </button>
            ))}
          </div>
        )}
      </div>
      {st?.status === 'failed' && <p className="mt-1.5 text-xs text-rose-300">Translation failed: {st.error}</p>}
      {tr.error && <p className="mt-1.5 text-xs text-rose-300">{tr.error}</p>}
      {!tr.langs.downloaded && !running && (
        <p className="mt-1.5 text-[11px] text-ink-500">
          The first translation downloads the model (about {tr.langs.download_mb / 1000} GB) and needs about 3 GB of RAM while it runs.
        </p>
      )}
    </div>
  )
}
