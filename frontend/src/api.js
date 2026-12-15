import { isGatewayStatus, reportReachable, reportUnreachable } from './connection'

const BASE = '/api'

// A request with no answer by then counts as no connection: Wi-Fi without internet, or a
// backend that's gone, can otherwise keep a request hanging for a minute
const TIMEOUT_MS = 10000
// While the server can't be reached, /health is tried this often (connection.js)
const RETRY_MS = 3000

// fetch, and tell connection.js whether the server answered. With no answer (no network, a
// timeout, or a 502 while the backend restarts) it throws an Error with `unreachable: true`.
// Nothing is sent again by itself: a timed-out action may still have reached the server, and
// the next poll shows whether it did.
async function send(url, init) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS)
  let res
  try {
    res = await fetch(url, { ...init, signal: controller.signal })
  } catch {
    noAnswer()
    throw Object.assign(new Error('No connection'), { unreachable: true })
  } finally {
    clearTimeout(timer)
  }
  if (isGatewayStatus(res.status)) {
    noAnswer()
    throw Object.assign(new Error('No connection'), { status: res.status, unreachable: true })
  }
  reportReachable()
  return res
}

let retryTimer = null

function noAnswer() {
  reportUnreachable()
  if (retryTimer) return
  retryTimer = setTimeout(async () => {
    retryTimer = null
    try {
      await send(`${BASE}/health`, { cache: 'no-store' }) // an answer reports reachable
    } catch {
      // still no answer: send has already scheduled the next try
    }
  }, RETRY_MS)
}

function getToken() {
  return localStorage.getItem('token')
}

async function request(method, path, body = undefined, auth = true) {
  const headers = { 'Content-Type': 'application/json' }
  if (auth) {
    const token = getToken()
    if (token) headers['Authorization'] = `Bearer ${token}`
  }

  const res = await send(`${BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Unknown error' }))
    throw Object.assign(new Error(err.detail ?? 'Request failed'), { status: res.status })
  }

  const text = await res.text()
  return text ? JSON.parse(text) : null
}

// Auth
export const api = {
  auth: {
    config: () => request('GET', '/auth/config', undefined, false),
    register: (username, email, password, invite_code = '') =>
      request('POST', '/auth/register', { username, email, password, invite_code }, false),

    login: async (username, password) => {
      const form = new URLSearchParams({ username, password })
      const res = await send(`${BASE}/auth/login`, { method: 'POST', body: form })
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: 'Login failed' }))
        throw Object.assign(new Error(err.detail ?? 'Login failed'), { status: res.status })
      }
      return res.json()
    },

    me: () => request('GET', '/auth/me'),
    verifyEmail: (token) => request('POST', '/auth/verify-email', { token }, false),
    resendVerification: () => request('POST', '/auth/resend-verification'),
    changeEmail: (email) => request('POST', '/auth/change-email', { email }),
    changeUsername: (username) => request('POST', '/auth/change-username', { username }),
    // The game the app shows (Home, New game, stats): 'mogspar' or 'pirat_bridge'
    setCurrentVariant: (variant) => request('POST', '/auth/current-variant', { variant }),
    forgotPassword: (identifier) => request('POST', '/auth/forgot-password', { identifier }, false),
    resetPassword: (token, new_password) =>
      request('POST', '/auth/reset-password', { token, new_password }, false),
  },

  games: {
    list: (variant) => request('GET', `/games${variant ? `?variant=${variant}` : ''}`),
    create: (variant) => request('POST', '/games', { variant }),
    get: (code) => request('GET', `/games/${code}`),
    join: (code) => request('POST', `/games/${code}/join`),
    start: (code) => request('POST', `/games/${code}/start`),
    reorder: (code, order) => request('POST', `/games/${code}/reorder`, { order }),
    setDealer: (code, dealer_username) => request('POST', `/games/${code}/dealer`, { dealer_username }),
    setMaxCards: (code, max_cards) => request('POST', `/games/${code}/max-cards`, { max_cards }),
    setVariant: (code, variant) => request('POST', `/games/${code}/variant`, { variant }),
    addPlayer: (code, username) => request('POST', `/games/${code}/gm-add`, { username }),
    removePlayer: (code, player_id) => request('DELETE', `/games/${code}/players/${player_id}`),
    finish: (code) => request('POST', `/games/${code}/finish`),
    abandon: (code) => request('POST', `/games/${code}/abandon`),
    resume: (code) => request('POST', `/games/${code}/resume`),
    delete: (code) => request('DELETE', `/games/${code}`),
    scoreboard: (code) => request('GET', `/games/${code}/score`),
  },

  players: {
    search: (q = '') => request('GET', `/players?q=${encodeURIComponent(q)}`),
    // The players the logged-in user has finished the most games with, most first (8 at most)
    frequent: (variant) => request('GET', `/players/frequent${variant ? `?variant=${variant}` : ''}`),
    // Every player, A–Z
    everyone: () => request('GET', '/players?limit=500'),
  },

  stats: {
    leaderboard: (variant) => request('GET', `/stats/leaderboard${variant ? `?variant=${variant}` : ''}`),
    me: (variant) => request('GET', `/stats/me${variant ? `?variant=${variant}` : ''}`),
    scoped: ({ scope, match, players, game_code, variant } = {}) => {
      const params = new URLSearchParams()
      params.set('scope', scope)
      if (match) params.set('match', match)
      if (players && players.length) params.set('players', players.join(','))
      if (game_code) params.set('game_code', game_code)
      if (variant) params.set('variant', variant)
      return request('GET', `/stats/scoped?${params.toString()}`)
    },
    lineups: ({ min_games = 2, variant } = {}) => {
      const params = new URLSearchParams()
      params.set('min_games', String(min_games))
      if (variant) params.set('variant', variant)
      return request('GET', `/stats/lineups?${params.toString()}`)
    },
  },

  admin: {
    users: () => request('GET', '/admin/users'),
    deleteUser: (id, force = false) => request('DELETE', `/admin/users/${id}${force ? '?force=true' : ''}`),
    guests: () => request('GET', '/admin/guests'),
    deleteGuest: (id, force = false) => request('DELETE', `/admin/guests/${id}${force ? '?force=true' : ''}`),
    games: (status) => request('GET', `/admin/games?status=${status}`),
    deleteGame: (code) => request('DELETE', `/admin/games/${code}`),
    activity: () => request('GET', '/admin/activity'),
  },

  rounds: {
    create: (code, cards_per_player) =>
      request('POST', `/games/${code}/rounds`, { cards_per_player }),
    get: (code, roundNumber) =>
      request('GET', `/games/${code}/rounds/${roundNumber}`),
    bid: (code, roundNumber, bid) =>
      request('POST', `/games/${code}/rounds/${roundNumber}/bid`, { bid }),
    gmBid: (code, roundNumber, username, bid) =>
      request('POST', `/games/${code}/rounds/${roundNumber}/gm-bid`, { username, bid }),
    submitResults: (code, roundNumber, results) =>
      request('POST', `/games/${code}/rounds/${roundNumber}/results`, { results }),
    getResults: (code, roundNumber) =>
      request('GET', `/games/${code}/rounds/${roundNumber}/results`),
  },
}
