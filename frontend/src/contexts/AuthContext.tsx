import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import * as api from '../services/api'
import { AuthContext } from './auth-context'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [authenticated, setAuthenticated] = useState(false)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let cancelled = false

    api
      .getSession()
      .then((res) => {
        if (!cancelled) setAuthenticated(res.authenticated)
      })
      .catch(() => {
        if (!cancelled) setAuthenticated(false)
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [])

  async function login(accessKey: string): Promise<boolean> {
    try {
      const res = await api.login(accessKey)
      setAuthenticated(res.authenticated)
      return res.authenticated
    } catch {
      setAuthenticated(false)
      return false
    }
  }

  async function logout(): Promise<void> {
    try {
      await api.logout()
    } finally {
      setAuthenticated(false)
    }
  }

  return (
    <AuthContext.Provider value={{ authenticated, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}
