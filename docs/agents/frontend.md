# The frontend (`frontend/`)

Where things are and how a change fits in. Rules a reviewer checks are in `CODING_STANDARDS.md`; the approved look of every screen is `docs/mogspar-mockups.html`.

## Layout

- React 18 + Vite + react-router 6, plain JavaScript (`.jsx`), no state library. In dev, Vite proxies `/api` to the backend container (`vite.config.js`); in production nginx serves the build and proxies `/api`.
- `src/App.jsx`: `/login` (`AuthPage`), `/` (`HomePage`), `/game/:code` (`GamePage`), `/admin` (`AdminPage`: a Users tab, every User with last seen, games played and current games, and Delete, which asks again to force when the User is in a game now; and a Games tab with an Active / Finished selector, each game's players, start, last activity and finish times, and Delete; it sends a non-admin home, and the profile tab shows its button only to admins), behind `RequireAuth` / `RedirectIfAuthed`. `RequireAuth` shows `CheckEmailPage` instead of the page while `/auth/me`'s `email_verified` is false (decided from that field, never from the server's 403 `Email not verified`): the "check your email" screen with the address the link went to (or, while `verify_link_sent` is false, as for a User from before verification existed, "Verify your email" and a "Send me the link" button instead), a Resend button (`api.auth.resendVerification`, shows the 429/502 `detail` as is), "Wrong address? Correct it" (`ChangeEmailForm`) and Log out. The address shown is `pending_email` if set, else `email`. It re-reads `/auth/me` (`refreshUser`) with `usePolling` every 5 s while visible and when the tab comes back into view, so it goes away by itself once the link is opened. And the public `/verify-email` (`VerifyEmailPage`), reachable logged in or not, which posts the link's token once and shows "Email confirmed" (the spec's wording) or the error; and the public `/reset-password` (`ResetPasswordPage`), which takes a new password for the link's token and logs the User in with the token the reset returns; when the link doesn't work, "Get a new link" goes to the public `/forgot-password` (`ForgotPasswordPage`: a username or email → `api.auth.forgotPassword`), which a logged-in User can reach too. `useWakeLock` keeps the phone's screen on while signed in.
- `src/api.js`: the only place that calls `fetch`. `api.auth`, `api.games`, `api.rounds`, `api.players`, `api.stats`, `api.admin` mirror the backend's routers; a new endpoint gets a method here. Errors are thrown as `Error(detail)` with `.status`.
- `src/context/AuthContext.jsx`: `useAuth()` gives `{ user, loading, login, loginWithToken, logout, refreshUser }` (`loginWithToken` for a token from elsewhere than `/auth/login`, like a password reset; `refreshUser` re-reads `/auth/me`). The JWT is in `localStorage` under `token`.
- `src/pages/`: `AuthPage` (login / register tabs, invite code from `/auth/config`; "Forgot password?" under the login form links to `/forgot-password`), `HomePage` (my games, join by code, the stats tab, and the profile tab: the email with a "Change" link that opens `ChangeEmailForm`, and the pending address while it waits for its link; its `usePolling` refresh also re-reads `/auth/me` while there is one), `GamePage` (everything inside a game), `CheckEmailPage` (above).
- `src/components/`: `ChangeEmailForm` (a new email → `api.auth.changeEmail`, then `refreshUser`; used by `CheckEmailPage` and `HomePage`), `PageHeader` (the ♠ Møgspar heading of the screens outside the app, with an optional tagline), `StepperRow` (the seat row with a +/− stepper, shared by bidding and trick entry), `StatsView` (leaderboard, personal and scoped stats), `Spinner`.

## GamePage

- One file, one section per view: `LobbyView`, `RoundTab` → `StartRoundView` / `BiddingGMView` / `BiddingPlayerView` / `TrickEntryView` / `PlayingPlayerView` / `FinishGameView`, then `GameOverView`, `AbandonedView`, `ScoresTab`, `GameInfoTab`. The bottom nav switches Round / Scores / Game.
- `refresh()` loads the game, the scoreboard and the active round (the one after the last finished round); every view calls `refresh` after a change instead of updating state itself.
- The game master sees the GM views (`isGM = game.game_master_id === user.id`); everyone else sees read-only views of the same state.
- The rule helpers at the top (`maxCards`, `cardsForRound`, `totalRounds`, `biddingOrder`) mirror the backend; the backend is the authority (`docs/agents/backend.md`, Game rules).

## Live updates

There are no WebSockets: pages poll. `GamePage` refreshes every 2.5 s while visible and every 30 s while hidden; `HomePage` every 10 s / 60 s, `CheckEmailPage` every 5 s / 60 s; the last two through `hooks/usePolling.js` (`usePolling(poll, visibleMs, hiddenMs)`: polls on that schedule and at once when the tab comes back into view, not on mount). A new live view joins the existing `refresh`, not a second timer.

## Styling

- Mobile first. Components use the short class names in `src/index.css` (`screen`, `cont`, `card`, `btns`, `bdg`, `alt altw` / `alto` / `alti` for alerts, `brow`, `bnav`, …), which follow the mockup, plus a little inline `style` for one-off spacing. Tailwind is loaded but hardly used.
- Colours are the CSS variables at the top of `index.css` (`--accent` teal, `--amber` for GM and warnings, `--red-text` for errors), redefined for `prefers-color-scheme: dark`. Fonts: Lora for display and numbers (`font-display`), DM Sans for text.
- UI text is English.
