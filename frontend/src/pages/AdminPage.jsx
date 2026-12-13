import { useCallback, useEffect, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../context/AuthContext'
import Spinner from '../components/Spinner'

const STATUS_LABEL = { lobby: 'Lobby', active: 'Live', abandoned: 'Paused' }
const STATUS_CLASS = { lobby: 'bo', active: 'bl', abandoned: 'bo' }

// The backend keeps naive UTC datetimes; read them as UTC
function parseUtc(value) {
  return value ? new Date(value.endsWith('Z') ? value : `${value}Z`) : null
}

function ago(value) {
  const date = parseUtc(value)
  if (!date) return 'Never'
  const minutes = Math.round((Date.now() - date.getTime()) / 60000)
  if (minutes < 5) return 'Just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  const days = Math.round(hours / 24)
  if (days < 60) return `${days} days ago`
  return date.toLocaleDateString()
}

function UserRow({ u, isMe, onDeleted }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  async function handleDelete() {
    if (!confirm(`Delete ${u.username}'s account? They can no longer log in. Their past games and scores are kept. This cannot be undone.`)) return
    setBusy(true)
    setErr('')
    try {
      try {
        await api.admin.deleteUser(u.id)
      } catch (e) {
        if (e.status !== 409) throw e
        if (!confirm(`${e.message}. Delete anyway? Their seat stays in the game as a guest, and games they run pass to you.`)) return
        await api.admin.deleteUser(u.id, true)
      }
      onDeleted()
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
        <div style={{ minWidth: 0 }}>
          <div style={{ fontWeight: 500 }}>
            {u.username}
            {u.is_admin && <span className="bdg bo" style={{ marginLeft: 6, fontSize: 10 }}>Admin</span>}
            {!u.is_active && <span className="bdg br" style={{ marginLeft: 6, fontSize: 10 }}>Disabled</span>}
            {!u.email_verified && <span className="bdg" style={{ marginLeft: 6, fontSize: 10, color: 'var(--text-secondary)', border: '1px solid var(--border)' }}>Unverified</span>}
          </div>
          <div className="txt-s" style={{ overflowWrap: 'anywhere' }}>{u.email}</div>
        </div>
        {!isMe && (
          <button className="btns"
            style={{ width: 'auto', color: 'var(--red-text)', borderColor: 'var(--red-text)', flexShrink: 0 }}
            onClick={handleDelete} disabled={busy}>
            {busy ? '…' : 'Delete'}
          </button>
        )}
      </div>

      <div className="txt-s" style={{ marginTop: 8, display: 'grid', gridTemplateColumns: 'auto 1fr', columnGap: 12, rowGap: 2 }}>
        <span>Last seen</span><span style={{ color: 'var(--text-primary)' }}>{ago(u.last_seen_at)}</span>
        <span>Games played</span><span style={{ color: 'var(--text-primary)' }}>{u.games_played}</span>
        <span>In a game now</span>
        <span>
          {u.current_games.length === 0 ? <span style={{ color: 'var(--text-primary)' }}>No</span> : u.current_games.map(g => (
            <Link key={g.code} to={`/game/${g.code}`} className={`bdg ${STATUS_CLASS[g.status]}`}
              style={{ marginRight: 4, fontSize: 10, textDecoration: 'none' }}>
              {g.code} · {STATUS_LABEL[g.status]}
            </Link>
          ))}
        </span>
        <span>Registered</span><span style={{ color: 'var(--text-primary)' }}>{parseUtc(u.created_at)?.toLocaleDateString()}</span>
      </div>
      {err && <p style={{ fontSize: 12, color: 'var(--red-text)', marginTop: 8 }}>{err}</p>}
    </div>
  )
}

export default function AdminPage() {
  const { user } = useAuth()
  const [users, setUsers] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setUsers(await api.admin.users())
      setError('')
    } catch (e) {
      setError(e.message)
    }
  }, [])

  useEffect(() => { if (user?.is_admin) load() }, [user, load])

  if (!user?.is_admin) return <Navigate to="/" replace />

  return (
    <div className="screen">
      <div className="ahead">
        <div>
          <div className="atitle">♠ Admin</div>
          <div className="asub">{users ? `${users.length} registered users` : 'Registered users'}</div>
        </div>
        <Link to="/" className="btns" style={{ width: 'auto', textDecoration: 'none' }}>Back</Link>
      </div>
      <div className="cont">
        {error && <div className="alt altw">{error}</div>}
        {users === null && !error && <Spinner className="mt-8" />}
        {users?.map(u => <UserRow key={u.id} u={u} isMe={u.id === user.id} onDeleted={load} />)}
      </div>
    </div>
  )
}
