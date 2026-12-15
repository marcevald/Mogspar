import { useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { api } from '../api'
import Spinner from '../components/Spinner'
import StatsView from '../components/StatsView'
import ChangeEmailForm from '../components/ChangeEmailForm'
import ChangeUsernameForm from '../components/ChangeUsernameForm'
import InstallCard from '../components/InstallCard'
import PickGamePage from './PickGamePage'
import { VARIANT_NAMES, otherVariant } from '../components/GameChoice'
import BottomNav from '../components/BottomNav'
import { IconCards, IconChart, IconUser, IconNext, IconPlus } from '../components/Icons'
import usePolling from '../hooks/usePolling'

const NAV = [
  { key: 'home', label: 'Games', icon: <IconCards /> },
  { key: 'stats', label: 'Stats', icon: <IconChart /> },
  { key: 'profile', label: 'Profile', icon: <IconUser /> },
]

export default function HomePage() {
  const { user, logout, refreshUser } = useAuth()
  const navigate = useNavigate()
  const [games, setGames] = useState([])
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState('home')
  const [changingEmail, setChangingEmail] = useState(false)
  const [changingUsername, setChangingUsername] = useState(false)
  // The account's current game: Home, New game and stats show only that one
  const variant = user?.current_variant ?? null
  const variantRef = useRef(variant)
  variantRef.current = variant
  const [switching, setSwitching] = useState(false)
  const [switchErr, setSwitchErr] = useState('')
  // Set by GamePage when opening a game of the other type switched the account to it
  const [switchedTo, setSwitchedTo] = useState(() => sessionStorage.getItem('switchedTo'))

  // Without a connection the list stays loading (not "No games yet") until a poll gets through.
  // A list asked for before a switch is dropped, so it can't show the other game's games.
  function loadGames() {
    const asked = variantRef.current
    if (!asked) return
    api.games.list(asked)
      .then(g => { if (variantRef.current === asked) { setGames(g); setLoading(false) } })
      .catch(e => { if (!e.unreachable && variantRef.current === asked) setLoading(false) })
  }

  useEffect(() => {
    setGames([])
    setLoading(true)
    loadGames()
  }, [variant])

  function dismissSwitched() {
    sessionStorage.removeItem('switchedTo')
    setSwitchedTo(null)
  }

  async function switchGame() {
    setSwitchErr('')
    setSwitching(true)
    try {
      await api.auth.setCurrentVariant(otherVariant(variant))
      dismissSwitched()
      await refreshUser()
    } catch (e) {
      setSwitchErr(e.message)
    } finally {
      setSwitching(false)
    }
  }

  usePolling(() => {
    // While an email change waits for its link, also re-read `/auth/me`, so the new
    // address shows once the link has been opened (in this browser or another)
    if (user?.pending_email) refreshUser().catch(() => {})
    loadGames()
  }, 10000, 60000)

  const liveGames = games.filter(g => g.status === 'active')
  const waitingGames = games.filter(g => g.status === 'lobby' || g.status === 'abandoned')
  const pastGames = games.filter(g => g.status === 'finished')
  const open = code => navigate(`/game/${code}`)

  const initial = user?.username?.[0]?.toUpperCase() ?? '?'

  if (!variant) return <PickGamePage />
  const gameName = VARIANT_NAMES[variant]

  return (
    <div className="screen app">
      <header className="ahead">
        <div style={{ minWidth: 0 }}>
          <h1 className="atitle">♠ {gameName}</h1>
          <button type="button" className="txt-lnk" style={{ padding: 0, minHeight: 32 }} onClick={switchGame} disabled={switching}>
            {switching ? 'Switching…' : `Switch to ${VARIANT_NAMES[otherVariant(variant)]}`}
          </button>
        </div>
        <button type="button" className="av" aria-label="Your profile" onClick={() => setTab('profile')}>
          {initial}
        </button>
      </header>

      <main className="cont">
        {switchErr && <div className="alt altw" role="alert">{switchErr}</div>}
        {switchedTo === variant && (
          <div className="alt alti" role="status" style={{ display: 'flex', alignItems: 'center', gap: 8, paddingRight: 4 }}>
            <span style={{ flex: 1 }}>Switched to {gameName}, the game you just opened.</span>
            <button type="button" className="ibtn" style={{ color: 'inherit', width: 36, height: 36 }} aria-label="Dismiss" onClick={dismissSwitched}>✕</button>
          </div>
        )}
        {tab === 'home' && (
          <>
          <InstallCard />
          {loading ? (
            <Spinner className="mt-8" />
          ) : (
            <>
              {liveGames.length > 0 && (
                <>
                  <h2 className="slbl">Playing now</h2>
                  {liveGames.map(game => <LiveGameCard key={game.id} game={game} onOpen={() => open(game.code)} />)}
                </>
              )}

              {waitingGames.length > 0 && (
                <>
                  <h2 className="slbl">Waiting to start</h2>
                  <div className="csect">
                    {waitingGames.map(game => <GameRow key={game.id} game={game} onOpen={() => open(game.code)} />)}
                  </div>
                </>
              )}

              {pastGames.length > 0 && (
                <>
                  <h2 className="slbl">Past games</h2>
                  <div className="csect">
                    {pastGames.map(game => <GameRow key={game.id} game={game} onOpen={() => open(game.code)} />)}
                  </div>
                </>
              )}

              {games.length === 0 && (
                <div className="card" style={{ textAlign: 'center', padding: '32px 16px' }}>
                  <div className="lora" style={{ fontSize: 36, marginBottom: 8 }}>♠</div>
                  <p style={{ fontSize: 15, color: 'var(--text-secondary)' }}>
                    No games yet. Start one below, or join with a code.
                  </p>
                </div>
              )}
            </>
          )}
          </>
        )}

        {tab === 'stats' && <StatsView variant={variant} />}

        {tab === 'profile' && (
          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 16 }}>
              <div className="av" style={{ width: 52, height: 52, fontSize: 22 }}>{initial}</div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 17, fontWeight: 600, overflowWrap: 'anywhere' }}>
                  {user?.username}
                  {!changingUsername && !changingEmail && (
                    <>
                      {' '}
                      <button type="button" className="txt-lnk" style={{ padding: 0, fontSize: 13, fontWeight: 400 }}
                        onClick={() => setChangingUsername(true)}>
                        Change
                      </button>
                    </>
                  )}
                </div>
                <div className="txt-s" style={{ overflowWrap: 'anywhere' }}>
                  {user?.email}
                  {!changingEmail && !changingUsername && (
                    <>
                      {' · '}
                      <button type="button" className="txt-lnk" style={{ padding: 0 }} onClick={() => setChangingEmail(true)}>
                        Change
                      </button>
                    </>
                  )}
                </div>
              </div>
            </div>
            {user?.pending_email && (
              <div className="alt altw">
                Waiting for you to open the link sent to <strong>{user.pending_email}</strong>.
                Until then, your email stays {user.email}.
              </div>
            )}
            {changingUsername && (
              <div style={{ marginBottom: 16 }}>
                <ChangeUsernameForm onDone={() => setChangingUsername(false)} onCancel={() => setChangingUsername(false)} />
              </div>
            )}
            {changingEmail && (
              <div style={{ marginBottom: 16 }}>
                <ChangeEmailForm onSent={() => setChangingEmail(false)} onCancel={() => setChangingEmail(false)} />
              </div>
            )}
            {user?.is_admin && (
              <button className="btns" style={{ width: '100%', marginBottom: 8 }} onClick={() => navigate('/admin')}>
                Admin: registered users
              </button>
            )}
            <button className="btns" style={{ width: '100%' }} onClick={logout}>Sign out</button>
          </div>
        )}
      </main>

      {tab === 'home' && <StartOrJoin variant={variant} onOpen={open} />}

      <BottomNav label="Main" items={NAV} active={tab} onChange={setTab} />
    </div>
  )
}

// The dock on Home: join a game by its code, or start a new one of the current game
function StartOrJoin({ variant, onOpen }) {
  const [code, setCode] = useState('')
  const [joining, setJoining] = useState(false)
  const [creating, setCreating] = useState(false)
  const [err, setErr] = useState('')

  async function handleNew() {
    setErr('')
    setCreating(true)
    try {
      const game = await api.games.create(variant)
      onOpen(game.code)
    } catch (e) {
      setErr(e.message)
      setCreating(false)
    }
  }

  async function handleJoin(e) {
    e.preventDefault()
    const wanted = code.trim().toUpperCase()
    if (!wanted) return
    setErr('')
    setJoining(true)
    try {
      await api.games.join(wanted)
      onOpen(wanted)
    } catch (e) {
      // Already in the game: just open it
      if (e.status === 400 && e.message === 'Already in this game') onOpen(wanted)
      else setErr(e.message)
      setJoining(false)
    }
  }

  return (
    <section className="dock" aria-label="Start or join a game">
      <form className="row" onSubmit={handleJoin}>
        <label htmlFor="join-code" className="sr-only">Game code</label>
        <input
          id="join-code"
          className="inp"
          style={{ flex: 1, minWidth: 0, minHeight: 52 }}
          placeholder="Game code"
          value={code}
          onChange={e => setCode(e.target.value)}
          autoCapitalize="characters"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
        />
        <button type="submit" className="btns" style={{ flex: 'none', minHeight: 52, padding: '0 20px' }} disabled={joining || !code.trim()}>
          {joining ? '…' : 'Join'}
        </button>
      </form>
      {err && <div className="dock-hint bad" role="alert">{err}</div>}
      <button type="button" className="btnp" onClick={handleNew} disabled={creating}>
        <IconPlus />
        {creating ? 'Creating…' : `New ${VARIANT_NAMES[variant]} game`}
      </button>
    </section>
  )
}

function LiveGameCard({ game, onOpen }) {
  return (
    <button type="button" className="lcard" onClick={onOpen}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <span className="lora" style={{ fontSize: 24, fontWeight: 600, letterSpacing: 1 }}>{game.code}</span>
        <span className="bdg bl"><span className="dot" />Live</span>
      </div>
      <div style={{ fontSize: 15, color: 'var(--text-secondary)', marginTop: 4 }}>
        {game.players.length} player{game.players.length !== 1 ? 's' : ''}
      </div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: 16 }}>
        <span className="avs" aria-hidden="true">
          {game.players.slice(0, 6).map(p => (
            <span key={p.seat_index} className="av">{p.username[0].toUpperCase()}</span>
          ))}
        </span>
        <span className="lcard-go">Open game <IconNext /></span>
      </div>
    </button>
  )
}

function GameRow({ game, onOpen }) {
  const badge = game.status === 'lobby'
    ? <span className="bdg bo">Lobby</span>
    : game.status === 'abandoned'
    ? <span className="bdg bo">Paused</span>
    : <span className="bdg bg">Finished</span>

  return (
    <button type="button" className="prow" onClick={onOpen}>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div className="gccode">{game.code}</div>
        <div className="txt-s" style={{ marginTop: 2 }}>
          {shortDate(game.created_at)} · {game.players.length} player{game.players.length !== 1 ? 's' : ''}
        </div>
      </div>
      {badge}
    </button>
  )
}

function shortDate(iso) {
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}
