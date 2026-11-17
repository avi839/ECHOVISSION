import { useMemo, useRef } from 'react'
import { OUTCOMES, fmtTime } from '../lib/format'

const MAX_LANES = 6

// Picks the labels with the longest total presence so the timeline stays readable.
function lanes(events, modality) {
  const byLabel = new Map()
  for (const e of events) {
    if (e.modality !== modality) continue
    if (!byLabel.has(e.label)) byLabel.set(e.label, [])
    byLabel.get(e.label).push(e)
  }
  return [...byLabel.entries()]
    .map(([label, evs]) => ({ label, evs, total: evs.reduce((a, e) => a + e.end_time - e.start_time, 0) }))
    .sort((a, b) => b.total - a.total)
    .slice(0, MAX_LANES)
}

export default function Timeline({ result, time, selected, active, onSeek }) {
  const duration = Math.max(result.media.duration, ...result.segments.map((s) => s.end_time))
  const track = useRef(null)
  const audioLanes = useMemo(() => lanes(result.events, 'audio'), [result])
  const visualLanes = useMemo(() => lanes(result.events, 'visual'), [result])
  const pos = (t) => `${(t / duration) * 100}%`
  const width = (a, b) => `${Math.max(0.3, ((b - a) / duration) * 100)}%`

  const clickTrack = (e) => {
    const r = track.current.getBoundingClientRect()
    const t = ((e.clientX - r.left) / r.width) * duration
    onSeek(Math.max(0, Math.min(duration, t)))
  }

  const ticks = []
  const step = duration > 120 ? 20 : duration > 60 ? 10 : duration > 20 ? 5 : duration > 8 ? 2 : 1
  for (let t = 0; t <= duration; t += step) ticks.push(t)

  return (
    <div className="card p-4">
      <div className="mb-3 flex items-center justify-between">
        <span className="text-sm font-medium">Event timeline</span>
        <div className="flex gap-3 text-xs text-ink-400">
          {Object.entries(OUTCOMES).map(([k, o]) => (
            <span key={k} className="flex items-center gap-1"><span className={`h-2 w-2 rounded-full ${o.bg}`} />{o.short}</span>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-[120px_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs">
        <div />
        <div className="relative h-4 text-ink-500">
          {ticks.map((t) => <span key={t} className="absolute -translate-x-1/2" style={{ left: pos(t) }}>{fmtTime(t).slice(0, 5)}</span>)}
        </div>

        <div className="self-center font-medium text-ink-300">Outcome</div>
        <div ref={track} className="relative h-8 cursor-pointer rounded bg-ink-800/60" onClick={clickTrack}>
          {result.segments.map((s) => (
            <button key={s.index} title={`${OUTCOMES[s.outcome].label} ${fmtTime(s.start_time)}-${fmtTime(s.end_time)}`}
              onClick={(e) => { e.stopPropagation(); onSeek(s.start_time, s.index) }}
              className={`absolute top-0 h-full border-x border-ink-950 ${OUTCOMES[s.outcome].bg} transition
                ${selected === s.index ? 'opacity-100 ring-2 ring-white' : active === s.index ? 'opacity-90' : 'opacity-60 hover:opacity-85'}`}
              style={{ left: pos(s.start_time), width: width(s.start_time, s.end_time) }} />
          ))}
          <Playhead left={pos(time)} />
        </div>

        <LaneGroup title="Audio" lanes={audioLanes} color="bg-violet-400" pos={pos} width={width} time={time} onSeek={onSeek} />
        <LaneGroup title="Visual" lanes={visualLanes} color="bg-brand-400" pos={pos} width={width} time={time} onSeek={onSeek} />
      </div>
      <p className="mt-3 text-xs text-ink-500">
        Click a segment or event to jump the video there. Lanes show the {MAX_LANES} longest-present labels per modality; bar opacity reflects model confidence.
      </p>
    </div>
  )
}

function LaneGroup({ title, lanes, color, pos, width, time, onSeek }) {
  return (
    <>
      <div className="col-span-2 mt-2 text-[11px] font-semibold uppercase tracking-wide text-ink-500">{title}</div>
      {lanes.length === 0 && <><div className="text-ink-600">none</div><div /></>}
      {lanes.map((l) => (
        <Lane key={l.label} lane={l} color={color} pos={pos} width={width} time={time} onSeek={onSeek} />
      ))}
    </>
  )
}

function Lane({ lane, color, pos, width, time, onSeek }) {
  return (
    <>
      <div className="truncate self-center text-ink-300" title={lane.label}>{lane.label}</div>
      <div className="relative h-4 rounded bg-ink-800/40">
        {lane.evs.map((e) => (
          <button key={e.id} title={`${e.label} ${(e.confidence * 100).toFixed(0)}% (${fmtTime(e.start_time)}-${fmtTime(e.end_time)})`}
            onClick={() => onSeek(e.start_time)}
            className={`absolute top-0.5 h-3 rounded-sm ${color}`}
            style={{ left: pos(e.start_time), width: width(e.start_time, e.end_time), opacity: 0.25 + 0.75 * e.confidence }} />
        ))}
        <Playhead left={pos(time)} thin />
      </div>
    </>
  )
}

function Playhead({ left, thin }) {
  return <div className={`pointer-events-none absolute -top-0.5 -bottom-0.5 ${thin ? 'w-px bg-white/50' : 'w-0.5 bg-white'}`} style={{ left }} />
}
