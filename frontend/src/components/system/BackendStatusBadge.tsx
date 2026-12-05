import { useBackendHealth, type BackendStatus } from '../../hooks/useBackendHealth'
import { StatusBadge, type StatusTone } from '../ui/StatusBadge'

const STATUS_VIEW: Record<BackendStatus, { tone: StatusTone; label: string }> = {
  checking: { tone: 'neutral', label: 'Sprawdzanie backendu' },
  online: { tone: 'success', label: 'System gotowy (API, baza, RAG)' },
  'rag-loading': { tone: 'warning', label: 'Serwis RAG się uruchamia' },
  mock: { tone: 'neutral', label: 'Backend i baza działają (tryb bez RAG)' },
  degraded: { tone: 'warning', label: 'Baza danych niedostępna' },
  offline: { tone: 'danger', label: 'Backend niedostępny' },
}

export function BackendStatusBadge() {
  const status = useBackendHealth()
  const { tone, label } = STATUS_VIEW[status]

  return <StatusBadge tone={tone}>{label}</StatusBadge>
}
