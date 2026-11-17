import { AlertTriangle, CheckCircle2, HelpCircle } from 'lucide-react'
import { OUTCOMES } from '../lib/format'

const ICONS = {
  consistent: CheckCircle2,
  potential_mismatch: AlertTriangle,
  insufficient_evidence: HelpCircle,
}

export default function OutcomeBadge({ outcome, short = false, className = '' }) {
  if (!outcome) return null
  const o = OUTCOMES[outcome]
  const Icon = ICONS[outcome]
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-[4px] border px-2 py-0.5 text-xs font-semibold ${o.soft} ${o.text} ${className}`}>
      <Icon size={13} />
      {short ? o.short : o.label}
    </span>
  )
}

export function StatusBadge({ status }) {
  const styles = {
    queued: 'border-ink-700 text-ink-300',
    running: 'border-brand-700 text-brand-300',
    completed: 'border-emerald-800 text-emerald-300',
    failed: 'border-rose-800 text-rose-300',
  }
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-[4px] border px-2 py-0.5 text-xs font-semibold ${styles[status] || ''}`}>
      {status === 'running' && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-brand-400" />}
      {status}
    </span>
  )
}
