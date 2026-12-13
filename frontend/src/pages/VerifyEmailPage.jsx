import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import Spinner from '../components/Spinner'

// Public: opened from the link in the verify email, in whatever browser the mail app picks,
// logged in or not. The token in the link is the proof.
export default function VerifyEmailPage() {
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token') ?? ''
  const [state, setState] = useState({ status: 'checking', error: '' })
  const sent = useRef(false)

  useEffect(() => {
    // A link works once: don't send it twice (React's StrictMode runs effects twice in dev)
    if (sent.current) return
    sent.current = true
    if (!token) {
      setState({ status: 'failed', error: 'This link is not valid. Ask for a new one.' })
      return
    }
    api.auth.verifyEmail(token)
      .then(() => setState({ status: 'confirmed', error: '' }))
      .catch(err => setState({ status: 'failed', error: err.message }))
  }, [token])

  return (
    <div className="screen justify-center" style={{ minHeight: '100dvh' }}>
      <div style={{ padding: '0 24px', width: '100%' }}>
        <div style={{ textAlign: 'center', padding: '48px 0 32px' }}>
          <span style={{ fontSize: 42, color: 'var(--text-primary)', display: 'block', marginBottom: 8 }}>♠</span>
          <h1 className="font-display" style={{ fontSize: 32, fontWeight: 500, letterSpacing: -0.5, color: 'var(--text-primary)' }}>Møgspar</h1>
        </div>

        {state.status === 'checking' && <Spinner />}

        {state.status === 'confirmed' && (
          <>
            <div className="alt alto" style={{ textAlign: 'center' }}>
              <p className="font-display" style={{ fontSize: 18, fontWeight: 500, marginBottom: 4 }}>Email confirmed</p>
              <p>Your email address is now verified.</p>
            </div>
            {/* A full page load, so a logged-in User's details are fetched afresh */}
            <a href="/" className="btnp" style={{ display: 'block', textAlign: 'center', textDecoration: 'none' }}>
              Go to Møgspar
            </a>
          </>
        )}

        {state.status === 'failed' && (
          <>
            <div className="alt altw">{state.error}</div>
            <p style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 12 }}>
              Sign in to Møgspar to get a new link sent to your email.
            </p>
            <a href="/" className="btnp" style={{ display: 'block', textAlign: 'center', textDecoration: 'none' }}>
              Get a new link
            </a>
          </>
        )}
      </div>
    </div>
  )
}
