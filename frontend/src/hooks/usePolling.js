import { useEffect, useRef } from 'react'

// Calls `poll` every `visibleMs` while the tab is visible and every `hiddenMs` while it is
// hidden, and at once when the tab comes back into view. It doesn't call it on mount: the
// page loads itself first. A new `poll` each render doesn't restart the timer.
export default function usePolling(poll, visibleMs, hiddenMs) {
  const pollRef = useRef(poll)
  pollRef.current = poll

  useEffect(() => {
    const run = () => pollRef.current()
    let id = setInterval(run, visibleMs)

    function onVisibility() {
      clearInterval(id)
      if (document.visibilityState === 'visible') {
        run()
        id = setInterval(run, visibleMs)
      } else {
        id = setInterval(run, hiddenMs)
      }
    }

    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      clearInterval(id)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [visibleMs, hiddenMs])
}
