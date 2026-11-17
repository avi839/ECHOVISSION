import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { Download, FileJson, Search, Trash2, UploadCloud } from 'lucide-react'
import { api } from '../services/api'
import usePolling from '../hooks/usePolling'
import { JobTable } from './Dashboard'
import { PageTitle, Reveal } from '../components/motion'
import { OUTCOMES } from '../lib/format'

const FILTERS = [['all', 'All'], ...Object.entries(OUTCOMES).map(([k, o]) => [k, o.short])]

export default function Reports() {
  const jobs = usePolling(api.jobs, 5000)
  const [busy, setBusy] = useState(null)
  const [err, setErr] = useState(null)
  const [filter, setFilter] = useState('all')
  const [q, setQ] = useState('')

  const remove = async (j) => {
    if (!confirm(`Delete "${j.original_filename}" and all stored media and results? This cannot be undone.`)) return
    setBusy(j.job_id)
    setErr(null)
    try { await api.deleteJob(j.job_id); await jobs.refresh() } catch (e) { setErr(e.message) } finally { setBusy(null) }
  }

  const all = jobs.data || []
  const list = all.filter((j) => (filter === 'all' || j.overall_outcome === filter)
    && j.original_filename.toLowerCase().includes(q.toLowerCase()))

  return (
    <div className="space-y-8">
      <PageTitle eyebrow="Reports" title="Every analysis, with its evidence"
        actions={<Link to="/upload" className="btn-primary"><UploadCloud size={16} /> New analysis</Link>}>
        Download PDF or JSON reports, or delete analyses together with their stored media.
      </PageTitle>

      <Reveal delay={0.05} className="flex flex-wrap items-center gap-3">
        <span className="label mr-1">Filter by</span>
        {FILTERS.map(([k, label]) => (
          <button key={k} onClick={() => setFilter(k)}
            className={`relative isolate rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${
              filter === k ? 'border-brand-400 text-ink-950' : 'border-ink-700 text-ink-300 hover:border-ink-500'}`}>
            {filter === k && <motion.span layoutId="report-filter" className="absolute inset-0 -z-10 rounded-full bg-brand-400"
              transition={{ type: 'spring', stiffness: 500, damping: 38 }} />}
            {label}
          </button>
        ))}
        <label className="ml-auto flex items-center gap-2 rounded-[4px] border border-ink-700 bg-ink-950 px-3 py-1.5 text-sm focus-within:border-brand-400">
          <Search size={14} className="text-ink-500" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search file name"
            className="w-44 bg-transparent outline-none placeholder:text-ink-600" />
        </label>
      </Reveal>

      <AnimatePresence>
        {err && <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          className="rounded-md border border-rose-900 bg-rose-950/40 p-3 text-sm text-rose-200">{err}</motion.div>}
      </AnimatePresence>

      <Reveal delay={0.1} className="card overflow-hidden">
        {list.length === 0 && !jobs.loading && (
          <p className="p-10 text-center text-sm text-ink-400">{all.length ? 'No analyses match this filter.' : 'No analyses yet.'}</p>
        )}
        {list.length > 0 && (
          <JobTable key={filter + q} jobs={list} actions={(j) => (
            <div className="flex justify-end gap-1">
              {j.status === 'completed' && (
                <>
                  <a className="btn-ghost px-2 py-1" href={api.reportUrl(j.job_id, 'pdf')} title="Download PDF"><Download size={14} /></a>
                  <a className="btn-ghost px-2 py-1" href={api.reportUrl(j.job_id, 'json')} title="Download JSON"><FileJson size={14} /></a>
                </>
              )}
              <button className="btn-danger px-2 py-1" disabled={j.status === 'running' || busy === j.job_id}
                onClick={() => remove(j)} title="Delete"><Trash2 size={14} /></button>
            </div>
          )} />
        )}
      </Reveal>
    </div>
  )
}
