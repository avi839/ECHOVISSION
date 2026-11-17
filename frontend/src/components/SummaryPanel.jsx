import { Fragment } from 'react'
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { OUTCOMES } from '../lib/format'

export default function SummaryPanel({ result }) {
  const s = result.summary
  const m = result.media
  const counts = Object.entries(s.window_outcomes).map(([k, v]) => ({ name: OUTCOMES[k].short, value: v, color: OUTCOMES[k].hex }))
  const rows = [
    ['Duration', `${m.duration.toFixed(2)} s`],
    ['Video', `${m.width}x${m.height}, ${m.fps} fps, ${m.video_codec}`],
    ['Audio', m.has_audio ? `${m.audio_codec}, ${m.audio_sample_rate} Hz` : 'none'],
    ['A/V start offset', `${m.av_start_offset.toFixed(3)} s`],
    ['Frames sampled', `${s.sampled_frames} (every ${result.options.frame_interval_sec}s)`],
    ['Events', `${s.audio_event_count} audio, ${s.visual_event_count} visual`],
    ['Processing', `${result.processing.total_sec} s, peak RAM ${result.processing.peak_rss_mb} MB`],
    ['Top-label baseline', OUTCOMES[s.baseline_top_label_outcome]?.short],
  ]
  return (
    <div className="card space-y-4 p-4">
      <div className="label">Analysis summary</div>
      <div className="h-28">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={counts} layout="vertical" margin={{ left: 10 }}>
            <XAxis type="number" hide allowDecimals={false} />
            <YAxis type="category" dataKey="name" tick={{ fill: '#9d9d95', fontSize: 11 }} width={90} />
            <Tooltip cursor={{ fill: '#2a2a27' }} contentStyle={{ background: '#1c1c1a', border: '1px solid #3b3b37', fontSize: 12 }}
              formatter={(v) => [`${v} windows`, '']} />
            <Bar dataKey="value" radius={[0, 4, 4, 0]}>
              {counts.map((c) => <Cell key={c.name} fill={c.color} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
        {rows.map(([k, v]) => (
          <Fragment key={k}><dt className="text-ink-500">{k}</dt><dd className="text-ink-200">{v}</dd></Fragment>
        ))}
      </dl>
      <details className="text-xs text-ink-400">
        <summary className="cursor-pointer text-ink-300">Limitations</summary>
        <ul className="mt-2 list-disc space-y-1 pl-4">{result.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
      </details>
      <p className="text-[11px] text-ink-500">Models: {result.models.audio}; {result.models.visual}.</p>
    </div>
  )
}
