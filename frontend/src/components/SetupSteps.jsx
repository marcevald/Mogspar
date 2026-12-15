// Where the game master is in setting up a game in the lobby: 1 Players, 2 Cards. The game
// itself is the account's current game. Shown at the top of the dock, at the bottom of the screen.
export const SETUP_STEPS = ['Players', 'Cards']

export default function SetupSteps({ at }) {
  return (
    <div className="steps">
      <div className="steps-bar" aria-hidden="true">
        {SETUP_STEPS.map((name, i) => (
          <span key={name} className={i < at ? 'on' : ''} />
        ))}
      </div>
      <div className="steps-lbl">
        Step {at} of {SETUP_STEPS.length} · {SETUP_STEPS[at - 1]}
      </div>
    </div>
  )
}
