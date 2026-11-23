// Hero animation: a miniature EchoVision analysis that loops through three clips.
// The video panel shows a YOLO-style detection box, the audio panel an animated
// waveform with the detected sound, a playhead sweeps the outcome timeline, and
// the verdict appears at the end. Purely decorative (aria-hidden), no network use.
import { useEffect, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion'
import { AudioLines, Bus, Check, Dog, HelpCircle, PersonStanding, ScanEye, X } from 'lucide-react'
import { EASE } from './motion'
import { OUTCOMES } from '../lib/format'

const SCENES = [
  {
    obj: 'dog', Icon: Dog, conf: 0.94, box: { left: '32%', top: '20%', width: '36%', height: '66%' },
    sound: 'Bark', sconf: 0.88, outcome: 'consistent', note: 'Bark matches the visible dog',
    segs: ['i', 'c', 'c', 'c'], event: [10, 26],
  },
  {
    obj: 'bus', Icon: Bus, conf: 0.91, box: { left: '16%', top: '24%', width: '60%', height: '56%' },
    sound: 'Meow', sconf: 0.81, outcome: 'potential_mismatch', note: 'Meow heard, but no cat is visible',
    segs: ['i', 'm', 'm', 'm'], event: [14, 30],
  },
  {
    obj: 'person', Icon: PersonStanding, conf: 0.89, box: { left: '40%', top: '12%', width: '24%', height: '78%' },
    sound: 'Thunder', sconf: 0.77, outcome: 'insufficient_evidence', note: 'Thunder usually comes from off-screen',
    segs: ['c', 'i', 'i', 'i'], event: [20, 36],
  },
]
const SEG = { c: OUTCOMES.consistent.hex, m: OUTCOMES.potential_mismatch.hex, i: OUTCOMES.insufficient_evidence.hex }
const VERDICT_ICON = { consistent: Check, potential_mismatch: X, insufficient_evidence: HelpCircle }
const BARS = Array.from({ length: 44 }, (_, i) => 0.22 + 0.78 * Math.abs(Math.sin(i * 1.7) * Math.cos(i * 0.45)))
const CYCLE_MS = 6200
const SWEEP = 3.6 // seconds for the playhead to cross the clip
// Exits must not inherit the delayed entrance transition, or AnimatePresence
// (mode="wait") would hold the old verdict for the whole delay before the new one starts.
const QUICK_EXIT = { opacity: 0, transition: { duration: 0.15, delay: 0 } }

export default function HeroScope() {
  const reduce = useReducedMotion()
  const [i, setI] = useState(0)
  useEffect(() => {
    if (reduce) return
    const t = setInterval(() => setI((x) => (x + 1) % SCENES.length), CYCLE_MS)
    return () => clearInterval(t)
  }, [reduce])

  const s = SCENES[i]
  const o = OUTCOMES[s.outcome]
  const Verdict = VERDICT_ICON[s.outcome]
  const verdictDelay = reduce ? 0 : SWEEP * 0.55

  return (
    <motion.div aria-hidden className="relative mx-auto w-full max-w-[520px] select-none"
      initial={reduce ? false : { opacity: 0, y: 24, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.9, ease: EASE, delay: 0.35 }}>
      <div className="absolute -inset-8 -z-10 rounded-full bg-brand-400/10 blur-3xl" />
      <div className="rounded-xl border border-ink-700 bg-ink-900/85 p-3 shadow-2xl backdrop-blur">
        {/* window chrome */}
        <div className="mb-3 flex items-center gap-1.5 px-1">
          <span className="h-2.5 w-2.5 rounded-full bg-ink-700" />
          <span className="h-2.5 w-2.5 rounded-full bg-ink-700" />
          <span className="h-2.5 w-2.5 rounded-full bg-ink-700" />
          <span className="ml-2 font-mono text-[10px] text-ink-500">echovision · live analysis</span>
          <span className="ml-auto flex gap-1">
            {SCENES.map((_, k) => (
              <span key={k} className={`h-1 w-4 rounded-full transition-colors duration-500 ${k === i ? 'bg-brand-400' : 'bg-ink-700'}`} />
            ))}
          </span>
        </div>

        {/* video panel with detection box */}
        <div className="relative aspect-video overflow-hidden rounded-md border border-ink-800 bg-ink-950"
          style={{
            backgroundImage: 'linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)',
            backgroundSize: '24px 24px',
          }}>
          {!reduce && (
            <motion.div className="absolute inset-x-0 h-14 bg-gradient-to-b from-transparent via-brand-400/10 to-transparent"
              animate={{ top: ['-20%', '110%'] }} transition={{ duration: 2.6, repeat: Infinity, ease: 'linear' }} />
          )}
          <AnimatePresence mode="wait">
            <motion.div key={i} className="absolute rounded-[3px] border-2 border-brand-400" style={s.box}
              initial={reduce ? false : { opacity: 0, scale: 1.12 }} animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.96 }} transition={{ duration: 0.45, ease: EASE }}>
              <span className="absolute -top-[18px] -left-[2px] rounded-t-[2px] bg-brand-400 px-1.5 py-px text-[10px] font-bold text-ink-950">
                {s.obj} {s.conf.toFixed(2)}
              </span>
              <s.Icon className="absolute inset-0 m-auto h-1/2 w-1/2 text-ink-500" strokeWidth={1.2} />
            </motion.div>
          </AnimatePresence>
          <span className="absolute bottom-2 left-2 flex items-center gap-1 rounded-[3px] bg-ink-950/85 px-1.5 py-0.5 text-[10px] text-ink-300">
            <ScanEye size={11} /> YOLO · picture
          </span>
        </div>

        {/* link node between the two witnesses */}
        <div className="relative flex h-9 items-center justify-center">
          <div className="absolute inset-y-0 left-1/2 w-px bg-gradient-to-b from-brand-400/60 to-violet-400/60" />
          <span className="relative z-10 flex h-7 w-7 items-center justify-center rounded-full border-2 border-ink-700 bg-ink-950">
            <AnimatePresence mode="wait">
              <motion.span key={i} className="absolute inset-[-2px] flex items-center justify-center rounded-full border-2 bg-ink-950"
                style={{ borderColor: o.hex, color: o.hex }}
                initial={reduce ? false : { scale: 0.4, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={QUICK_EXIT}
                transition={{ delay: verdictDelay, type: 'spring', stiffness: 420, damping: 18 }}>
                <Verdict size={14} strokeWidth={3} />
              </motion.span>
            </AnimatePresence>
          </span>
        </div>

        {/* audio + timeline share one playhead */}
        <div className="relative">
          <div className="relative rounded-md border border-ink-800 bg-ink-950 px-3 pb-2 pt-7">
            <AnimatePresence mode="wait">
              <motion.span key={i}
                className="absolute top-2 flex items-center gap-1 rounded-[3px] bg-violet-400 px-1.5 py-px text-[10px] font-bold text-ink-950"
                style={{ left: `calc(12px + ${(s.event[0] / BARS.length) * 100}% * 0.94)` }}
                initial={reduce ? false : { opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={QUICK_EXIT}
                transition={{ duration: 0.35, delay: reduce ? 0 : 0.6 }}>
                <AudioLines size={11} /> {s.sound} {s.sconf.toFixed(2)}
              </motion.span>
            </AnimatePresence>
            <div className="flex h-14 items-center gap-[3px]">
              {BARS.map((h, k) => {
                const on = k >= s.event[0] && k <= s.event[1]
                return (
                  <span key={k}
                    className={`block flex-1 animate-wave rounded-full transition-colors duration-500 ${on ? 'bg-violet-400' : 'bg-ink-700'}`}
                    style={{ height: `${h * 100}%`, animationDelay: `${(k % 11) * -0.13}s`, animationDuration: `${1.05 + (k % 5) * 0.17}s` }} />
                )
              })}
            </div>
            <span className="absolute right-2 top-2 flex items-center gap-1 text-[10px] text-ink-500">
              <AudioLines size={11} /> YAMNet · sound
            </span>
          </div>

          <div className="mt-2.5 flex items-center gap-2 px-1">
            <span className="w-12 font-mono text-[9px] uppercase tracking-wider text-ink-500">Outcome</span>
            <div className="relative h-2.5 flex-1 overflow-hidden rounded-[2px] bg-ink-800">
              <motion.div key={i} className="absolute inset-0 flex"
                initial={reduce ? false : { clipPath: 'inset(0 100% 0 0)' }} animate={{ clipPath: 'inset(0 0% 0 0)' }}
                transition={{ duration: SWEEP, ease: 'linear' }}>
                {s.segs.map((c, k) => (
                  <span key={k} className="h-full flex-1 border-r border-ink-950 last:border-0" style={{ background: SEG[c] }} />
                ))}
              </motion.div>
            </div>
          </div>

          {!reduce && (
            <div className="pointer-events-none absolute inset-y-0 left-3 right-3">
              <motion.div key={i} className="absolute -top-1 -bottom-1 w-0.5 rounded-full bg-white/85 shadow-[0_0_10px_rgba(255,255,255,0.6)]"
                initial={{ left: '0%', opacity: 1 }} animate={{ left: '100%', opacity: [1, 1, 0] }}
                transition={{ duration: SWEEP, ease: 'linear', opacity: { duration: SWEEP + 0.4, times: [0, 0.9, 1] } }} />
            </div>
          )}
        </div>

        {/* verdict */}
        <div className="mt-3 flex min-h-[26px] items-center px-1">
          <AnimatePresence mode="wait">
            <motion.div key={i} className="flex items-center gap-2"
              initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={QUICK_EXIT}
              transition={{ delay: verdictDelay, duration: 0.35 }}>
              <span className={`rounded-[4px] border px-2 py-0.5 text-[11px] font-semibold ${o.soft} ${o.text}`}>{o.short}</span>
              <span className="text-xs text-ink-400">{s.note}</span>
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </motion.div>
  )
}
