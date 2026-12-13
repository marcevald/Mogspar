import { useEffect, useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { api } from '../api'
import ChangeEmailForm from '../components/ChangeEmailForm'

// Shown instead of the app to a User whose email isn't verified yet (`/auth/me`'s
// `email_verified`). It re-asks `/auth/me` now and then, and whenever the tab comes back
// into view, so it goes away by itself once the User has opened the link.
export default function CheckEmailPage() {
  const { user, logout, refreshUser } = useAuth()
  const [sending, setSending] = useState(false)
  const [notice, setNotice] = useState({ kind: '', text: '' })
  const [correcting, setCorrecting] = useState(false)

  useEffect(() => {
    const check = () => refreshUser().catch(() => {})
    let id = setInterval(check, 5000)

    function onVisibility() {
      clearInterval(id)
      if (document.visibilityState === 'visible') {
        check()
        id = setInterval(check, 5000)
      } else {
        id = setInterval(check, 60000)
      }
    }

    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      clearInterval(id)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [refreshUser])

  async function handleResend() {
    setSending(true)
    setNotice({ kind: '', text: '' })
    try {
      const { sent_to } = await api.auth.resendVerification()
      setNotice({ kind: 'sent', text: `A new link is on its way to ${sent_to}.` })
    } catch (err) {
      setNotice({ kind: 'error', text: err.message })
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="screen justify-center" style={{ minHeight: '100dvh' }}>
      <div style={{ padding: '0 24px', width: '100%' }}>
        <div style={{ textAlign: 'center', padding: '48px 0 32px' }}>
          <span style={{ fontSize: 42, color: 'var(--text-primary)', display: 'block', marginBottom: 8 }}>♠</span>
          <h1 className="font-display" style={{ fontSize: 32, fontWeight: 500, letterSpacing: -0.5, color: 'var(--text-primary)' }}>Møgspar</h1>
        </div>

        <div className="alt alti">
          <p className="font-display" style={{ fontSize: 18, fontWeight: 500, marginBottom: 4 }}>Check your email</p>
          <p>
            We sent a link to <strong>{user.pending_email ?? user.email}</strong>. Open it to confirm
            your email address, then come back here.
          </p>
        </div>

        {notice.kind === 'sent' && <div className="alt alto">{notice.text}</div>}
        {notice.kind === 'error' && (
          <p style={{ fontSize: 12, color: 'var(--red-text)', marginBottom: 10 }}>{notice.text}</p>
        )}

        {correcting ? (
          <ChangeEmailForm
            onSent={(sentTo) => {
              setCorrecting(false)
              setNotice({ kind: 'sent', text: `A new link is on its way to ${sentTo}.` })
            }}
            onCancel={() => setCorrecting(false)}
          />
        ) : (
          <>
            <button className="btnp" onClick={handleResend} disabled={sending}>
              {sending ? 'Sending…' : 'Resend the link'}
            </button>
            <div style={{ textAlign: 'center', marginTop: 10 }}>
              <button
                type="button"
                className="txt-lnk"
                onClick={() => { setNotice({ kind: '', text: '' }); setCorrecting(true) }}
              >
                Wrong address? Correct it
              </button>
            </div>
          </>
        )}
        <button className="btns" style={{ width: '100%', marginTop: 8 }} onClick={logout}>Log out</button>
      </div>
    </div>
  )
}
