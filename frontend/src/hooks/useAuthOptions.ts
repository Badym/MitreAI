import { useEffect, useState } from 'react'
import { fetchAuthOptions } from '../api/authApi'

interface AuthOptionsState {
  registrationEnabled: boolean | null
}

export function useAuthOptions(): AuthOptionsState {
  const [registrationEnabled, setRegistrationEnabled] = useState<boolean | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchAuthOptions(controller.signal)
      .then((options) => setRegistrationEnabled(options.registration_enabled))
      .catch(() => undefined)
    return () => controller.abort()
  }, [])

  return { registrationEnabled }
}
