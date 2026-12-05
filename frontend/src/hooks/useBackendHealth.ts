import { useEffect, useState } from 'react'
import { ApiError } from '../api/client'
import { fetchHealth } from '../api/healthApi'

export type BackendStatus = 'checking' | 'online' | 'rag-loading' | 'mock' | 'degraded' | 'offline'

const RAG_POLL_INTERVAL_MS = 5000

export function useBackendHealth(): BackendStatus {
  const [status, setStatus] = useState<BackendStatus>('checking')

  useEffect(() => {
    let active = true
    let timerId: number | undefined
    let controller = new AbortController()

    function check() {
      controller = new AbortController()
      fetchHealth(controller.signal)
        .then((health) => {
          if (!active) {
            return
          }
          if (health.rag === 'unavailable') {
            setStatus('rag-loading')
            timerId = window.setTimeout(check, RAG_POLL_INTERVAL_MS)
          } else if (health.rag === 'mock') {
            setStatus('mock')
          } else {
            setStatus('online')
          }
        })
        .catch((error: unknown) => {
          if (!active || controller.signal.aborted) {
            return
          }
          const databaseDown = error instanceof ApiError && error.status === 503
          setStatus(databaseDown ? 'degraded' : 'offline')
        })
    }

    check()

    return () => {
      active = false
      controller.abort()
      if (timerId !== undefined) {
        window.clearTimeout(timerId)
      }
    }
  }, [])

  return status
}
