import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

// Rule codes share the FR- prefix with requirements, so the interface shows names.
const RULE_NAMES: Record<string, string> = {
  'FR-305': 'No requirements', 'FR-401': 'Vague wording', 'FR-402': 'Several obligations', 'FR-403': 'Hard to test',
  'FR-404': 'Conflict', 'FR-405': 'Missing section', 'FR-409': 'Missing ID', 'FR-410': 'Duplicate ID',
  'FR-411': 'No measurable target', 'FR-412': 'Untestable section', 'FR-601': 'Disconnected actor',
  'FR-602': 'Disconnected use case', 'FR-603': 'Empty class', 'FR-604': 'No multiplicity', 'FR-605': 'Undefined class',
  'FR-606': 'Unknown operation', 'FR-609': 'Duplicate name', 'FR-701': 'Requirement without use case',
  'FR-702': 'Use case without requirement', 'FR-703': 'Use case without sequence', 'FR-704': 'Message without use case',
  'FR-705': 'No class trace', 'SYS-WARN': 'Analysis warning',
}
export function ruleName(ruleId: string) {
  return RULE_NAMES[ruleId] || `Rule ${ruleId}`
}

export function severityColor(severity: string): string {
  switch (severity?.toLowerCase()) {
    case 'critical':
      return 'bg-danger/10 text-danger border-danger/30'
    case 'major':
      return 'bg-warning/10 text-warning border-warning/30'
    case 'minor':
      return 'bg-warning/10 text-warning border-warning/30'
    case 'info':
      return 'bg-primary/10 text-primary border-primary/30'
    default:
      return 'bg-secondary text-muted-foreground border-border'
  }
}

export function severityBorderColor(severity: string): string {
  switch (severity?.toLowerCase()) {
    case 'critical':
      return 'border-l-danger'
    case 'major':
      return 'border-l-warning'
    case 'minor':
      return 'border-l-warning'
    case 'info':
      return 'border-l-primary'
    default:
      return 'border-l-border'
  }
}

export function severityBadgeVariant(severity: string): 'destructive' | 'default' | 'secondary' | 'outline' {
  switch (severity?.toLowerCase()) {
    case 'critical':
      return 'destructive'
    case 'major':
      return 'default'
    default:
      return 'secondary'
  }
}

export function statusColor(status: string): string {
  switch (status?.toLowerCase()) {
    case 'done':
      return 'bg-success/10 text-success border-success/30'
    case 'analyzing':
      return 'bg-primary/10 text-primary border-primary/30'
    case 'error':
      return 'bg-danger/10 text-danger border-danger/30'
    case 'pending':
    case 'partial':
      return 'bg-secondary text-muted-foreground border-border'
    default:
      return 'bg-secondary text-muted-foreground border-border'
  }
}

export function traceStatusColor(status: string): string {
  switch (status?.toLowerCase()) {
    case 'confirmed':
      return 'bg-success/10 text-success border-success/30'
    case 'rejected':
      return 'bg-danger/10 text-danger border-danger/30'
    case 'suggested':
      return 'bg-warning/10 text-warning border-warning/30'
    default:
      return 'bg-secondary text-muted-foreground border-border'
  }
}

export function scoreColor(score: number): string {
  if (score >= 80) return 'text-success'
  if (score >= 60) return 'text-warning'
  return 'text-danger'
}

function apiDate(date: string | Date): Date {
  // Legacy SQLite timestamps are UTC without an offset. Explicit offsets and
  // Date objects already describe an instant and must remain unchanged.
  return new Date(typeof date === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(date) && !/(Z|[+-]\d{2}:\d{2})$/i.test(date) ? `${date}Z` : date)
}

export function formatDate(date: string | Date): string {
  if (!date) return '—'
  return apiDate(date).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatEvidence(evidence?: Record<string, unknown>, origin?: string): string {
  if (!evidence) return origin ? origin.replace(/_/g, ' ') : 'No evidence recorded'
  if (typeof evidence.note === 'string' && evidence.note.trim()) return evidence.note
  const parts: string[] = []
  if (typeof evidence.method === 'string') parts.push(evidence.method.replace(/_/g, ' '))
  if (typeof evidence.authored_id === 'string' && evidence.authored_id) parts.push(`ID ${evidence.authored_id}`)
  if (typeof evidence.similarity === 'number') parts.push(`similarity ${evidence.similarity.toFixed(2)}`)
  if (Array.isArray(evidence.path) && evidence.path.length) parts.push(`${evidence.path.length}-hop path`)
  return parts.length ? parts.join(' · ') : (origin ? origin.replace(/_/g, ' ') : 'Evidence recorded')
}

export function formatRelativeDate(date: string | Date): string {
  if (!date) return '—'
  const now = new Date()
  const d = apiDate(date)
  const diffMs = now.getTime() - d.getTime()
  const diffMin = Math.floor(diffMs / 60000)
  const diffHr = Math.floor(diffMin / 60)
  const diffDay = Math.floor(diffHr / 24)

  if (diffMin < 1) return 'just now'
  if (diffMin < 60) return `${diffMin}m ago`
  if (diffHr < 24) return `${diffHr}h ago`
  if (diffDay < 7) return `${diffDay}d ago`
  return formatDate(date)
}
