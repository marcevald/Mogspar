import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../context/AuthContext'
import PageHeader from '../components/PageHeader'

// Public, logged in or not: reached from "Forgot password?" on the sign-in screen and from
// "Get a new link" on a reset link that no longer works.
export default function ForgotPasswordPage() {
  const { user } = useAuth()
  const [identifier, setIdentifier] = useState('')
  const [sentReply, setSentReply] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      // The reply is the same whether or not an account matches
      const { detail } = await api.auth.forgotPassword(identifier.trim())
      setSentReply(detail)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="screen justify-center" style={{ minHeight: '100dvh' }}>
      <div style={{ padding: '0 24px', width: '100%' }}>
        <PageHeader tagline="The trick-taking game" />

        <p className="font-display" style={{ fontSize: 18, fontWeight: 500, color: 'var(--text-primary)', marginBottom: 4 }}>
          Forgot password?
        </p>
        {sentReply ? (
          <div className="alt alto">{sentReply} The link works for 1 hour.</div>
        ) : (
          <form onSubmit={handleSubmit}>
            <p className="txt-s" style={{ marginBottom: 12 }}>
              Enter your username or email, and we will send a link to reset your password to your email.
            </p>
            <div className="fld">
              <label>Username or email</label>
              <input className="inp" value={identifier} onChange={e => setIdentifier(e.target.value)} autoComplete="username" required />
            </div>
            {error && <p style={{ fontSize: 12, color: 'var(--red-text)', marginBottom: 10 }}>{error}</p>}
            <button type="submit" className="btnp" disabled={loading}>{loading ? 'Sending…' : 'Send reset link'}</button>
          </form>
        )}
        <div style={{ textAlign: 'center', marginTop: 14 }}>
          <Link to={user ? '/' : '/login'} className="txt-lnk" style={{ textDecoration: 'none' }}>
            {user ? 'Back to Møgspar' : 'Back to sign in'}
          </Link>
        </div>
      </div>
    </div>
  )
}
