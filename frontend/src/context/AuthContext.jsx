import { createContext, useContext, useState, useEffect, useCallback } from 'react'
import { api } from '../api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const token = localStorage.getItem('token')
    if (!token) { setLoading(false); return }

    api.auth.me()
      .then(setUser)
      .catch(() => localStorage.removeItem('token'))
      .finally(() => setLoading(false))
  }, [])

  // For a login token that came from somewhere other than /auth/login, like a password reset
  const loginWithToken = useCallback(async (access_token) => {
    localStorage.setItem('token', access_token)
    const me = await api.auth.me()
    setUser(me)
    return me
  }, [])

  const login = useCallback(async (username, password) => {
    const { access_token } = await api.auth.login(username, password)
    return loginWithToken(access_token)
  }, [loginWithToken])

  const logout = useCallback(() => {
    localStorage.removeItem('token')
    setUser(null)
  }, [])

  // Re-read `/auth/me`, e.g. to see whether the User has verified their email meanwhile
  const refreshUser = useCallback(async () => {
    const me = await api.auth.me()
    setUser(me)
    return me
  }, [])

  return (
    <AuthContext.Provider value={{ user, loading, login, loginWithToken, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
