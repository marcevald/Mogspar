import { useCallback, useEffect, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../context/AuthContext'
import Spinner from '../components/Spinner'

const STATUS_LABEL = { lobby: 'Lobby', active: 'Live', abandoned: 'Paused', finished: 'Finished' }
const STATUS_CLASS = { lobby: 'bo', active: 'bl', abandoned: 'bo', finished: 'bg' }
const VARIANT_LABEL = { mogspar: 'Møgspar', pirat_bridge: 'Pirat Bridge' }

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

function stamp(value) {
  const date = parseUtc(value)
  if (!date) return '—'
  return date.toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function GameRow({ g, onDeleted }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  async function handleDelete() {
    const warning = g.status === 'finished'
      ? `Delete game ${g.code}? Its rounds and scores go too, and drop out of everyone's statistics.`
      : `Delete game ${g.code}? It is still ${STATUS_LABEL[g.status].toLowerCase()}, and the players lose it.`
    if (!confirm(`${warning} This cannot be undone.`)) return
    setBusy(true)
    setErr('')
    try {
      await api.admin.deleteGame(g.code)
      onDeleted()
    } catch (e) {
      setErr(e.message)
      setBusy(false)
    }
  }

  const dim = { color: 'var(--text-primary)' }
  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
        <div style={{ minWidth: 0 }}>
          <div style={{ fontWeight: 500 }}>
            <Link to={`/game/${g.code}`} style={{ color: 'inherit' }}>{g.code}</Link>
            <span className={`bdg ${STATUS_CLASS[g.status]}`} style={{ marginLeft: 6, fontSize: 10 }}>{STATUS_LABEL[g.status]}</span>
          </div>
          <div className="txt-s">{VARIANT_LABEL[g.variant]} · GM {g.game_master_username}</div>
        </div>
        <button className="btns"
          style={{ flex: 'none', width: 'auto', color: 'var(--red-text)', borderColor: 'var(--red-text)' }}
          onClick={handleDelete} disabled={busy}>
          {busy ? '…' : 'Delete'}
        </button>
      </div>
      <div className="txt-s" style={{ marginTop: 8, display: 'grid', gridTemplateColumns: 'auto 1fr', columnGap: 12, rowGap: 2 }}>
        <span>Players</span><span style={dim}>{g.players.join(', ')}</span>
        <span>Started</span><span style={dim}>{g.started_at ? stamp(g.started_at) : 'Not started'}</span>
        <span>Last activity</span><span style={dim}>{stamp(g.last_activity_at)} · {ago(g.last_activity_at)}</span>
        {g.finished_at && <><span>Finished</span><span style={dim}>{stamp(g.finished_at)}</span></>}
        <span>Rounds played</span><span style={dim}>{g.rounds_played}</span>
      </div>
      {err && <p style={{ fontSize: 12, color: 'var(--red-text)', marginTop: 8 }}>{err}</p>}
    </div>
  )
}

function GamesView() {
  const [status, setStatus] = useState('active')
  const [games, setGames] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setGames(await api.admin.games(status))
      setError('')
    } catch (e) {
      setError(e.message)
    }
  }, [status])

  useEffect(() => { setGames(null); load() }, [load])

  return (
    <>
      <div className="tabs">
        <button className={`tab ${status === 'active' ? 'on' : ''}`} onClick={() => setStatus('active')}>Active</button>
        <button className={`tab ${status === 'finished' ? 'on' : ''}`} onClick={() => setStatus('finished')}>Finished</button>
      </div>
      {error && <div className="alt altw">{error}</div>}
      {games === null && !error && <Spinner className="mt-8" />}
      {games?.length === 0 && <p className="txt-s" style={{ textAlign: 'center' }}>No {status} games.</p>}
      {games?.map(g => <GameRow key={g.code} g={g} onDeleted={load} />)}
    </>
  )
}

const MAIL_LABEL = { verify: 'Verify link', reset: 'Password reset' }

// One line of the activity list: when, who, what, and a badge
function ActivityRow({ at, who, what, badge, badgeClass, badgeStyle, first }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8,
      padding: '8px 0', borderTop: first ? 'none' : '1px solid var(--border-t)' }}>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontWeight: 500, overflowWrap: 'anywhere' }}>{who}</div>
        <div className="txt-s" style={{ overflowWrap: 'anywhere' }}>{stamp(at)} · {ago(at)}{what && <> · {what}</>}</div>
      </div>
      <span className={`bdg ${badgeClass}`} style={{ flex: 'none', fontSize: 10, ...badgeStyle }}>{badge}</span>
    </div>
  )
}

// The newest logins and mails (`GET /admin/activity`), re-read when the tab is opened
function ActivityView() {
  const [kind, setKind] = useState('logins')
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.admin.activity().then(setData, e => setError(e.message))
  }, [])

  const failed = { background: 'var(--red-bg)', color: 'var(--red-text)' }
  return (
    <>
      <div className="tabs">
        <button className={`tab ${kind === 'logins' ? 'on' : ''}`} onClick={() => setKind('logins')}>Logins</button>
        <button className={`tab ${kind === 'mails' ? 'on' : ''}`} onClick={() => setKind('mails')}>Emails</button>
      </div>
      {error && <div className="alt altw">{error}</div>}
      {data === null && !error && <Spinner className="mt-8" />}
      {data && kind === 'logins' && (
        data.logins.length === 0 ? <p className="txt-s" style={{ textAlign: 'center' }}>No logins yet.</p> : (
          <div className="card" style={{ paddingTop: 4, paddingBottom: 4 }}>
            {data.logins.map((e, i) => (
              <ActivityRow key={i} first={i === 0} at={e.at} who={e.username ?? 'Unknown name'}
                badge={e.success ? 'Signed in' : 'Failed'} badgeClass={e.success ? 'bl' : ''}
                badgeStyle={e.success ? undefined : failed} />
            ))}
          </div>
        )
      )}
      {data && kind === 'mails' && (
        data.mails.length === 0 ? <p className="txt-s" style={{ textAlign: 'center' }}>No emails sent yet.</p> : (
          <div className="card" style={{ paddingTop: 4, paddingBottom: 4 }}>
            {data.mails.map((m, i) => (
              <ActivityRow key={i} first={i === 0} at={m.at} who={`${MAIL_LABEL[m.purpose]} to ${m.username}`} what={m.to}
                badge={m.opened ? 'Opened' : 'Not opened'} badgeClass={m.opened ? 'bl' : 'bg'} />
            ))}
          </div>
        )
      )}
    </>
  )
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
            style={{ flex: 'none', width: 'auto', color: 'var(--red-text)', borderColor: 'var(--red-text)' }}
            onClick={handleDelete} disabled={busy}>
            {busy ? '…' : 'Delete'}
          </button>
        )}
      </div>

      <div className="txt-s" style={{ marginTop: 8, display: 'grid', gridTemplateColumns: 'auto 1fr', columnGap: 12, rowGap: 2 }}>
        <span>Last seen</span><span style={{ color: 'var(--text-primary)' }}>{ago(u.last_seen_at)}</span>
        <span>Games played</span><span style={{ color: 'var(--text-primary)' }}>{u.games_played}</span>
        <span>In a game now</span>
        <span><CurrentGames games={u.current_games} /></span>
        <span>Registered</span><span style={{ color: 'var(--text-primary)' }}>{parseUtc(u.created_at)?.toLocaleDateString()}</span>
      </div>
      {err && <p style={{ fontSize: 12, color: 'var(--red-text)', marginTop: 8 }}>{err}</p>}
    </div>
  )
}

function CurrentGames({ games }) {
  if (games.length === 0) return <span style={{ color: 'var(--text-primary)' }}>No</span>
  return games.map(g => (
    <Link key={g.code} to={`/game/${g.code}`} className={`bdg ${STATUS_CLASS[g.status]}`}
      style={{ marginRight: 4, fontSize: 10, textDecoration: 'none' }}>
      {g.code} · {STATUS_LABEL[g.status]}
    </Link>
  ))
}

function GuestRow({ g, onDeleted }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  // A guest's bids and scores have nothing to fall back to: only a guest who never sat in a
  // started game can go (the backend refuses the rest too)
  const hasPlayed = g.games_played > 0 || g.current_games.some(c => c.status !== 'lobby')

  async function handleDelete() {
    if (!confirm(`Delete the guest ${g.username}? This cannot be undone.`)) return
    setBusy(true)
    setErr('')
    try {
      try {
        await api.admin.deleteGuest(g.id)
      } catch (e) {
        if (e.status !== 409) throw e
        if (!confirm(`${e.message}. Delete anyway? They are taken out of those lobbies.`)) return
        await api.admin.deleteGuest(g.id, true)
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
        <div style={{ minWidth: 0, fontWeight: 500, overflowWrap: 'anywhere' }}>{g.username}</div>
        <button className="btns"
          style={{ flex: 'none', width: 'auto', color: 'var(--red-text)', borderColor: 'var(--red-text)' }}
          onClick={handleDelete} disabled={busy || hasPlayed}>
          {busy ? '…' : 'Delete'}
        </button>
      </div>
      <div className="txt-s" style={{ marginTop: 8, display: 'grid', gridTemplateColumns: 'auto 1fr', columnGap: 12, rowGap: 2 }}>
        <span>Games played</span><span style={{ color: 'var(--text-primary)' }}>{g.games_played}</span>
        <span>In a game now</span><span><CurrentGames games={g.current_games} /></span>
        <span>Added</span><span style={{ color: 'var(--text-primary)' }}>{parseUtc(g.created_at)?.toLocaleDateString()}</span>
      </div>
      {hasPlayed && <p className="txt-s" style={{ marginTop: 8 }}>Has played, so can’t be deleted: their scores are part of those games.</p>}
      {err && <p style={{ fontSize: 12, color: 'var(--red-text)', marginTop: 8 }}>{err}</p>}
    </div>
  )
}

function GuestsView({ onCount }) {
  const [guests, setGuests] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const list = await api.admin.guests()
      setGuests(list)
      onCount(list.length)
      setError('')
    } catch (e) {
      setError(e.message)
    }
  }, [onCount])

  useEffect(() => { load() }, [load])

  return (
    <>
      <p className="txt-s" style={{ marginBottom: 8 }}>Players added by name, with no account.</p>
      {error && <div className="alt altw">{error}</div>}
      {guests === null && !error && <Spinner className="mt-8" />}
      {guests?.length === 0 && <p className="txt-s" style={{ textAlign: 'center' }}>No guests.</p>}
      {guests?.map(g => <GuestRow key={g.id} g={g} onDeleted={load} />)}
    </>
  )
}

export default function AdminPage() {
  const { user } = useAuth()
  const [view, setView] = useState('users')
  const [users, setUsers] = useState(null)
  const [error, setError] = useState('')
  const [guestCount, setGuestCount] = useState(null)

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
    <div className="screen app">
      <div className="ahead">
        <div>
          <div className="atitle">♠ Admin</div>
          <div className="asub">
            {view === 'games' ? 'All games'
              : view === 'activity' ? 'Recent logins and emails'
              : view === 'guests' ? (guestCount === null ? 'Guests' : `${guestCount} guests`)
              : users ? `${users.length} registered users` : 'Registered users'}
          </div>
        </div>
        <Link to="/" className="btns" style={{ flex: 'none', width: 'auto', textDecoration: 'none' }}>Back</Link>
      </div>
      <div className="cont">
        <div className="tabs">
          <button className={`tab ${view === 'users' ? 'on' : ''}`} onClick={() => { setView('users'); load() }}>Users</button>
          <button className={`tab ${view === 'guests' ? 'on' : ''}`} onClick={() => setView('guests')}>Guests</button>
          <button className={`tab ${view === 'games' ? 'on' : ''}`} onClick={() => setView('games')}>Games</button>
          <button className={`tab ${view === 'activity' ? 'on' : ''}`} onClick={() => setView('activity')}>Activity</button>
        </div>
        {view === 'games' ? <GamesView /> : view === 'activity' ? <ActivityView /> : view === 'guests' ? <GuestsView onCount={setGuestCount} /> : (
          <>
            {error && <div className="alt altw">{error}</div>}
            {users === null && !error && <Spinner className="mt-8" />}
            {users?.map(u => <UserRow key={u.id} u={u} isMe={u.id === user.id} onDeleted={load} />)}
          </>
        )}
      </div>
    </div>
  )
}
