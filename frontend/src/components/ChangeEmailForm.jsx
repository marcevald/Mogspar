import { useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { api } from '../api'

// Asks for a new email and mails a verify link to it (`POST /auth/change-email`). The current
// address stays until that link is opened; `/auth/me`'s `pending_email` shows the new one meanwhile.
// Used on the "check your email" screen (to correct a typo) and the home page's profile tab.
export default function ChangeEmailForm({ onSent, onCancel }) {
  const { refreshUser } = useAuth()
  const [email, setEmail] = useState('')
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setSending(true)
    try {
      const { sent_to } = await api.auth.changeEmail(email.trim())
      await refreshUser().catch(() => {})
      onSent(sent_to)
    } catch (err) {
      setError(err.message)
      setSending(false)
    }
  }

  return (
    <form onSubmit={handleSubmit}>
      <div className="fld">
        <label>New email</label>
        <input type="email" className="inp" value={email} onChange={e => setEmail(e.target.value)} autoComplete="email" required />
      </div>
      {error && <p style={{ fontSize: 12, color: 'var(--red-text)', marginBottom: 10 }}>{error}</p>}
      <button type="submit" className="btnp" disabled={sending}>{sending ? 'Sending…' : 'Send a link to this address'}</button>
      <div style={{ textAlign: 'center', marginTop: 10 }}>
        <button type="button" className="txt-lnk" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}
