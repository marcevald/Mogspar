import { useEffect, useRef } from 'react'
import { useRegisterSW } from 'virtual:pwa-register/react'

const CHECK_EVERY_MS = 60 * 60 * 1000

// Registers the service worker and offers a new version once it has downloaded. It never
// reloads by itself (that could be in the middle of entering bids): ignored, the new version
// starts the next time the app is opened from scratch.
export default function UpdateBar() {
  const registrationRef = useRef(null)
  const {
    needRefresh: [needRefresh, setNeedRefresh],
    updateServiceWorker,
  } = useRegisterSW({
    onRegisteredSW(_url, registration) {
      registrationRef.current = registration ?? null
    },
  })

  // An installed app can stay open for hours without loading a page, so look for a new
  // version every hour and whenever the app comes back into view
  useEffect(() => {
    const check = () => registrationRef.current?.update().catch(() => {})
    const id = setInterval(check, CHECK_EVERY_MS)
    const onVisible = () => { if (document.visibilityState === 'visible') check() }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      clearInterval(id)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [])

  if (!needRefresh) return null
  return (
    <div className="sysbar sysbar-upd" role="status">
      <span>New version available</span>
      <span style={{ display: 'flex', gap: 12 }}>
        <button type="button" className="txt-lnk" style={{ padding: 0, color: 'inherit' }} onClick={() => updateServiceWorker(true)}>
          Reload
        </button>
        <button type="button" className="txt-lnk" style={{ padding: 0, color: 'inherit' }} onClick={() => setNeedRefresh(false)} aria-label="Not now">
          ✕
        </button>
      </span>
    </div>
  )
}
