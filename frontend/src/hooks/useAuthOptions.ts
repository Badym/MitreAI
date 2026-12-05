import { useEffect, useState } from 'react'
import { fetchAuthOptions } from '../api/authApi'

// 'unknown': nie udało się pobrać ustawień. Wtedy pokazujemy rejestrację,
// a backend i tak odrzuci ją (403), jeśli jest wyłączona.
export type RegistrationStatus = 'loading' | 'enabled' | 'disabled' | 'unknown'

interface AuthOptionsState {
  registration: RegistrationStatus
}

export function useAuthOptions(): AuthOptionsState {
  const [registration, setRegistration] = useState<RegistrationStatus>('loading')

  useEffect(() => {
    const controller = new AbortController()
    fetchAuthOptions(controller.signal)
      .then((options) => setRegistration(options.registration_enabled ? 'enabled' : 'disabled'))
      .catch(() => {
        if (!controller.signal.aborted) {
          setRegistration('unknown')
        }
      })
    return () => controller.abort()
  }, [])

  return { registration }
}
