import { IconNext } from './Icons'

// The two games, as the picker shows them: name, the round shape drawn as bars, and the scoring

export const VARIANT_NAMES = { mogspar: 'Møgspar', pirat_bridge: 'Pirat Bridge' }

export function otherVariant(variant) {
  return variant === 'pirat_bridge' ? 'mogspar' : 'pirat_bridge'
}

const EXAMPLE_MAX = 7 // the bar shapes below: 14 rounds of up to 7 cards

const CHOICES = [
  {
    variant: 'mogspar',
    rounds: 'Starts with the most cards, down to 1, then back up',
    scoring: 'Make your bid: 10 + bid · Miss: −1 per trick off',
    cards: n => (n <= EXAMPLE_MAX ? EXAMPLE_MAX - n + 1 : n - EXAMPLE_MAX),
  },
  {
    variant: 'pirat_bridge',
    rounds: 'Starts with 1 card, up to the most, then back down',
    scoring: 'Make your bid: 10 + 2 × tricks · Miss: −2 per trick off',
    cards: n => (n <= EXAMPLE_MAX ? n : 2 * EXAMPLE_MAX - n + 1),
  },
]

// `busy`: the variant being saved (its button says so), or null
export default function GameChoiceCards({ onChoose, busy }) {
  return CHOICES.map(c => (
    <button
      key={c.variant}
      type="button"
      className="lcard vchoice"
      onClick={() => onChoose(c.variant)}
      disabled={busy !== null}
    >
      <div className="vchoice-top">
        <h2 className="vchoice-name">{VARIANT_NAMES[c.variant]}</h2>
        <span className="lcard-go">
          {busy === c.variant ? 'Saving…' : <>Choose <IconNext /></>}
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
  ))
}
