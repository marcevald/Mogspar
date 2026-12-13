import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { IconBack, IconNext } from '../components/Icons'
import SetupSteps from '../components/SetupSteps'

// Between Home's "New game" and the lobby: which game is played is the first thing chosen,
// so everyone in the lobby already sees it.

const EXAMPLE_MAX = 7 // the bar shapes below: 14 rounds of up to 7 cards

const CHOICES = [
  {
    variant: 'mogspar',
    name: 'Møgspar',
    rounds: 'Starts with the most cards, down to 1, then back up',
    scoring: 'Make your bid: 10 + bid · Miss: −1 per trick off',
    cards: n => (n <= EXAMPLE_MAX ? EXAMPLE_MAX - n + 1 : n - EXAMPLE_MAX),
  },
  {
    variant: 'pirat_bridge',
    name: 'Pirat Bridge',
    rounds: 'Starts with 1 card, up to the most, then back down',
    scoring: 'Make your bid: 10 + 2 × tricks · Miss: −2 per trick off',
    cards: n => (n <= EXAMPLE_MAX ? n : 2 * EXAMPLE_MAX - n + 1),
  },
]

export default function NewGamePage() {
  const navigate = useNavigate()
  const [creating, setCreating] = useState(null)
  const [err, setErr] = useState('')

  async function choose(variant) {
    setErr('')
    setCreating(variant)
    try {
      const game = await api.games.create(variant)
      navigate(`/game/${game.code}`, { replace: true })
    } catch (e) {
      setErr(e.message)
      setCreating(null)
    }
  }

  return (
    <div className="screen app">
      <header className="gbar">
        <div className="gbar-row">
          <button type="button" className="ibtn" aria-label="Back to games" onClick={() => navigate('/')}>
            <IconBack />
          </button>
          <div style={{ flex: 1, minWidth: 0 }}>
            <h1 className="gtitle">New game</h1>
            <div className="gsub">Which game are you playing?</div>
          </div>
        </div>
      </header>

      <main className="cont">
        {err && <div className="alt altw" role="alert">{err}</div>}
        {CHOICES.map(c => (
          <button
            key={c.variant}
            type="button"
            className="lcard vchoice"
            onClick={() => choose(c.variant)}
            disabled={creating !== null}
          >
            <div className="vchoice-top">
              <h2 className="vchoice-name">{c.name}</h2>
              <span className="lcard-go">
                {creating === c.variant ? 'Creating…' : <>Choose <IconNext /></>}
              </span>
            </div>
            <div className="rstrip vchoice-strip" aria-hidden="true">
              {Array.from({ length: 2 * EXAMPLE_MAX }, (_, i) => (
                <span key={i} style={{ height: `${3 + (25 * c.cards(i + 1)) / EXAMPLE_MAX}px` }} />
              ))}
            </div>
            <p className="vchoice-line">{c.rounds}</p>
            <p className="vchoice-line txt-s">{c.scoring}</p>
          </button>
        ))}
      </main>

      <section className="dock last" aria-label="Setting up a game">
        <SetupSteps at={1} />
        <div className="dock-hint">Next you add the players, then pick how many cards.</div>
      </section>
    </div>
  )
}
