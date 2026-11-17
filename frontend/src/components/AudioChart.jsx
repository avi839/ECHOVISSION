import { useMemo } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

const COLORS = ['#a78bfa', '#22d3ee', '#f472b6', '#facc15', '#34d399']
const IGNORE = new Set(['Silence'])

// Builds one series per label from the per-patch top-k audio timeline.
export default function AudioChart({ result, time, onSeek }) {
  const { data, labels } = useMemo(() => {
    const tl = result.audio_timeline
    const totals = new Map()
    for (const f of tl) for (const [l, s] of f.labels) if (!IGNORE.has(l)) totals.set(l, (totals.get(l) || 0) + s)
    const top = [...totals.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([l]) => l)
    const rows = tl.map((f) => {
      const row = { t: +((f.start_time + f.end_time) / 2).toFixed(2) }
      const m = new Map(f.labels)
      for (const l of top) row[l] = m.has(l) ? +m.get(l).toFixed(3) : null
      return row
    })
    return { data: rows, labels: top }
  }, [result])

  if (!data.length) {
    return <div className="card p-4 text-sm text-ink-400">No audio scores (the video has no audio track).</div>
  }
  return (
    <div className="card p-4">
      <div className="mb-2 text-sm font-medium">Sound classifier confidence over time</div>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} onClick={(e) => e?.activeLabel != null && onSeek(Number(e.activeLabel))}>
            <CartesianGrid stroke="#2a2a27" />
            <XAxis dataKey="t" type="number" domain={[0, 'dataMax']} tick={{ fill: '#9d9d95', fontSize: 11 }} unit="s" />
            <YAxis domain={[0, 1]} tick={{ fill: '#9d9d95', fontSize: 11 }} width={32} />
            <Tooltip contentStyle={{ background: '#1c1c1a', border: '1px solid #3b3b37', fontSize: 12 }}
              labelFormatter={(t) => `${t}s`} formatter={(v) => (v == null ? 'not in top 5' : v.toFixed(2))} />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {labels.map((l, i) => (
              <Line key={l} dataKey={l} stroke={COLORS[i]} dot={false} strokeWidth={2} connectNulls={false} isAnimationActive={false} />
            ))}
            <ReferenceLine x={+time.toFixed(2)} stroke="#fff" strokeOpacity={0.6} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-1 text-xs text-ink-500">YAMNet scores per 0.96 s patch (0.48 s hop). Gaps mean the label was outside that patch's top 5.</p>
    </div>
  )
}
