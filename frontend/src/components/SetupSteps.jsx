// Where the game master is in setting up a game: 1 Game (NewGamePage), 2 Players and
// 3 Cards (the lobby). Shown at the top of the dock, so it sits at the bottom of the screen.
export const SETUP_STEPS = ['Game', 'Players', 'Cards']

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
