import { useSyncExternalStore } from 'react'

// Whether the server can be reached, as the last request through api.js found out. While it
// can't, api.js tries /api/health every few seconds, so the "No connection" banner clears even
// on a page that doesn't poll. Nothing is queued for later: a request that fails has failed.

let unreachable = false
const listeners = new Set()

function set(value) {
  if (value === unreachable) return
  unreachable = value
  listeners.forEach(fn => fn())
}

// No answer from our server: nginx or Cloudflare answered for it because the backend is
// restarting (502–504) or the tunnel is down (Cloudflare's 52x)
export function isGatewayStatus(status) {
  return (status >= 502 && status <= 504) || (status >= 520 && status <= 530)
}

export function reportReachable() { set(false) }
export function reportUnreachable() { set(true) }
export function isUnreachable() { return unreachable }

function subscribe(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

export function useUnreachable() {
  return useSyncExternalStore(subscribe, isUnreachable)
}
