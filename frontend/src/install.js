import { useSyncExternalStore } from 'react'

// Installing the app. Chrome on Android offers its own install prompt through
// `beforeinstallprompt`, which fires once, early, so it is caught here when the app loads
// (main.jsx imports this file) and kept until the Home page's install card uses it.
// Safari on iPhone has no prompt: the card shows the steps instead.

let deferredPrompt = null
const listeners = new Set()
const notify = () => listeners.forEach(fn => fn())

if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', e => {
    e.preventDefault() // our card, not Chrome's mini bar
    deferredPrompt = e
    notify()
  })
  window.addEventListener('appinstalled', () => {
    deferredPrompt = null
    notify()
  })
}

function subscribe(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

export function useCanPromptInstall() {
  return useSyncExternalStore(subscribe, () => deferredPrompt !== null)
}

export async function promptInstall() {
  const e = deferredPrompt
  if (!e) return
  deferredPrompt = null
  notify()
  await e.prompt()
}

// Already running from the home screen
export function isInstalled() {
  return window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true
}

// iPhone or iPad (an iPad reports itself as a Mac, but has a touch screen)
export function isIOS() {
  const ua = window.navigator.userAgent
  return /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && window.navigator.maxTouchPoints > 1)
}
