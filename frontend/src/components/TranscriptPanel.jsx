import { useEffect, useRef } from 'react'
import { Captions, Info } from 'lucide-react'
import { fmtTime } from '../lib/format'

const FLAG_TEXT = {
  low_avg_logprob: 'low decoding confidence',
  possible_no_speech: 'may not be speech',
  repetitive_text: 'repetitive output (possible hallucination)',
  overlaps_music: 'spoken over loud music',
  wrong_script: 'mostly in an unexpected script (likely garbled)',
}

// Time-synced transcript: the current line is highlighted and clicking a line seeks the video.
export default function TranscriptPanel({ transcript, time, onSeek }) {
  const list = useRef(null)
  const segs = transcript?.segments || []
  const current = segs.findIndex((s) => time >= s.start && time < s.end)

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

  return (
    <div className="card p-4">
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

      {segs.length > 0 && (
        <>
          <ol ref={list} className="relative max-h-72 space-y-1 overflow-y-auto pr-1">
            {segs.map((s, i) => (
              <li key={s.id} data-seg={i}>
                <button onClick={() => onSeek(s.start)}
                  className={`flex w-full gap-3 rounded-md px-2 py-1.5 text-left text-sm transition ${
                    i === current ? 'bg-brand-500/15 text-white' : 'text-ink-300 hover:bg-ink-800/60'}`}>
                  <span className="shrink-0 pt-0.5 font-mono text-xs text-ink-500">{fmtTime(s.start)}</span>
                  <span className="min-w-0 flex-1">
                    <span className={s.low_confidence ? 'text-ink-400 italic' : ''}>{s.text}</span>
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
          </p>
        </>
      )}
    </div>
  )
}
