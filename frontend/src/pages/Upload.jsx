import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { FileVideo, Lock, SlidersHorizontal, UploadCloud, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, loadOptions } from '../services/api'
import { EASE, PageTitle, Reveal } from '../components/motion'

export default function Upload() {
  const [config, setConfig] = useState(null)
  const [file, setFile] = useState(null)
  const [drag, setDrag] = useState(false)
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState(null)
  const input = useRef(null)
  const navigate = useNavigate()

  useEffect(() => { api.config().then(setConfig).catch((e) => setError(e.message)) }, [])

  const limits = config?.limits
  const pick = (f) => {
    setError(null)
    if (!f) return
    const ext = '.' + f.name.split('.').pop().toLowerCase()
    if (limits && !limits.allowed_extensions.includes(ext)) {
      setError(`Unsupported file type ${ext}. Allowed: ${limits.allowed_extensions.join(', ')}`)
      return
    }
    if (limits && f.size > limits.max_upload_mb * 1024 * 1024) {
      setError(`File is ${(f.size / 2 ** 20).toFixed(1)} MB; the limit is ${limits.max_upload_mb} MB.`)
      return
    }
    setFile(f)
  }

  const submit = async () => {
    setError(null)
    setProgress(0)
    try {
      const job = await api.upload(file, loadOptions(), setProgress)
      navigate(`/jobs/${job.job_id}`)
    } catch (e) {
      setError(e.message)
      setProgress(null)
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <PageTitle eyebrow="New analysis" title="Upload a video">
        The server validates the file, then analyses sound, speech and picture in the background.
      </PageTitle>

      <Reveal delay={0.05}>
        <motion.div
          onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]) }}
          onClick={() => input.current?.click()}
          animate={{ scale: drag ? 1.015 : 1 }} whileHover={{ y: -2 }} transition={{ duration: 0.25, ease: EASE }}
          className={`group relative flex cursor-pointer flex-col items-center justify-center gap-4 overflow-hidden rounded-lg border border-dashed px-8 py-16 text-center transition-colors duration-300 ${
            drag ? 'border-brand-400 bg-brand-400/5' : 'border-ink-700 bg-ink-900/50 hover:border-ink-500'}`}>
          <div aria-hidden className={`absolute -bottom-24 left-1/2 h-48 w-2/3 -translate-x-1/2 rounded-full bg-brand-400/20 blur-3xl transition-opacity duration-500 ${drag ? 'opacity-100' : 'opacity-0 group-hover:opacity-60'}`} />
          <motion.div animate={drag ? { y: [0, -6, 0] } : { y: 0 }} transition={{ duration: 0.9, repeat: drag ? Infinity : 0 }}
            className="relative flex h-14 w-14 items-center justify-center rounded-md bg-brand-400 text-ink-950">
            <UploadCloud size={26} />
          </motion.div>
          <div className="relative text-lg font-semibold text-white">{drag ? 'Drop to upload' : 'Drag and drop a video, or click to choose'}</div>
          {limits && (
            <div className="relative text-sm text-ink-400">
              {limits.allowed_extensions.join('  ·  ')}  ·  up to {limits.max_upload_mb} MB and {Math.round(limits.max_duration_sec)} s
            </div>
          )}
          <input ref={input} type="file" accept="video/*,.mkv,.avi,.mov" className="hidden"
            onChange={(e) => pick(e.target.files[0])} />
        </motion.div>
      </Reveal>

      <AnimatePresence>
        {file && (
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.3, ease: EASE }} className="card flex items-center gap-4 p-4">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded bg-ink-800"><FileVideo size={18} className="text-ink-300" /></div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-semibold text-white">{file.name}</div>
              <div className="text-xs text-ink-400">{(file.size / 2 ** 20).toFixed(1)} MB</div>
              {progress != null && (
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-800">
                  <motion.div className={`h-full bg-brand-400 ${progress >= 1 ? 'stripes animate-shimmer' : ''}`}
                    animate={{ width: `${Math.max(3, progress * 100)}%` }} transition={{ ease: 'easeOut' }} />
                </div>
              )}
            </div>
            {progress == null && (
              <button className="btn-ghost px-2" onClick={() => setFile(null)} aria-label="Remove file"><X size={16} /></button>
            )}
            <button className="btn-primary" disabled={progress != null} onClick={submit}>
              {progress == null ? 'Analyse' : progress < 1 ? `Uploading ${Math.round(progress * 100)}%` : 'Validating...'}
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {error && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}
            className="overflow-hidden rounded-md border border-rose-900 bg-rose-950/40 p-3 text-sm text-rose-200">{error}</motion.div>
        )}
      </AnimatePresence>

      <Reveal delay={0.1} className="grid gap-px overflow-hidden rounded-lg border border-ink-800 bg-ink-800 sm:grid-cols-2">
        <div className="flex gap-3 bg-ink-950 p-5 text-sm text-ink-400">
          <Lock size={18} className="mt-0.5 shrink-0 text-brand-400" />
          <p>
            <span className="font-semibold text-white">Private by default.</span> Everything runs locally. Media is never
            sent to external services. Files are kept{limits?.retention_days ? ` for ${limits.retention_days} days` : ''} and
            can be deleted from Reports at any time.
          </p>
        </div>
        <div className="flex gap-3 bg-ink-950 p-5 text-sm text-ink-400">
          <SlidersHorizontal size={18} className="mt-0.5 shrink-0 text-brand-400" />
          <p>
            <span className="font-semibold text-white">Your settings apply.</span> Frame sampling, thresholds and speech-to-text
            options come from <Link to="/settings" className="text-brand-400 hover:underline">Settings</Link>.
          </p>
        </div>
      </Reveal>
    </div>
  )
}
