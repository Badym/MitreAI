import { createContext } from 'react'
import type { CurrentUser } from '../types/auth'

export interface AuthContextValue {
  user: CurrentUser | null
  isLoading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, displayName: string) => Promise<void>
  logout: () => void
}

export class SessionStartError extends Error {
  constructor() {
    super('Konto zostało założone, ale nie udało się zalogować')
    this.name = 'SessionStartError'
  }
}

export const AuthContext = createContext<AuthContextValue | null>(null)
