import { createContext } from 'react'

export interface AuthContextValue {
  authenticated: boolean
  isLoading: boolean
  login: (accessKey: string) => Promise<boolean>
  logout: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | undefined>(undefined)
