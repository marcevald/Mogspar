import { useState, useEffect, useCallback, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { api } from '../api'
import Spinner from '../components/Spinner'
import BottomNav from '../components/BottomNav'
import { Dock, DockProvider, DockSlot } from '../components/Dock'
import { IconBack, IconCards, IconChart, IconInfo, IconCheck, IconNext, IconPlus } from '../components/Icons'
import SetupSteps from '../components/SetupSteps'
import NoConnectionScreen from '../components/NoConnectionScreen'
import { useUnreachable } from '../connection'

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function maxCards(numPlayers, game) {
  return game?.max_cards_override ?? Math.floor(52 / numPlayers)
}

function cardsForRound(roundNumber, numPlayers, game) {
  const max = maxCards(numPlayers, game)
  if (game?.variant === 'pirat_bridge') {
    // Pirat Bridge: 1 → max → 1
    if (roundNumber <= max) return roundNumber
    return 2 * max - roundNumber + 1
  }
  // Møgspar (default): max → 1 → max
  if (roundNumber <= max) return max - roundNumber + 1
  return roundNumber - max
}

function totalRounds(numPlayers, game) {
  return 2 * maxCards(numPlayers, game)
}

function biddingOrder(firstSeat, numPlayers) {
  return Array.from({ length: numPlayers }, (_, i) => (firstSeat + i) % numPlayers)
}

function completedRoundsOf(scoreboard) {
  return scoreboard?.scores?.length > 0
    ? Math.max(...scoreboard.scores.map(s => s.rounds_played))
    : 0
}

// A score as the table shows it: +13, −1, 0
function signed(n) {
  return n > 0 ? `+${n}` : n < 0 ? `−${Math.abs(n)}` : '0'
}

const NAV = [
  { key: 'round', label: 'Round', icon: <IconCards /> },
  { key: 'scores', label: 'Scores', icon: <IconChart /> },
  { key: 'info', label: 'Game', icon: <IconInfo /> },
]

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

export default function GamePage() {
  const { code } = useParams()
  const { user, refreshUser } = useAuth()
  const navigate = useNavigate()

  const [game, setGame] = useState(null)
  const [activeRound, setActiveRound] = useState(null)
  const [scoreboard, setScoreboard] = useState(null)
  const [tab, setTab] = useState('round')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  // The round whose tricks the game master chose to enter, from "Play your cards"; kept
  // here, not in RoundTab, so a look at the Scores tab doesn't send them back
  const [enteringRound, setEnteringRound] = useState(null)
  const unreachable = useUnreachable()

  // Opening a game you have a seat in, of the other type (a link, a join by code), switches the
  // account to that game, so Home matches it; Home then says so. Once per game: the GM's switch
  // in the lobby moves them on the server. An admin looking at a game without a seat stays put.
  const followedRef = useRef(null)
  useEffect(() => {
    if (!game || !user || followedRef.current === game.code) return
    followedRef.current = game.code
    const seated = game.players.some(p => p.username === user.username)
    if (!seated || game.variant === user.current_variant) return
    api.auth.setCurrentVariant(game.variant)
      .then(() => {
        sessionStorage.setItem('switchedTo', game.variant)
        return refreshUser()
      })
      .catch(() => {})
  }, [game, user, refreshUser])

  const refresh = useCallback(async () => {
    try {
      const g = await api.games.get(code)
      setGame(g)

      if (g.status !== 'lobby') {
        const sb = await api.games.scoreboard(code)
        setScoreboard(sb)

        // Find active round (first in-progress after all completed rounds)
        try {
          const r = await api.rounds.get(code, completedRoundsOf(sb) + 1)
          setActiveRound(r.status !== 'finished' ? r : null)
        } catch (e) {
          if (e.status === 404) setActiveRound(null)
        }
      }
    } catch (e) {
      // No connection: keep showing the last state (the banner says so) and poll again
      if (!e.unreachable) setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [code])

  useEffect(() => {
    refresh()
    let id = setInterval(refresh, 2500)

    function onVisibility() {
      clearInterval(id)
      if (document.visibilityState === 'visible') {
        refresh() // immediate catch-up when tab becomes visible again
        id = setInterval(refresh, 2500)
      } else {
        id = setInterval(refresh, 30000)
      }
    }

    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      clearInterval(id)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [refresh])

  if (loading) return <Spinner className="min-h-screen" />
  if (error) return (
    <div className="screen" style={{ justifyContent: 'center', alignItems: 'center', gap: 12, padding: 24 }}>
      <p style={{ color: 'var(--red-text)', textAlign: 'center' }}>{error}</p>
      <button className="btns" style={{ flex: 'none' }} onClick={() => navigate('/')}>← Back home</button>
    </div>
  )
  if (!game) return unreachable ? <NoConnectionScreen /> : null

  const isGM = game.game_master_id === user?.id
  const numPlayers = game.players.length
  const hasNav = game.status !== 'lobby' && game.status !== 'abandoned'

  return (
    <DockProvider>
      <div className="screen app">
        <GameHeader game={game} activeRound={activeRound} scoreboard={scoreboard} navigate={navigate} />

        <main className="cont">
          {/* Every action is disabled while there's no connection; the Scores tab only reads */}
          <fieldset className="netlock" disabled={unreachable}>
          {(tab === 'round' || !hasNav) && (
            game.status === 'lobby'
              ? <LobbyView game={game} isGM={isGM} refresh={refresh} navigate={navigate} />
              : game.status === 'finished'
              ? <GameOverView scoreboard={scoreboard} user={user} />
              : game.status === 'abandoned'
              ? <AbandonedView game={game} isGM={isGM} scoreboard={scoreboard} user={user} refresh={refresh} />
              : <RoundTab
                  game={game}
                  activeRound={activeRound}
                  scoreboard={scoreboard}
                  isGM={isGM}
                  numPlayers={numPlayers}
                  refresh={refresh}
                  user={user}
                  enteringRound={enteringRound}
                  setEnteringRound={setEnteringRound}
                />
          )}
          {hasNav && tab === 'info' && (
            <GameInfoTab game={game} user={user} isGM={isGM} refresh={refresh} navigate={navigate} />
          )}
          </fieldset>
          {hasNav && tab === 'scores' && (
            <ScoresTab scoreboard={scoreboard} user={user} />
          )}
        </main>

        {/* The dock is rendered here, outside .cont, so it needs its own lock */}
        <fieldset className="netlock" disabled={unreachable} style={{ flexShrink: 0 }}>
          <DockSlot />
        </fieldset>

        {hasNav && <BottomNav label="Game" items={NAV} active={tab} onChange={setTab} />}
      </div>
    </DockProvider>
  )
}

// ---------------------------------------------------------------------------
// Header: back, the round, and a strip of every round in the game
// ---------------------------------------------------------------------------

function GameHeader({ game, activeRound, scoreboard, navigate }) {
  const numPlayers = game.players.length
  const total = totalRounds(numPlayers, game)
  const completed = completedRoundsOf(scoreboard)
  const playerBySeat = Object.fromEntries(game.players.map(p => [p.seat_index, p]))
  const variant = game.variant === 'pirat_bridge' ? 'Pirat Bridge' : 'Møgspar'

  let title
  let sub = game.code
  let right = null
  if (game.status === 'lobby') {
    title = 'Lobby'
    sub = `${game.code} · ${variant}`
    right = <span className="bdg bo">Waiting</span>
  } else if (game.status === 'finished') {
    title = 'Game over'
    right = <span className="bdg bg">Finished</span>
  } else if (game.status === 'abandoned') {
    title = 'Game paused'
    right = <span className="bdg bo">Paused</span>
  } else if (activeRound) {
    const cards = activeRound.cards_per_player
    const dealer = playerBySeat[activeRound.dealer_seat]?.username
    title = <>Round {activeRound.round_number} <small>of {total}</small></>
    sub = `${cards} card${cards !== 1 ? 's' : ''}${dealer ? ` · Dealer ${dealer}` : ''} · ${game.code}`
    if (activeRound.status === 'bidding') {
      const sum = activeRound.bids.reduce((a, b) => a + b.bid, 0)
      right = (
        <div className="gstat">
          <div className="gstat-val">{sum}/{cards}</div>
          <div className="gstat-lbl">bid so far</div>
        </div>
      )
    } else {
      right = <span className="bdg bo" style={{ marginRight: 6 }}>Playing</span>
    }
  } else {
    const next = Math.min(completed + 1, total)
    title = <>Round {next} <small>of {total}</small></>
    sub = completed >= total ? `All rounds played · ${game.code}` : `Not started yet · ${game.code}`
  }

  // The round being played (or next up) is amber; rounds played are teal
  const current = game.status === 'finished' ? total + 1 : activeRound ? activeRound.round_number : completed + 1
  const max = maxCards(numPlayers, game)

  return (
    <header className="gbar">
      <div className="gbar-row">
        <button type="button" className="ibtn" aria-label="Back to games" onClick={() => navigate('/')}>
          <IconBack />
        </button>
        <div style={{ flex: 1, minWidth: 0 }}>
          <h1 className="gtitle">{title}</h1>
          <div className="gsub">{sub}</div>
        </div>
        {right}
      </div>
      {game.status !== 'lobby' && (
        <div className="rstrip" aria-hidden="true">
          {Array.from({ length: total }, (_, i) => {
            const n = i + 1
            const cards = cardsForRound(n, numPlayers, game)
            return (
              <span
                key={n}
                className={n < current ? 'done' : n === current ? 'cur' : ''}
                style={{ height: `${3 + (17 * cards) / max}px` }}
              />
            )
          })}
        </div>
      )}
    </header>
  )
}

// ---------------------------------------------------------------------------
// Lobby
// ---------------------------------------------------------------------------

function LobbyView({ game, isGM, refresh, navigate }) {
  const { refreshUser } = useAuth()
  const [order, setOrder] = useState(() =>
    [...game.players].sort((a, b) => a.seat_index - b.seat_index).map(p => p.username)
  )
  const [dealerUsername, setDealerUsername] = useState(null)
  const absoluteMax = Math.floor(52 / Math.max(game.players.length, 1))
  const [userSet, setUserSet] = useState(game.max_cards_override != null)
  const [customMax, setCustomMax] = useState(() => game.max_cards_override ?? absoluteMax)
  const variant = game.variant ?? 'mogspar'
  const [switching, setSwitching] = useState(false)
  const [starting, setStarting] = useState(false)
  const [err, setErr] = useState('')

  // Search state (GM only)
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [addingPlayer, setAddingPlayer] = useState(null)

  // Quick-add (GM only): who the GM often plays with, and everyone
  const [frequent, setFrequent] = useState([])
  const [everyone, setEveryone] = useState(null)
  const [showEveryone, setShowEveryone] = useState(false)

  // A failed load only hides the quick-add row: search still works.
  // "You often play with" counts games of this game's variant; with none yet, games of any variant.
  useEffect(() => {
    if (!isGM) return
    let current = true
    api.players.frequent(game.variant)
      .then(list => list.length ? list : api.players.frequent())
      .then(list => { if (current) setFrequent(list) })
      .catch(() => {})
    return () => { current = false }
  }, [isGM, game.variant])

  useEffect(() => {
    if (isGM) api.players.everyone().then(setEveryone).catch(() => {})
  }, [isGM])

  useEffect(() => {
    if (!userSet) setCustomMax(absoluteMax)
    else if (customMax > absoluteMax) setCustomMax(absoluteMax)
  }, [absoluteMax])

  // Sync newly joined players to end of local order
  useEffect(() => {
    setOrder(prev => {
      const existing = new Set(prev)
      const newOnes = game.players.filter(p => !existing.has(p.username)).map(p => p.username)
      return newOnes.length ? [...prev, ...newOnes] : prev
    })
  }, [game.players.length])

  // Debounced player search
  useEffect(() => {
    if (!isGM || searchQuery.length < 1) { setSearchResults([]); return }
    setSearching(true)
    const timer = setTimeout(async () => {
      try { setSearchResults(await api.players.search(searchQuery)) }
      finally { setSearching(false) }
    }, 300)
    return () => clearTimeout(timer)
  }, [searchQuery, isGM])

  function move(i, dir) {
    const j = i + dir
    if (j < 0 || j >= order.length) return
    setOrder(o => { const a = [...o]; [a[i], a[j]] = [a[j], a[i]]; return a })
  }

  async function handleAddPlayer(username) {
    setAddingPlayer(username)
    setErr('')
    try {
      await api.games.addPlayer(game.code, username)
      setSearchQuery('')
      setSearchResults([])
      await refresh()
      // A new name becomes a player, so "Everyone" changes
      if (!everyone?.some(p => p.username === username)) api.players.everyone().then(setEveryone).catch(() => {})
    } catch (e) {
      setErr(e.message)
    } finally {
      setAddingPlayer(null)
    }
  }

  async function handleRemovePlayer(player_id, username) {
    setOrder(o => o.filter(u => u !== username))
    if (username === dealerUsername) setDealerUsername(null)
    setErr('')
    try {
      await api.games.removePlayer(game.code, player_id)
      await refresh()
    } catch (e) {
      setErr(e.message)
      await refresh() // re-sync on failure
    }
  }

  // The GM's current game when the game was made; switching here saves at once, so every player sees it
  async function handleSwitchVariant() {
    setErr('')
    setSwitching(true)
    try {
      await api.games.setVariant(game.code, variant === 'pirat_bridge' ? 'mogspar' : 'pirat_bridge')
      // The server moved the GM's current game with it
      await Promise.all([refresh(), refreshUser().catch(() => {})])
    } catch (e) {
      setErr(e.message)
    } finally {
      setSwitching(false)
    }
  }

  async function handleStart() {
    if (!dealerUsername) { setErr('Pick a dealer before starting: tap ☆ next to their name.'); return }
    setErr('')
    setStarting(true)
    try {
      await api.games.reorder(game.code, order)
      await api.games.setDealer(game.code, dealerUsername)
      const defaultMax = Math.floor(52 / order.length)
      if (customMax !== defaultMax) await api.games.setMaxCards(game.code, customMax)
      await api.games.start(game.code)
      await refresh()
    } catch (e) {
      setErr(e.message)
      setStarting(false)
    }
  }

  // The game master sets up in steps: 2 players, 3 cards (shown as steps 1 and 2 of 2; the
  // game itself is the account's current game). Everyone else just sees the code and who has joined
  const [step, setStep] = useState(2)
  const enoughPlayers = game.players.length >= 2

  function goTo(n) {
    setErr('')
    setStep(n)
    document.querySelector('main.cont')?.scrollTo({ top: 0 })
  }

  // Next stays disabled until then; the line above it says what's missing
  const readyForCards = enoughPlayers && dealerUsername !== null

  const variantName = variant === 'pirat_bridge' ? 'Pirat Bridge' : 'Møgspar'

  if (isGM && step === 3) return (
    <>
      <div className="card">
        <div className="clbl" style={{ textAlign: 'left' }}>Max cards per player</div>
        <div className="bigstep">
          <button className="sbtn lg" aria-label="Fewer cards" onClick={() => { setUserSet(true); setCustomMax(v => Math.max(1, v - 1)) }} disabled={customMax <= 1}>−</button>
          <span className="bigstep-val" aria-live="polite">{customMax}</span>
          <button className="sbtn lg" aria-label="More cards" onClick={() => { setUserSet(true); setCustomMax(v => Math.min(absoluteMax, v + 1)) }} disabled={customMax >= absoluteMax}>+</button>
        </div>
        <p className="txt-s" style={{ textAlign: 'center' }}>
          {2 * customMax} rounds: {variant === 'pirat_bridge' ? `1→${customMax}→1` : `${customMax}→1→${customMax}`}
          <br />
          {customMax === absoluteMax
            ? `The most ${game.players.length} players can get from one deck`
            : `Up to ${absoluteMax} with ${game.players.length} players`}
        </p>
        {customMax !== absoluteMax && (
          <button type="button" className="txt-lnk" style={{ display: 'block', margin: '6px auto 0', padding: 0 }}
            onClick={() => { setUserSet(false); setCustomMax(absoluteMax) }}>
            Use {absoluteMax}
          </button>
        )}
      </div>

      <div className="card">
        <div className="clbl" style={{ textAlign: 'left' }}>Game</div>
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 12, marginBottom: 4 }}>
          <span className="lora" style={{ fontSize: 20, fontWeight: 600 }}>{variantName}</span>
          <button type="button" className="txt-lnk" style={{ padding: 0 }} onClick={handleSwitchVariant} disabled={switching}>
            {switching ? 'Switching…' : `Switch to ${variant === 'pirat_bridge' ? 'Møgspar' : 'Pirat Bridge'}`}
          </button>
        </div>
        <div className="txt-s">
          {variant === 'pirat_bridge'
            ? 'Make your bid: 10 + 2 × tricks · Miss: −2 per trick off'
            : 'Make your bid: 10 + bid · Miss: −1 per trick off'}
        </div>
        <div className="clbl" style={{ textAlign: 'left', marginTop: 18 }}>Players</div>
        <div className="txt-s" style={{ color: 'var(--text-primary)' }}>
          {order.join(' · ')}
        </div>
        <div className="txt-s" style={{ marginTop: 2 }}>{dealerUsername} deals first</div>
      </div>

      <Dock label="Start the game" last>
        <SetupSteps at={2} />
        {err && <div className="dock-hint bad" role="alert">{err}</div>}
        <div className="dock-row">
          <button type="button" className="btns" onClick={() => goTo(2)} disabled={starting}>Back</button>
          <button type="button" className="btnam" onClick={handleStart} disabled={starting}>
            {starting ? 'Starting…' : 'Start game'}
          </button>
        </div>
      </Dock>
    </>
  )

  const inGameUsernames = new Set(game.players.map(p => p.username))
  const trimmed = searchQuery.trim()
  const exactMatch = searchResults.some(r => r.username.toLowerCase() === trimmed.toLowerCase())
  const showAddNew = trimmed.length >= 2 && !exactMatch && !searching
  const notInGame = p => !inGameUsernames.has(p.username)
  const usualLeft = frequent.filter(notInGame)
  const othersLeft = (everyone ?? []).filter(notInGame)
  const quickChips = showEveryone ? othersLeft : usualLeft

  return (
    <>
      {isGM && game.players.length < 26 && (
        <>
          <h2 className="slbl">Add players</h2>
          <div className="card" style={{ padding: 12 }}>
            <label htmlFor="player-search" className="sr-only">Search players by name</label>
            <input
              id="player-search"
              className="inp"
              placeholder="Search by name…"
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
              autoComplete="off"
              autoCorrect="off"
            />
            {searching && <div className="txt-s" style={{ marginTop: 8 }}>Searching…</div>}
            {searchResults.length > 0 && (
              <div style={{ marginTop: 4 }}>
                {searchResults.map(player => {
                  const alreadyIn = inGameUsernames.has(player.username)
                  return (
                    <div key={player.id} className="prow" style={{ padding: '6px 2px' }}>
                      <div style={{ flex: 1, fontSize: 16, minWidth: 0 }}>
                        {player.username}
                        {player.is_registered
                          ? <span className="bdg bl" style={{ marginLeft: 8, fontSize: 11 }}>Account</span>
                          : <span className="bdg bg" style={{ marginLeft: 8, fontSize: 11 }}>Guest</span>
                        }
                      </div>
                      {alreadyIn
                        ? <span className="txt-s">Added</span>
                        : <button className="btns" style={{ flex: 'none' }}
                            onClick={() => handleAddPlayer(player.username)}
                            disabled={addingPlayer === player.username}>
                            {addingPlayer === player.username ? '…' : 'Add'}
                          </button>
                      }
                    </div>
                  )
                })}
              </div>
            )}
            {showAddNew && (
              <button className="btns" style={{ marginTop: 8, width: '100%' }}
                onClick={() => handleAddPlayer(trimmed)}
                disabled={addingPlayer === trimmed}>
                {addingPlayer === trimmed ? 'Adding…' : `+ Add "${trimmed}" as new player`}
              </button>
            )}
          </div>

          {(quickChips.length > 0 || othersLeft.length > 0) && (
            <>
              <div className="chips-head">
                {quickChips.length > 0 && (
                  <h2 className="slbl">{showEveryone ? 'Everyone · A–Z' : 'You often play with'}</h2>
                )}
                {othersLeft.length > 0 && (
                  <button type="button" className="txt-lnk" onClick={() => setShowEveryone(s => !s)}>
                    {showEveryone ? 'Show fewer' : `Everyone (${othersLeft.length})`}
                  </button>
                )}
              </div>
              {quickChips.length > 0 && (
                <div className="chips">
                  {quickChips.map(p => (
                    <button key={p.id} type="button" className="chip"
                      onClick={() => handleAddPlayer(p.username)}
                      disabled={addingPlayer !== null}
                      aria-label={`Add ${p.username}`}>
                      <IconPlus size={18} />{p.username}
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
        </>
      )}

      <h2 className="slbl">Players ({game.players.length} of 26)</h2>
      {isGM && <p className="txt-s" style={{ marginTop: -4, marginBottom: 8 }}>☆ dealer · ↑↓ seat order · ✕ remove</p>}
      <div className="csect">
        {order.map((username, i) => {
          const playerObj = game.players.find(p => p.username === username)
          const isDealer = username === dealerUsername
          const isGMPlayer = username === game.game_master_username
          return (
            <div key={username} className="prow" style={{ gap: 8, paddingRight: 8 }}>
              <div className="seat">{i + 1}</div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 16, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis' }}>{username}</div>
                <div style={{ display: 'flex', gap: 4, marginTop: 2 }}>
                  {isDealer && <span className="tagd">Dealer</span>}
                  {isGMPlayer && <span className="tagd">GM</span>}
                  {playerObj && !playerObj.is_registered && <span className="tagd">Guest</span>}
                </div>
              </div>
              {isGM && (
                <div className="stpr">
                  <button className="sbtn" aria-label={isDealer ? `${username} is the dealer` : `Make ${username} the dealer`}
                    aria-pressed={isDealer}
                    style={isDealer ? { color: 'var(--amber)', borderColor: 'var(--amber)' } : undefined}
                    onClick={() => { setErr(''); setDealerUsername(isDealer ? null : username) }}>
                    {isDealer ? '★' : '☆'}
                  </button>
                  <button className="sbtn" aria-label={`Move ${username} up`} onClick={() => move(i, -1)} disabled={i === 0}>↑</button>
                  <button className="sbtn" aria-label={`Move ${username} down`} onClick={() => move(i, 1)} disabled={i === order.length - 1}>↓</button>
                  {!isGMPlayer && playerObj ? (
                    <button className="sbtn" aria-label={`Remove ${username}`} style={{ color: 'var(--red-text)' }}
                      onClick={() => handleRemovePlayer(playerObj.player_id, username)}>✕</button>
                  ) : <span style={{ width: 44 }} />}
                </div>
              )}
            </div>
          )
        })}
        {game.players.length < 2 && (
          <div className="prow">
            <div className="seat empty">{game.players.length + 1}</div>
            <div className="txt-s" style={{ flex: 1 }}>
              {isGM ? 'Add players above…' : 'Waiting for players…'}
            </div>
          </div>
        )}
      </div>

      {isGM && (
        <button className="btns danger" style={{ width: '100%', marginTop: 8 }}
          onClick={async () => {
            if (!confirm('Permanently delete this game? This cannot be undone.')) return
            try { await api.games.delete(game.code); navigate('/') }
            catch (e) { setErr(e.message) }
          }}>
          Delete game
        </button>
      )}

      <Dock label={isGM ? 'Set up the game' : 'Waiting to start'} last>
        {isGM ? (
          <>
            <SetupSteps at={1} />
            <div className={`dock-hint ${err ? 'bad' : ''}`} role={err ? 'alert' : undefined}>
              {err || (!enoughPlayers
                ? 'Add at least 2 players'
                : dealerUsername
                ? `${game.players.length} players · ${dealerUsername} deals first`
                : 'Tap ☆ to pick who deals first')}
            </div>
            <button className="btnp" onClick={() => goTo(3)} disabled={!readyForCards}>
              Next: cards <IconNext />
            </button>
          </>
        ) : (
          <div className="dock-hint" style={{ textAlign: 'center', padding: '6px 0' }}>
            Waiting for the game master to start the game.
          </div>
        )}
      </Dock>
    </>
  )
}

// ---------------------------------------------------------------------------
// Standings: shared by the Scores tab, game over and a paused game
// ---------------------------------------------------------------------------

function Standings({ scoreboard, user }) {
  const lastRound = scoreboard.rounds?.[scoreboard.rounds.length - 1]
  const lastScore = Object.fromEntries((lastRound?.results ?? []).map(r => [r.username, r.score]))
  const sorted = [...scoreboard.scores].sort((a, b) => b.total_score - a.total_score)

  return (
    <ol className="csect" style={{ listStyle: 'none', padding: 0 }}>
      {sorted.map((s, i) => {
        const delta = lastScore[s.username]
        const me = s.username === user?.username
        return (
          <li key={s.username} className={`strow ${me ? 'me' : ''}`}>
            <span className={`rnk ${i === 0 ? 'r1' : i === 1 ? 'r2' : i === 2 ? 'r3' : ''}`}>{i + 1}</span>
            <span style={{ flex: 1, minWidth: 0, fontSize: 16, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {s.username}{me && ' (you)'}
            </span>
            {delta !== undefined && (
              <span className={`bdg ${delta >= 0 ? 'bl' : 'br'}`} title="Last round">{signed(delta)}</span>
            )}
            <span className="tot" style={s.total_score < 0 ? { color: 'var(--red-text)' } : undefined}>{s.total_score}</span>
          </li>
        )
      })}
    </ol>
  )
}

// ---------------------------------------------------------------------------
// Abandoned view
// ---------------------------------------------------------------------------

function AbandonedView({ game, isGM, scoreboard, user, refresh }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  if (!scoreboard) return <Spinner />

  async function handleResume() {
    setErr('')
    setBusy(true)
    try {
      await api.games.resume(game.code)
      await refresh()
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <div className="alt altw">This game was paused before the last round.</div>
      <h2 className="slbl">Scores so far</h2>
      <Standings scoreboard={scoreboard} user={user} />
      <Dock label="Resume the game" last>
        {isGM ? (
          <>
            {err && <div className="dock-hint bad" role="alert">{err}</div>}
            <button className="btnp" onClick={handleResume} disabled={busy}>Resume game</button>
          </>
        ) : (
          <div className="dock-hint" style={{ textAlign: 'center', padding: '6px 0' }}>
            The game master can resume this game.
          </div>
        )}
      </Dock>
    </>
  )
}

// ---------------------------------------------------------------------------
// Round tab dispatcher
// ---------------------------------------------------------------------------

function RoundTab({ game, activeRound, scoreboard, isGM, numPlayers, refresh, user, enteringRound, setEnteringRound }) {
  const nextRoundNum = completedRoundsOf(scoreboard) + 1
  const nextCards = cardsForRound(nextRoundNum, numPlayers, game)
  const total = totalRounds(numPlayers, game)

  if (!activeRound) {
    // Between rounds or game not started yet
    if (isGM) {
      return (
        <StartRoundView
          game={game}
          roundNum={nextRoundNum}
          cards={nextCards}
          total={total}
          scoreboard={scoreboard}
          user={user}
          refresh={refresh}
        />
      )
    }
    return (
      <>
        <div className="hero wait">
          <div className="hero-num" style={{ fontSize: 56 }}>{nextRoundNum <= total ? nextCards : '♠'}</div>
          <div style={{ flex: 1 }}>
            <div className="hero-lbl">{nextRoundNum <= total ? `Round ${nextRoundNum}` : 'All rounds played'}</div>
            <div className="hero-main">
              {nextRoundNum <= total ? 'Waiting for the game master to deal' : 'Waiting for the game master to finish the game'}
            </div>
          </div>
        </div>
        {scoreboard && (
          <>
            <h2 className="slbl">Standings</h2>
            <Standings scoreboard={scoreboard} user={user} />
          </>
        )}
      </>
    )
  }

  if (activeRound.status === 'bidding') {
    return isGM
      ? <BiddingGMView key={activeRound.round_number} game={game} round={activeRound} numPlayers={numPlayers} refresh={refresh} />
      : <BiddingPlayerView game={game} round={activeRound} user={user} numPlayers={numPlayers} />
  }

  if (activeRound.status === 'playing') {
    if (isGM && enteringRound === activeRound.round_number) {
      return <TrickEntryView key={activeRound.round_number} game={game} round={activeRound} refresh={refresh} />
    }
    return (
      <PlayCardsView
        game={game}
        round={activeRound}
        user={user}
        numPlayers={numPlayers}
        isGM={isGM}
        onEnterTricks={() => {
          setEnteringRound(activeRound.round_number)
          document.querySelector('main.cont')?.scrollTo({ top: 0 })
        }}
      />
    )
  }

  return null
}

// ---------------------------------------------------------------------------
// Start round (GM)
// ---------------------------------------------------------------------------

function StartRoundView({ game, roundNum, cards, total, scoreboard, user, refresh }) {
  const [starting, setStarting] = useState(false)
  const [err, setErr] = useState('')

  async function handleStart() {
    setErr('')
    setStarting(true)
    try {
      await api.rounds.create(game.code, cards)
      await refresh()
    } catch (e) {
      setErr(e.message)
      setStarting(false)
    }
  }

  if (roundNum > total) {
    return <FinishGameView game={game} scoreboard={scoreboard} user={user} refresh={refresh} />
  }

  return (
    <>
      <div className="hero wait">
        <div className="hero-num">{cards}</div>
        <div style={{ flex: 1 }}>
          <div className="hero-lbl">Next: round {roundNum} of {total}</div>
          <div className="hero-main">{cards} card{cards !== 1 ? 's' : ''} each</div>
          <div className="hero-sub" style={{ color: 'var(--text-secondary)' }}>♠ beats all suits</div>
        </div>
      </div>
      {scoreboard && roundNum > 1 && (
        <>
          <h2 className="slbl">Standings</h2>
          <Standings scoreboard={scoreboard} user={user} />
        </>
      )}
      <Dock label="Start the round">
        {err && <div className="dock-hint bad" role="alert">{err}</div>}
        <button className="btnam" onClick={handleStart} disabled={starting}>
          {starting ? 'Starting…' : `Start round ${roundNum}`}
        </button>
      </Dock>
    </>
  )
}

// ---------------------------------------------------------------------------
// Finish game (GM)
// ---------------------------------------------------------------------------

function FinishGameView({ game, scoreboard, user, refresh }) {
  const [finishing, setFinishing] = useState(false)
  const [err, setErr] = useState('')

  async function handleFinish() {
    setErr('')
    setFinishing(true)
    try {
      await api.games.finish(game.code)
      await refresh()
    } catch (e) {
      setErr(e.message)
      setFinishing(false)
    }
  }

  return (
    <>
      <div className="alto alt">All rounds are played. Finish the game to lock in the final scores.</div>
      {scoreboard && <Standings scoreboard={scoreboard} user={user} />}
      <Dock label="Finish the game">
        {err && <div className="dock-hint bad" role="alert">{err}</div>}
        <button className="btnam" onClick={handleFinish} disabled={finishing}>
          {finishing ? 'Finishing…' : 'Finish game'}
        </button>
      </Dock>
    </>
  )
}

// ---------------------------------------------------------------------------
// Game over
// ---------------------------------------------------------------------------

function GameOverView({ scoreboard, user }) {
  if (!scoreboard) return <Spinner />
  const winner = [...scoreboard.scores].sort((a, b) => b.total_score - a.total_score)[0]

  return (
    <>
      {winner && (
        <div className="hero">
          <div className="hero-num" style={{ fontSize: 56 }}>♠</div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div className="hero-lbl">Winner</div>
            <div className="hero-main" style={{ fontSize: 22 }}>{winner.username}</div>
            <div className="hero-sub">{winner.total_score} in total</div>
          </div>
        </div>
      )}
      <h2 className="slbl">Final standings</h2>
      <Standings scoreboard={scoreboard} user={user} />
    </>
  )
}

// ---------------------------------------------------------------------------
// Bidding — GM view: the bidding order, and a number pad in the dock
// ---------------------------------------------------------------------------

function BiddingGMView({ game, round, numPlayers, refresh }) {
  const cards = round.cards_per_player
  const order = biddingOrder(round.first_player_seat, numPlayers)
  const bidsBySeat = Object.fromEntries(round.bids.map(b => [b.seat_index, b.bid]))
  const playerBySeat = Object.fromEntries(game.players.map(p => [p.seat_index, p]))

  // Position of the most-recently-confirmed bid in bidding order — that's the
  // only confirmed row the GM may reopen (backend enforces the same rule).
  const confirmedPositions = order
    .map((seat, i) => (bidsBySeat[seat] !== undefined ? i : -1))
    .filter(i => i >= 0)
  const lastConfirmedPos = confirmedPositions.length ? Math.max(...confirmedPositions) : -1
  const lastConfirmedSeat = lastConfirmedPos >= 0 ? order[lastConfirmedPos] : null

  const nextSeat = order.find(s => bidsBySeat[s] === undefined) ?? null
  const bidsSubmitted = round.bids.length

  const sumSoFar = Object.values(bidsBySeat).reduce((a, b) => a + b, 0)
  const isLastBidder = bidsSubmitted === numPlayers - 1
  const forbiddenBidForNext = cards - sumSoFar

  const [editingSeat, setEditingSeat] = useState(null)
  const activeSeat = editingSeat ?? nextSeat
  const isEditing = editingSeat !== null
  const activePlayer = activeSeat !== null ? playerBySeat[activeSeat] : null

  // The suggested bid: the tricks left, shared by those still to bid. The last bidder's
  // suggestion steps below the forbidden bid.
  const remaining = cards - sumSoFar
  const remainingBidders = numPlayers - bidsSubmitted
  const suggested = isLastBidder
    ? Math.max(0, remaining - 1)
    : Math.max(0, Math.floor(remaining / Math.max(1, remainingBidders)))

  const [bidVal, setBidVal] = useState(suggested)
  const [submitting, setSubmitting] = useState(false)
  const [err, setErr] = useState('')

  // When the active seat changes (round advances, edit opens/closes), recompute pre-fill.
  useEffect(() => {
    if (activeSeat === null) return
    setBidVal(editingSeat !== null ? (bidsBySeat[editingSeat] ?? 0) : suggested)
  }, [activeSeat, editingSeat])

  async function handleConfirm() {
    if (!activePlayer) return
    setErr('')
    setSubmitting(true)
    try {
      await api.rounds.gmBid(game.code, round.round_number, activePlayer.username, bidVal)
      setEditingSeat(null)
      await refresh()
    } catch (e) {
      setErr(e.message)
    } finally {
      setSubmitting(false)
    }
  }

  function startEdit() {
    if (lastConfirmedSeat === null) return
    setEditingSeat(lastConfirmedSeat)
    setErr('')
  }

  function cancelEdit() {
    setEditingSeat(null)
    setErr('')
  }

  // Forbidden-bid check only concerns the last bidder's *new* bid.
  // During edit we reopen an earlier slot, so forbidden doesn't apply to bidVal.
  const forbiddenKey = !isEditing && isLastBidder && forbiddenBidForNext >= 0 ? forbiddenBidForNext : null
  const isForbiddenNewBid = forbiddenKey !== null && bidVal === forbiddenKey

  // Wider pads for big hands, so the dock stays short
  const keys = cards + 1
  const cols = keys <= 8 ? 4 : keys <= 15 ? 5 : 6

  let hint = 'The dot marks the suggested bid'
  let hintClass = ''
  if (isEditing) hint = `Changing ${activePlayer?.username}’s bid`
  else if (forbiddenKey !== null) {
    hint = `Can’t bid ${forbiddenKey}: the bids would add up to ${cards}`
    hintClass = 'bad'
  }

  return (
    <>
      <h2 className="slbl">Bidding order</h2>
      <div className="csect">
        {order.map((seat, i) => {
          const player = playerBySeat[seat]
          if (!player) return null
          const bid = bidsBySeat[seat]
          const confirmed = bid !== undefined
          const isActive = seat === activeSeat
          const isLastToBid = !confirmed && !isActive && i === numPlayers - 1
          const canReopen = seat === lastConfirmedSeat && !isEditing

          const note = isActive
            ? (isEditing ? 'Changing bid' : isLastBidder ? 'Bidding now · last to bid' : 'Bidding now')
            : confirmed
              ? (canReopen ? 'Tap to change' : 'Bid in')
              : isLastToBid ? 'Last to bid' : 'Waiting'

          const content = (
            <>
              <span className={`seat ${isActive ? 'now' : confirmed ? '' : 'wait'}`}>{i + 1}</span>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div className="bname">
                  {player.username}
                  {seat === round.dealer_seat && <span className="tagd">Dealer</span>}
                </div>
                <div className="bnote">{note}</div>
              </div>
              {isActive
                ? <span className="bconf open">{bidVal}</span>
                : confirmed
                  ? <span className="bconf">{bid}</span>
                  : <span className="bconf open">–</span>}
            </>
          )

          if (canReopen || seat === editingSeat) {
            return (
              <button key={seat} type="button" className={`brow prow ${isActive ? 'active' : ''}`}
                style={{ gap: 12 }}
                onClick={seat === editingSeat ? cancelEdit : startEdit}>
                {content}
              </button>
            )
          }
          return <div key={seat} className={`brow ${isActive ? 'active' : ''}`}>{content}</div>
        })}
      </div>

      {activePlayer && (
        <Dock label={`Enter ${activePlayer.username}’s bid`}>
          <div className="dock-head">
            <div style={{ flex: 1, minWidth: 0 }}>
              <div className="dock-title">{activePlayer.username}’s bid</div>
              <div className={`dock-hint ${hintClass}`}>{hint}</div>
            </div>
            {isEditing ? (
              <button type="button" className="btns" style={{ flex: 'none' }} onClick={cancelEdit}>Cancel</button>
            ) : lastConfirmedSeat !== null && (
              <button type="button" className="btns" style={{ flex: 'none' }} onClick={startEdit}>Change last</button>
            )}
          </div>
          <div className="numpad" role="group" aria-label="Bid" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
            {Array.from({ length: keys }, (_, n) => (
              <button
                key={n}
                type="button"
                className={`npk ${n === bidVal && n !== forbiddenKey ? 'on' : ''} ${n === suggested && !isEditing && n !== forbiddenKey ? 'tip' : ''}`}
                style={keys > 15 ? { height: 48, fontSize: 20 } : undefined}
                aria-pressed={n === bidVal}
                aria-label={n === forbiddenKey ? `${n}, not allowed` : `Bid ${n}`}
                disabled={n === forbiddenKey}
                onClick={() => setBidVal(n)}
              >
                {n}
              </button>
            ))}
          </div>
          {err && <div className="dock-hint bad" role="alert">{err}</div>}
          <button className="btnam" onClick={handleConfirm} disabled={submitting || isForbiddenNewBid}>
            {submitting
              ? (isEditing ? 'Updating…' : 'Confirming…')
              : isEditing
                ? `Update ${activePlayer.username}: ${bidVal}`
                : `Confirm ${activePlayer.username}: ${bidVal}`}
          </button>
        </Dock>
      )}
    </>
  )
}

// ---------------------------------------------------------------------------
// Bidding — player (read-only) view
// ---------------------------------------------------------------------------

function BidList({ game, round, user, numPlayers, showNext = true }) {
  const order = biddingOrder(round.first_player_seat, numPlayers)
  const bidsBySeat = Object.fromEntries(round.bids.map(b => [b.seat_index, b.bid]))
  const playerBySeat = Object.fromEntries(game.players.map(p => [p.seat_index, p]))
  const nextSeat = showNext ? (order.find(s => bidsBySeat[s] === undefined) ?? null) : null

  return (
    <div className="csect">
      {order.map((seat, i) => {
        const player = playerBySeat[seat]
        if (!player) return null
        const bid = bidsBySeat[seat]
        const isActive = seat === nextSeat
        const me = player.username === user?.username
        return (
          <div key={seat} className={`brow ${isActive ? 'active' : me ? 'me' : ''}`}>
            <span className={`seat ${isActive ? 'now' : bid !== undefined ? '' : 'wait'}`}>{i + 1}</span>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div className="bname">
                {player.username}{me && ' (you)'}
                {seat === round.dealer_seat && <span className="tagd">Dealer</span>}
              </div>
              {isActive && <div className="bnote">Bidding now…</div>}
            </div>
            {bid !== undefined
              ? <span className="bconf">{bid}</span>
              : <span className="bconf open">–</span>}
          </div>
        )
      })}
    </div>
  )
}

function BiddingPlayerView({ game, round, user, numPlayers }) {
  const cards = round.cards_per_player
  const order = biddingOrder(round.first_player_seat, numPlayers)
  const bidsBySeat = Object.fromEntries(round.bids.map(b => [b.seat_index, b.bid]))
  const playerBySeat = Object.fromEntries(game.players.map(p => [p.seat_index, p]))
  const myPlayer = game.players.find(p => p.username === user?.username)
  const myBid = myPlayer ? bidsBySeat[myPlayer.seat_index] : undefined
  const nextSeat = order.find(s => bidsBySeat[s] === undefined) ?? null
  const nextPlayer = nextSeat !== null ? playerBySeat[nextSeat] : null
  const sum = round.bids.reduce((a, b) => a + b.bid, 0)
  const isLastBidder = round.bids.length === numPlayers - 1
  const forbidden = cards - sum
  const myTurn = myPlayer && nextSeat === myPlayer.seat_index
  const before = myPlayer ? order.indexOf(myPlayer.seat_index) - round.bids.length : 0

  return (
    <>
      {myPlayer && (myBid !== undefined ? (
        <section className="hero" aria-label="Your bid">
          <div className="hero-num">{myBid}</div>
          <div style={{ flex: 1 }}>
            <div className="hero-lbl">Your bid</div>
            <div className="hero-main">Win exactly {myBid} trick{myBid !== 1 ? 's' : ''}</div>
          </div>
        </section>
      ) : (
        <section className={`hero ${myTurn ? '' : 'wait'}`} aria-label="Your bid">
          <div className="hero-num" style={{ fontSize: 56 }}>{cards}</div>
          <div style={{ flex: 1 }}>
            <div className="hero-lbl">{cards} card{cards !== 1 ? 's' : ''} each</div>
            <div className="hero-main">
              {myTurn ? 'Your turn: tell the game master your bid' : `${before} to bid before you`}
            </div>
          </div>
        </section>
      ))}

      {nextPlayer && isLastBidder && forbidden >= 0 && (
        <div className="alt altw">
          <strong>{nextPlayer.username === user?.username ? 'You are' : `${nextPlayer.username} is`}</strong> bidding last
          and can’t bid {forbidden}.
        </div>
      )}

      <h2 className="slbl">Everyone’s bids</h2>
      <BidList game={game} round={round} user={user} numPlayers={numPlayers} />
      <p className="txt-s" style={{ textAlign: 'center' }}>Updates as the game master enters bids</p>
    </>
  )
}

// ---------------------------------------------------------------------------
// Trick entry — GM view: a stepper on every row, the last player gets the rest
// ---------------------------------------------------------------------------

function TrickEntryView({ game, round, refresh }) {
  const cards = round.cards_per_player
  const numPlayers = game.players.length
  const bidsBySeat = Object.fromEntries(round.bids.map(b => [b.seat_index, b.bid]))
  const playerBySeat = Object.fromEntries(game.players.map(p => [p.seat_index, p]))

  // Use bidding order (same as BiddingGMView) so the display matches
  const seats = biddingOrder(round.first_player_seat, numPlayers)

  // Pre-fill everyone with their bid value
  const [tricks, setTricks] = useState(() =>
    Object.fromEntries(seats.map(s => [s, bidsBySeat[s] ?? 0]))
  )
  const [touched, setTouched] = useState(() => new Set())
  const [submitting, setSubmitting] = useState(false)
  const [err, setErr] = useState('')

  // The last player in bidding order is auto-resolved to make the total correct
  const lastSeat = seats[seats.length - 1]
  const otherSeats = seats.slice(0, -1)
  const sumOfOthers = otherSeats.reduce((sum, s) => sum + (tricks[s] ?? 0), 0)
  const autoLast = Math.max(0, cards - sumOfOthers)

  // Effective tricks map: others use their state, last is auto-computed
  const effectiveTricks = { ...tricks, [lastSeat]: autoLast }
  const totalTricks = Object.values(effectiveTricks).reduce((a, b) => a + b, 0)
  const valid = totalTricks === cards
  const over = sumOfOthers > cards

  // Every seat must be explicitly acknowledged before confirm enables —
  // otherwise the pre-filled numbers could be committed with one reflex tap.
  const allAcknowledged = seats.every(s => touched.has(s))
  const acknowledgedCount = seats.filter(s => touched.has(s)).length

  function adjust(seat, delta) {
    setTricks(tv => ({ ...tv, [seat]: Math.min(cards, Math.max(0, (tv[seat] ?? 0) + delta)) }))
    setTouched(s => new Set(s).add(seat))
  }

  function toggleChecked(seat) {
    setTouched(s => {
      const n = new Set(s)
      if (n.has(seat)) n.delete(seat)
      else n.add(seat)
      return n
    })
  }

  async function handleConfirm() {
    if (!valid || !allAcknowledged) return
    setErr('')
    setSubmitting(true)
    try {
      const results = game.players.map(p => ({
        username: p.username,
        tricks_won: effectiveTricks[p.seat_index] ?? 0,
      }))
      await api.rounds.submitResults(game.code, round.round_number, results)
      await refresh()
    } catch (e) {
      setErr(e.message)
      setSubmitting(false)
    }
  }

  const lastName = playerBySeat[lastSeat]?.username
  const status = over
    ? `Too many tricks: ${sumOfOthers} placed, ${cards} dealt`
    : !allAcknowledged
      ? `Tick each player once you’ve checked them (${acknowledgedCount} of ${seats.length})`
      : `All checked · ${lastName} gets the rest (${autoLast})`

  return (
    <>
      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
          <span style={{ fontSize: 15, fontWeight: 600 }}>Tricks placed</span>
          <span className="lora" style={{ fontSize: 22, fontWeight: 600, color: over ? 'var(--red-text)' : 'var(--accent-text)' }}>
            {over ? sumOfOthers : totalTricks} <span style={{ fontSize: 15, color: 'var(--text-secondary)' }}>of {cards}</span>
          </span>
        </div>
        <div className="meter" aria-hidden="true">
          {Array.from({ length: cards }, (_, i) => (
            <span key={i} className={over ? 'over' : i < sumOfOthers ? 'on' : 'auto'} />
          ))}
        </div>
      </div>

      <div className="csect">
        {seats.map(seat => {
          const p = playerBySeat[seat]
          if (!p) return null
          const bid = bidsBySeat[seat] ?? 0
          const t = effectiveTricks[seat] ?? 0
          const isAuto = seat === lastSeat
          const checked = touched.has(seat)
          const off = Math.abs(t - bid)
          return (
            <div key={seat} className="tkrow">
              <button type="button" className={`ck ${checked ? 'on' : ''}`} aria-pressed={checked}
                aria-label={`Mark ${p.username} as checked`} onClick={() => toggleChecked(seat)}>
                <span>{checked && <IconCheck />}</span>
              </button>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div className="bname">
                  {p.username}
                  {seat === round.dealer_seat && <span className="tagd">Dealer</span>}
                </div>
                <div className="bnote">
                  Bid {bid} · {off === 0
                    ? <span className="hit">made it</span>
                    : <span className="miss">off by {off}</span>}
                </div>
              </div>
              {isAuto ? (
                <div className="tkauto">
                  <div className="tkauto-num">{t}</div>
                  <div className="txt-s" style={{ fontSize: 12 }}>the rest</div>
                </div>
              ) : (
                <div className="stpr">
                  <button type="button" className="sbtn lg" aria-label={`One trick fewer for ${p.username}`}
                    onClick={() => adjust(seat, -1)} disabled={t <= 0}>−</button>
                  <span className="sval" aria-live="polite">{t}</span>
                  <button type="button" className="sbtn lg" aria-label={`One trick more for ${p.username}`}
                    onClick={() => adjust(seat, +1)} disabled={t >= cards}>+</button>
                </div>
              )}
            </div>
          )
        })}
      </div>

      <Dock label="Save the round">
        <div className={`dock-hint ${over ? 'bad' : allAcknowledged ? 'ok' : ''}`} style={{ textAlign: 'center' }}>{status}</div>
        {err && <div className="dock-hint bad" role="alert">{err}</div>}
        <button className="btnp" onClick={handleConfirm} disabled={!valid || !allAcknowledged || submitting}>
          {submitting ? 'Saving…' : `Save round ${round.round_number}`}
        </button>
      </Dock>
    </>
  )
}

// ---------------------------------------------------------------------------
// Playing phase — player view
// ---------------------------------------------------------------------------

// Between bidding and trick entry: every bid is in, now the hand is played. Everyone sees
// this; the game master moves on to entering tricks from its dock.
function PlayCardsView({ game, round, user, numPlayers, isGM, onEnterTricks }) {
  const cards = round.cards_per_player
  const bidTotal = round.bids.reduce((sum, b) => sum + b.bid, 0)
  const myBid = round.bids.find(b => b.username === user?.username)?.bid
  // The last-bidder rule keeps the bids from adding up to the tricks there are
  const over = bidTotal > cards
  const spare = cards - bidTotal

  return (
    <>
      <section className="hero play" aria-label="Play your cards">
        <div className="play-suits" aria-hidden="true">♠ ♥ ♣ ♦</div>
        <h2 className="play-title">Play your cards!</h2>
        <div className="hero-sub">
          {cards} card{cards !== 1 ? 's' : ''} each · ♠ beats all suits
        </div>
        {myBid !== undefined && (
          <div className="play-mine">
            You bid {myBid}: win exactly {myBid} trick{myBid !== 1 ? 's' : ''}
          </div>
        )}
      </section>

      <div className={`alt ${over ? 'altw' : 'alti'}`} style={{ marginTop: 12 }}>
        {over
          ? `${bidTotal} tricks bid, only ${cards} to win: someone will miss.`
          : `${bidTotal} trick${bidTotal !== 1 ? 's' : ''} bid out of ${cards}: ${spare} trick${spare !== 1 ? 's' : ''} nobody wants.`}
      </div>

      <h2 className="slbl">Bids this round</h2>
      <BidList game={game} round={round} user={user} numPlayers={numPlayers} showNext={false} />

      {isGM ? (
        <Dock label="Enter tricks">
          <div className="dock-hint">When the last trick is played, enter who won what.</div>
          <button type="button" className="btnp" onClick={onEnterTricks}>
            Enter tricks <IconNext />
          </button>
        </Dock>
      ) : (
        <p className="txt-s" style={{ textAlign: 'center', marginTop: 12 }}>
          The game master enters the tricks after the last one.
        </p>
      )}
    </>
  )
}

// ---------------------------------------------------------------------------
// Scores tab: standings, then every round
// ---------------------------------------------------------------------------

function ScoresTab({ scoreboard, user }) {
  if (!scoreboard) return <Spinner />
  const players = scoreboard.scores // in seat order
  const rounds = scoreboard.rounds ?? []

  return (
    <>
      <h2 className="slbl">Standings</h2>
      <Standings scoreboard={scoreboard} user={user} />

      {rounds.length > 0 && (
        <>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginTop: 16, marginBottom: 8 }}>
            <h2 className="slbl" style={{ margin: 0 }}>Round by round</h2>
            <span className="txt-s">bid / won{players.length > 4 ? ' · swipe →' : ''}</span>
          </div>
          <div className="rtwrap">
            <table className="rtable">
              <thead>
                <tr>
                  <th scope="col">Round</th>
                  {players.map(p => (
                    <th key={p.username} scope="col" className={p.username === user?.username ? 'me' : undefined}>
                      <div style={{ maxWidth: 72, margin: '0 auto', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.username}</div>
                    </th>
                  ))}
                </tr>
              </thead>
              {/* Totals first, then the newest round at the top */}
              <tbody className="rt-total">
                <tr>
                  <th scope="row">Total</th>
                  {players.map(p => (
                    <td key={p.username} className={p.username === user?.username ? 'me' : undefined}>{p.total_score}</td>
                  ))}
                </tr>
              </tbody>
              <tbody>
                {[...rounds].reverse().map(r => {
                  const byName = Object.fromEntries(r.results.map(x => [x.username, x]))
                  return (
                    <tr key={r.round_number}>
                      <th scope="row">
                        <div>{r.round_number}</div>
                        <div className="rt-sub">{r.cards_per_player} card{r.cards_per_player !== 1 ? 's' : ''}</div>
                      </th>
                      {players.map(p => {
                        const x = byName[p.username]
                        return (
                          <td key={p.username} className={p.username === user?.username ? 'me' : undefined}>
                            {x ? (
                              <>
                                <div className={`rt-score ${x.bid === x.tricks_won ? 'hit' : 'miss'}`}>{signed(x.score)}</div>
                                <div className="rt-sub">{x.bid} / {x.tricks_won}</div>
                              </>
                            ) : '–'}
                          </td>
                        )
                      })}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  )
}

// ---------------------------------------------------------------------------
// Game info tab
// ---------------------------------------------------------------------------

function GameInfoTab({ game, user, isGM, refresh, navigate }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  async function handleAbandon() {
    if (!confirm('Pause this game? You can resume it later.')) return
    setBusy(true)
    try {
      await api.games.abandon(game.code)
      await refresh()
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function handleDelete() {
    if (!confirm('Permanently delete this game? This cannot be undone.')) return
    setBusy(true)
    try {
      await api.games.delete(game.code)
      navigate('/')
    } catch (e) {
      setErr(e.message)
      setBusy(false)
    }
  }

  return (
    <>
      <div className="cblk">
        <div className="clbl">Game code</div>
        <div className="cval">{game.code}</div>
        <div className="txt-s" style={{ marginTop: 6 }}>
          {game.variant === 'pirat_bridge' ? 'Pirat Bridge' : 'Møgspar'}
        </div>
        <button type="button" className="btns" style={{ marginTop: 12, width: '100%' }}
          onClick={() => navigator.clipboard?.writeText(game.code)}>
          Copy code
        </button>
      </div>

      <h2 className="slbl">Players</h2>
      <div className="csect">
        {game.players.map(p => (
          <div key={p.seat_index} className="prow">
            <div className="seat">{p.seat_index + 1}</div>
            <div style={{ flex: 1, fontSize: 16, fontWeight: 600 }}>
              {p.username}{p.username === user?.username && ' (you)'}
            </div>
            {p.username === game.game_master_username && <span className="bdg bo">GM</span>}
          </div>
        ))}
      </div>

      {isGM && (
        <>
          <h2 className="slbl">Game master</h2>
          {err && <p className="alt altr">{err}</p>}
          {game.status === 'active' && (
            <button className="btns warn" style={{ width: '100%', marginBottom: 8 }} onClick={handleAbandon} disabled={busy}>
              Pause game
            </button>
          )}
          <button className="btns danger" style={{ width: '100%' }} onClick={handleDelete} disabled={busy}>
            Delete game
          </button>
        </>
      )}
    </>
  )
}
