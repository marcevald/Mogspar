import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../context/AuthContext'

// Public: opened from the link in the reset email, logged in or not. The token in the link is
// the proof. Setting the new password logs the User in; every other device is signed out.
export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token') ?? ''
  const { loginWithToken } = useAuth()
  const navigate = useNavigate()
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState(token ? '' : 'This link is not valid. Ask for a new one.')
  const [loading, setLoading] = useState(false)

  const tooShort = password.length < 8
  const mismatch = confirmPassword !== '' && confirmPassword !== password

  async function handleSubmit(e) {
    e.preventDefault()
    if (tooShort || confirmPassword !== password) return
    setError('')
    setLoading(true)
    try {
      const { access_token } = await api.auth.resetPassword(token, password)
      await loginWithToken(access_token)
      navigate('/', { replace: true })
    } catch (err) {
      setError(err.message)
      setLoading(false)
    }
  }

  return (
    <div className="screen justify-center" style={{ minHeight: '100dvh' }}>
      <div style={{ padding: '0 24px', width: '100%' }}>
        <div style={{ textAlign: 'center', padding: '48px 0 32px' }}>
          <span style={{ fontSize: 42, color: 'var(--text-primary)', display: 'block', marginBottom: 8 }}>♠</span>
          <h1 className="font-display" style={{ fontSize: 32, fontWeight: 500, letterSpacing: -0.5, color: 'var(--text-primary)' }}>Møgspar</h1>
        </div>

        <p className="font-display" style={{ fontSize: 18, fontWeight: 500, color: 'var(--text-primary)', marginBottom: 12 }}>
          Choose a new password
        </p>

        {token && (
          <form onSubmit={handleSubmit}>
            <div className="fld">
              <label>New password</label>
              <input
                type="password"
                className="inp"
                value={password}
                onChange={e => setPassword(e.target.value)}
                autoComplete="new-password"
                required
                style={password && tooShort ? { borderColor: 'var(--red-text)' } : {}}
              />
              {password && tooShort && (
                <p style={{ fontSize: 11, color: 'var(--red-text)', marginTop: 4 }}>At least 8 characters required</p>
              )}
            </div>
            <div className="fld">
              <label>Confirm new password</label>
              <input
                type="password"
                className="inp"
                value={confirmPassword}
                onChange={e => setConfirmPassword(e.target.value)}
                autoComplete="new-password"
                required
                style={mismatch ? { borderColor: 'var(--red-text)' } : {}}
              />
              {mismatch && (
                <p style={{ fontSize: 11, color: 'var(--red-text)', marginTop: 4 }}>Passwords do not match</p>
              )}
            </div>
            {error && <div className="alt altw">{error}</div>}
            <button type="submit" className="btnp" disabled={loading || tooShort || confirmPassword !== password}>
              {loading ? 'Saving…' : 'Set new password'}
            </button>
          </form>
        )}

        {!token && <div className="alt altw">{error}</div>}

        {error && (
          <div style={{ textAlign: 'center', marginTop: 14 }}>
            {/* A full page load: the login screen has "Forgot password?" for a new link */}
            <a href="/login" className="txt-lnk" style={{ textDecoration: 'none' }}>Get a new link</a>
          </div>
        )}
      </div>
    </div>
  )
}
