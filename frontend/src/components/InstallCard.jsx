import { useState } from 'react'
import { useCanPromptInstall, promptInstall, isInstalled, isIOS } from '../install'

const DISMISSED_KEY = 'installCardDismissed'

// On the Home page only: how to put Møgspar on the home screen. Gone once installed, or for
// good on this device once dismissed.
export default function InstallCard() {
  const canPrompt = useCanPromptInstall()
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(DISMISSED_KEY) === '1')

  if (dismissed || isInstalled()) return null
  const ios = isIOS()
  if (!canPrompt && !ios) return null

  function dismiss() {
    localStorage.setItem(DISMISSED_KEY, '1')
    setDismissed(true)
  }

  return (
    <div className="card" style={{ marginBottom: 14 }}>
      <div style={{ fontWeight: 500, marginBottom: 4 }}>Install Møgspar</div>
      {canPrompt ? (
        <>
          <p className="txt-s" style={{ marginBottom: 10 }}>
            Put it on your home screen and it opens full screen, like an app.
          </p>
          <div className="row">
            <button type="button" className="btnp" style={{ flex: 1 }} onClick={promptInstall}>Install</button>
            <button type="button" className="btns" style={{ flex: 1 }} onClick={dismiss}>Not now</button>
          </div>
        </>
      ) : (
        <>
          <p className="txt-s" style={{ marginBottom: 10 }}>
            In Safari, tap <strong>Share</strong> (the square with an arrow), then <strong>Add to Home Screen</strong>.
            You log in once more in the installed app.
          </p>
          <button type="button" className="btns" style={{ width: '100%' }} onClick={dismiss}>Got it</button>
        </>
      )}
    </div>
  )
}
