import { lazy, Suspense, useEffect, useState } from 'react'
import { Link, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { AnimatePresence, motion, useScroll, useMotionValueEvent } from 'framer-motion'
import { ArrowRight, Menu, X } from 'lucide-react'
import Dashboard from './pages/Dashboard'
import Upload from './pages/Upload'
import Reports from './pages/Reports'
import Settings from './pages/Settings'
import { EASE } from './components/motion'

// The analysis workspace pulls in Recharts; load it only when a job is opened.
const JobPage = lazy(() => import('./pages/JobPage'))

const NAV = [
  ['/', 'Overview'],
  ['/upload', 'Analyse'],
  ['/reports', 'Reports'],
  ['/settings', 'Settings'],
]

export default function App() {
  const location = useLocation()
  const [open, setOpen] = useState(false)
  const [scrolled, setScrolled] = useState(false)
  const { scrollY } = useScroll()
  useMotionValueEvent(scrollY, 'change', (v) => setScrolled(v > 8))
  useEffect(() => { setOpen(false); window.scrollTo({ top: 0 }) }, [location.pathname])

  return (
    <div className="flex min-h-screen flex-col">
      <Announcement />
      <header className={`sticky top-0 z-40 border-b transition-colors duration-300 ${
        scrolled ? 'border-ink-800 bg-ink-950/80 backdrop-blur-xl' : 'border-transparent bg-ink-950'}`}>
        <div className="mx-auto flex h-16 max-w-[1320px] items-center gap-8 px-5 md:px-8">
          <Brand />
          <nav className="hidden items-center gap-1 md:flex">
            {NAV.map(([to, label]) => <NavItem key={to} to={to} label={label} />)}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <Link to="/upload" className="btn-primary hidden sm:inline-flex">New analysis</Link>
            <button className="btn-ghost px-2 md:hidden" onClick={() => setOpen((o) => !o)} aria-label="Menu">
              {open ? <X size={18} /> : <Menu size={18} />}
            </button>
          </div>
        </div>
        <AnimatePresence>
          {open && (
            <motion.nav initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.25, ease: EASE }}
              className="overflow-hidden border-t border-ink-800 md:hidden">
              <div className="flex flex-col p-3">
                {NAV.map(([to, label]) => (
                  <NavLink key={to} to={to} end={to === '/'}
                    className={({ isActive }) => `rounded px-3 py-2.5 text-sm font-semibold ${isActive ? 'bg-ink-800 text-brand-400' : 'text-ink-200'}`}>
                    {label}
                  </NavLink>
                ))}
              </div>
            </motion.nav>
          )}
        </AnimatePresence>
      </header>

      <main className="flex-1">
        <AnimatePresence mode="wait">
          <motion.div key={location.pathname}
            initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.35, ease: EASE }}>
            <Routes location={location}>
              <Route path="/" element={<Dashboard />} />
              <Route path="/upload" element={<Shell><Upload /></Shell>} />
              <Route path="/jobs/:jobId" element={<Shell wide><Suspense fallback={null}><JobPage /></Suspense></Shell>} />
              <Route path="/reports" element={<Shell><Reports /></Shell>} />
              <Route path="/settings" element={<Shell><Settings /></Shell>} />
              <Route path="*" element={<Shell><p className="text-ink-400">Page not found.</p></Shell>} />
            </Routes>
          </motion.div>
        </AnimatePresence>
      </main>
      <Footer />
    </div>
  )
}

function Shell({ children, wide }) {
  return <div className={`mx-auto w-full ${wide ? 'max-w-[1500px]' : 'max-w-[1320px]'} px-5 py-10 md:px-8`}>{children}</div>
}

// Nav link with a sliding yellow underline shared between items.
function NavItem({ to, label }) {
  return (
    <NavLink to={to} end={to === '/'} className="relative px-3 py-2 text-sm font-semibold">
      {({ isActive }) => (
        <>
          <span className={`transition-colors ${isActive ? 'text-white' : 'text-ink-300 hover:text-white'}`}>{label}</span>
          {isActive && (
            <motion.span layoutId="nav-underline" className="absolute inset-x-3 -bottom-[13px] h-0.5 bg-brand-400"
              transition={{ type: 'spring', stiffness: 500, damping: 40 }} />
          )}
        </>
      )}
    </NavLink>
  )
}

function Announcement() {
  return (
    <Link to="/settings" className="group block bg-brand-400 py-1.5 text-center text-xs font-semibold text-ink-950">
      New: local speech-to-text with Whisper. Transcripts now appear next to the timeline
      <ArrowRight size={13} className="ml-1 inline transition-transform group-hover:translate-x-1" />
    </Link>
  )
}

export function Brand() {
  return (
    <Link to="/" className="flex items-center gap-2.5" aria-label="EchoVision home">
      <span className="flex h-6 items-end gap-[3px]" aria-hidden>
        {[10, 18, 13, 22].map((h, i) => (
          <motion.span key={i} className="w-[3px] rounded-[1px] bg-brand-400"
            initial={{ height: 4 }} animate={{ height: h }}
            transition={{ delay: 0.1 + i * 0.07, type: 'spring', stiffness: 300, damping: 14 }} />
        ))}
        <span className="mb-[8px] ml-0.5 h-[4px] w-[4px] rounded-full bg-brand-400" />
      </span>
      <span className="text-lg font-semibold tracking-tight text-white">EchoVision</span>
    </Link>
  )
}

function Footer() {
  return (
    <footer className="border-t border-ink-800 bg-ink-950">
      <div className="mx-auto flex max-w-[1320px] flex-col gap-4 px-5 py-8 text-xs text-ink-500 md:flex-row md:items-center md:justify-between md:px-8">
        <Brand />
        <p className="max-w-xl leading-relaxed">
          EchoVision flags potential audio-visual inconsistencies for human review. Results are probabilistic
          indicators, not proof that a video is fake, manipulated or authentic. All analysis runs locally.
        </p>
      </div>
    </footer>
  )
}
