import { useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { api } from '../api'

// Asks for a new username (`POST /auth/change-username`) and logs in with the token it returns:
// a login token names its User by username, so the old one stops working, here and on other devices.
// Used on the home page's profile tab.
export default function ChangeUsernameForm({ onDone, onCancel }) {
  const { user, loginWithToken } = useAuth()
  const [username, setUsername] = useState(user?.username ?? '')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setSaving(true)
    try {
      const { access_token } = await api.auth.changeUsername(username.trim())
      await loginWithToken(access_token)
      onDone()
    } catch (err) {
      setError(err.message)
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit}>
      <div className="fld">
        <label>New username</label>
        <input className="inp" value={username} onChange={e => setUsername(e.target.value)}
          autoComplete="username" minLength={3} maxLength={50} required autoFocus />
      </div>
      <p className="txt-s" style={{ marginBottom: 10 }}>
        Your games and stats keep their history under the new name. You'll be signed out on your other devices.
      </p>
      {error && <p style={{ fontSize: 12, color: 'var(--red-text)', marginBottom: 10 }}>{error}</p>}
      <button type="submit" className="btnp" disabled={saving}>{saving ? 'Saving…' : 'Save username'}</button>
      <div style={{ textAlign: 'center', marginTop: 10 }}>
        <button type="button" className="txt-lnk" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}
