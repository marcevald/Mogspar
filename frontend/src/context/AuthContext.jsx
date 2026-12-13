import { createContext, useContext, useState, useEffect, useCallback } from 'react'
import { api } from '../api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  // A saved token, but /auth/me didn't answer: no connection, or the server is restarting
  const [unreachable, setUnreachable] = useState(false)

  useEffect(() => {
    const token = localStorage.getItem('token')
    if (!token) { setLoading(false); return }

    let cancelled = false
    let retry = null
    function load() {
      api.auth.me()
        .then(me => {
          if (cancelled) return
          setUser(me)
          setUnreachable(false)
          setLoading(false)
        })
        .catch(e => {
          if (cancelled) return
          if (e.status === 401) {
            // The server says the token is no good (expired, or signed out by a password reset)
            localStorage.removeItem('token')
            setUnreachable(false)
            setLoading(false)
            return
          }
          // Anything else keeps the token, so an app opened without a connection stays logged in
          setUnreachable(true)
          setLoading(false)
          retry = setTimeout(load, 3000)
        })
    }
    load()
    return () => { cancelled = true; clearTimeout(retry) }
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
    <AuthContext.Provider value={{ user, loading, unreachable, login, loginWithToken, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
