import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import i18n from '../i18n'
import { ApiError, get, post } from './api'
import type { User } from './types'

interface AuthState {
  user: User | null
  loading: boolean
  setUser: (u: User | null) => void
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUserState] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const setUser = useCallback((u: User | null) => {
    setUserState(u)
    if (u && u.locale !== i18n.language) void i18n.changeLanguage(u.locale)
  }, [])

  useEffect(() => {
    get<User>('/api/auth/me')
      .then(setUser)
      .catch((e) => {
        if (!(e instanceof ApiError) || e.status !== 401) console.error(e)
      })
      .finally(() => setLoading(false))
  }, [setUser])

  const login = useCallback(
    async (email: string, password: string) => {
      setUser(await post<User>('/api/auth/login', { email, password }))
    },
    [setUser],
  )

  const logout = useCallback(async () => {
    await post('/api/auth/logout')
    setUserState(null)
  }, [])

  return <AuthContext.Provider value={{ user, loading, setUser, login, logout }}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth outside AuthProvider')
  return ctx
}
