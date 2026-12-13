import { useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { api } from '../api'
import ChangeEmailForm from '../components/ChangeEmailForm'
import PageHeader from '../components/PageHeader'
import usePolling from '../hooks/usePolling'

// Shown instead of the app to a User whose email isn't verified yet (`/auth/me`'s
// `email_verified`). It re-asks `/auth/me` now and then, and whenever the tab comes back
// into view, so it goes away by itself once the User has opened the link.
export default function CheckEmailPage() {
  const { user, logout, refreshUser } = useAuth()
  const [sending, setSending] = useState(false)
  const [notice, setNotice] = useState({ kind: '', text: '' })
  const [correcting, setCorrecting] = useState(false)

  usePolling(() => refreshUser().catch(() => {}), 5000, 60000)

  async function handleResend() {
    setSending(true)
    setNotice({ kind: '', text: '' })
    try {
      const { sent_to } = await api.auth.resendVerification()
      setNotice({ kind: 'sent', text: `A new link is on its way to ${sent_to}.` })
      refreshUser().catch(() => {})
    } catch (err) {
      setNotice({ kind: 'error', text: err.message })
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="screen justify-center" style={{ minHeight: '100dvh' }}>
      <div style={{ padding: '0 24px', width: '100%' }}>
        <PageHeader />

        {/* No working link is out for a User from before verification existed, or whose link
            expired or whose mail failed: say so, rather than claim a mail was sent. */}
        <div className="alt alti">
          <p className="font-display" style={{ fontSize: 18, fontWeight: 500, marginBottom: 4 }}>
            {user.verify_link_sent ? 'Check your email' : 'Verify your email'}
          </p>
          {user.verify_link_sent ? (
            <p>
              We sent a link to <strong>{user.pending_email ?? user.email}</strong>. Open it to verify
              your email address, then come back here.
            </p>
          ) : (
            <p>
              Before you carry on, verify your email address. We will send a link
              to <strong>{user.pending_email ?? user.email}</strong>.
            </p>
          )}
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
              refreshUser().catch(() => {})
            }}
            onCancel={() => setCorrecting(false)}
          />
        ) : (
          <>
            <button className="btnp" onClick={handleResend} disabled={sending}>
              {sending ? 'Sending…' : user.verify_link_sent ? 'Resend the link' : 'Send me the link'}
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
