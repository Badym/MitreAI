import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { fetchCurrentUser, registerAccount, requestToken } from '../api/authApi'
import { UNAUTHORIZED_EVENT } from '../api/client'
import { clearToken, readToken, saveToken } from '../api/tokenStorage'
import type { CurrentUser } from '../types/auth'
import { AuthContext, SessionStartError } from './AuthContext'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null)
  const [isLoading, setIsLoading] = useState(() => readToken() !== null)

  useEffect(() => {
    if (readToken() === null) {
      return
    }

    const controller = new AbortController()
    fetchCurrentUser(controller.signal)
      .then(setUser)
      .catch(() => {
        if (!controller.signal.aborted) {
          clearToken()
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false)
        }
      })

    return () => controller.abort()
  }, [])

  const startSession = useCallback(async (token: string) => {
    saveToken(token)
    try {
      setUser(await fetchCurrentUser())
    } catch (error) {
      clearToken()
      throw error
    }
  }, [])

  const login = useCallback(
    async (email: string, password: string) => {
      const { access_token } = await requestToken(email, password)
      await startSession(access_token)
    },
    [startSession],
  )

  const register = useCallback(
    async (email: string, password: string, displayName: string) => {
      const { access_token } = await registerAccount(email, password, displayName)
      try {
        await startSession(access_token)
      } catch {
        throw new SessionStartError()
      }
    },
    [startSession],
  )

  const logout = useCallback(() => {
    clearToken()
    setUser(null)
  }, [])

  useEffect(() => {
    window.addEventListener(UNAUTHORIZED_EVENT, logout)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, logout)
  }, [logout])

  const value = useMemo(
    () => ({ user, isLoading, login, register, logout }),
    [user, isLoading, login, register, logout],
  )

  return <AuthContext value={value}>{children}</AuthContext>
}
