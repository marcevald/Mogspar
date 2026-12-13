# The backend (`backend/`)

Where things are and how a change fits in. Rules a reviewer checks are in `CODING_STANDARDS.md`; hosting is `docs/hosting.md`.

## Layout

- FastAPI + SQLAlchemy 2 (typed `Mapped[...]` models) on SQLite. `main.py` wires the app: CORS, the rate limiter, the routers, `/health`, and on start-up the start-up check (`startup_check.py`), then `Base.metadata.create_all` plus the `_MIGRATIONS` list.
- `config.py`: every setting from the environment (`Settings`, pydantic-settings). Mail settings: `RESEND_API_KEY` (empty = log only), `MAIL_FROM` (default `Møgspar <noreply@eltonevald.dk>`), `APP_BASE_URL` (the origin links in emails point at: `http://localhost:5173` in dev, `https://spil.eltonevald.dk` on the VPS). `database.py`: `engine`, `SessionLocal`, `Base`, and the `get_db` dependency. `limiter.py`: the shared slowapi `limiter`.
- `models.py`: all tables. `schemas.py`: request and response models, with `from_game` / `from_round` / `from_player` / `from_game_player` classmethods that turn ORM rows into responses. `stats.py` keeps its own response models at the top of the router.
- `routers/`: one module per area, each an `APIRouter` with its prefix. In production nginx strips `/api`, so `/api/games/X` reaches `/games/X`.
- `mail.py`: `send_email(to, subject, body)` sends one plain-text message to one address through Resend's HTTP API (`httpx`, no SDK), or with no `RESEND_API_KEY` writes it, link included, to the log as a warning. Raises `MailError` when Resend fails. Callers call it as `mail.send_email` so the tests' fake mailbox can replace it.
- `clock.py`: `now()`, the app's one clock (naive UTC, as the database keeps datetimes). Everything that stores or compares a time goes through `clock.now()`: link expiry, the Resend limit, `email_verified_at`, `password_changed_at` and a login token's `iat`. Call it as `clock.now()`, so the tests' fake clock can move it.
- `email_links.py`: one-time email links. `send_verify_link(db, user, new_email=None, requested=False)` stores a new `verify` link (48 hours) and mails `{APP_BASE_URL}/verify-email?token=…` to the current address, or with `new_email` (an email change) to that address, kept on the link; `send_reset_link(db, user)` stores a new `reset` link (1 hour) and mails `{APP_BASE_URL}/reset-password?token=…`. Both go through `_send_link`: store the link, send, then mark the User's older unused links of that purpose superseded; if the mail fails the new link is deleted and `mail.MailError` raised, so a failed send changes nothing. `requested=True` is a send the logged-in User asked for (Resend and change email): per User, at most 1 a minute and 5 an hour across all such sends (`REQUESTED_SEND_LIMITS`), else `TooManySends` (429) before sending. The limit counts the stored `requested` links by `created_at`, so it holds across the production backend's two uvicorn workers and restarts. `verify_link_out(db, user)` is whether a verify link that still works (unused, not superseded, unexpired) is out; `pending_email(db, user)` is the `new_email` of the User's live (unused, not superseded) verify link, expired or not, else None; `redeem(db, token, purpose)` marks a link used or raises `InvalidLink` with a message for the User; `other_user_with_email(db, email, user=None)` is the User other than `user` with that address (register, change email, opening a change's link, and `set_verified_email.py`).
- `scripts/`: one-off and service scripts run inside the container (`python -m scripts.<name>`): `recompute_scores.py` (re-scores stored results after a formula fix), `backup_db.py` (the nightly backup service), `set_verified_email.py USERNAME EMAIL` (sets a User's email, lowercased, and marks it a Verified email, for a User who can't receive mail; refuses an unknown username or an email another User has).

## The model

- **User**: an account (username, email, bcrypt hash). `email_verified_at` (null = not yet a Verified email; `email_verified` is the bool `/auth/me` returns). `password_changed_at` (set by a password reset; login tokens issued before it are refused, see Logging in).
- **EmailLink** (`email_links`): a one-time link mailed to a User: `purpose` (`verify` | `reset`), `token_hash` (SHA-256 of the token, never the token), `new_email` (the address for an email change, else null; an unused verify link with one is the User's `pending_email`; a reset link always goes to the current address), `requested` (the logged-in User asked for it; these count toward the send limit), `expires_at`, `used_at`, `superseded_at` (a newer link of the purpose went out), `created_at` (from `clock.now()`). Valid while unused, not superseded and unexpired; rows are kept, not deleted, since the limit counts them. **Player**: anyone at the table, registered (`user_id` set) or added by the game master by name only (`user_id` null). Bids, results and seats belong to the Player, never the User; `_find_or_create_player` links a User to their Player.
- **Game**: `code` (6 chars, `_generate_code`), `status` lobby → active → finished, or active ⇄ abandoned (paused); `game_master_id` is a User; `variant` (`mogspar` | `pirat_bridge`), `initial_dealer_seat`, `max_cards_override`.
- **GamePlayer**: a Player's `seat_index` in a Game (unique per game). Seat order is the bidding order; the first bidder of round *n* is `(initial_dealer_seat + n) % players`.
- **Round**: `round_number`, `cards_per_player`, `first_player_seat`, `status` bidding → playing → finished. One round in progress at a time.
- **Bid** and **TrickResult**: one per Player per Round. `TrickResult.score` is computed once when results are submitted and stored.

## Game rules, and where they live

| Rule | Backend (the authority) | Frontend (mirrors it for the UI) |
|---|---|---|
| Max cards per player: `max_cards_override` or `52 // players` | `create_round` refuses more | `maxCards` in `GamePage.jsx` |
| Round sequence: Møgspar max → 1 → max (the 1 twice), Pirat Bridge 1 → max → 1; `2 * max` rounds | not checked: the frontend sends `cards_per_player` | `cardsForRound`, `totalRounds` |
| Forbidden bid: the last bidder may not make the bids add up to the cards dealt (`cards − sum of others`, none if negative) | `gm_place_bid` / `place_bid` refuse it | `BiddingGMView` shows and blocks it |
| A bid can be changed until a later seat has bid | `gm_place_bid` | `BiddingGMView` |
| Tricks add up to the cards dealt, every Player exactly once | `submit_results` | `TrickEntryView` |
| Score: Møgspar hit `10 + bid`, miss `−|bid − tricks|`; Pirat Bridge hit `10 + 2·tricks`, miss `−2·|bid − tricks|` | `_calculate_score` in `routers/rounds.py` (only here) | not computed: read from the scoreboard |

## Areas and their endpoints

| Router | Endpoints |
|---|---|
| `auth.py` (`/auth`) | `GET /config` (invite code needed?), `POST /register` (5/min; also mails a verify link, and still succeeds if that fails), `POST /login` (form data, username or email, 10/min), `GET /me` (login only; includes `email_verified`, `pending_email`, the new address of an email change waiting for its link, else null, and `verify_link_sent`, whether a verify link that still works is out), `POST /resend-verification` (login only; mails a new `verify` link to the pending address if there is one, else the current one, `{sent_to}`; 429 over the send limit (`email_links.REQUESTED_SEND_LIMITS`), 502 if the mail fails), `POST /change-email` `{email}` (login only, verified or not; lowercased; 400 `This email is already used by another User` if another User has it; mails a `verify` link carrying the new address to it, `{sent_to}`, and the current address stays until it is opened; the current address itself cancels a pending change; shares Resend's limit, 429/502 as Resend), `POST /verify-email` `{token}` (public, 10/min; 400 for a bad, used or expired link; a link with a new address swaps it in as the Verified email, after checking again that no other User has it, else the same 400 as change email), `POST /forgot-password` `{identifier}` (public, 10/min; a username or email matched as login does; mails a `reset` link to an active User; the same reply whether or not one matches, and if sending fails, which is logged), `POST /reset-password` `{token, new_password}` (public, 10/min; the usual password rules; sets `password_changed_at`, marks the email verified, returns a new login token; 400 for a bad, used or expired link or a disabled User) |
| `games.py` (`/games`) | list mine, create, get; lobby (GM only, before start): `join`, `gm-add` (by name, creates the Player), remove, `reorder`, `dealer`, `max-cards`, `variant`; `start` (≥ 2 players), `abandon` / `resume`, delete |
| `rounds.py` (`/games/{code}`) | `POST rounds` (GM), `GET rounds/{n}`, `bid` (a Player's own), `gm-bid` (GM for anyone), `results` (GM, POST and GET), `GET score` (scoreboard), `POST finish` |
| `players.py` (`/players`) | search by username prefix (for `gm-add`) |
| `stats.py` (`/stats`) | `leaderboard`, `me`, `scoped` (all / a lineup of players, exact or superset / one game), `lineups`; all over finished games, optionally one `variant`. `_compute_stats_for_games` is the one place figures are made; `skill_score` is the per-round normalised score minus the round's mean, from `_round_score_bounds` |

## Conventions

- Every endpoint but `/health`, `/auth/config`, `/auth/register`, `/auth/login`, `/auth/verify-email`, `/auth/forgot-password` and `/auth/reset-password` needs a login. Two current-user dependencies in `auth.py`:
  - `get_current_user`, the default: a valid login token **and** a Verified email, else 403 `Email not verified`. Every protected endpoint uses it unless listed below.
  - `get_logged_in_user`: a valid login token only, for what an unverified User may still do: `GET /auth/me`, `POST /auth/resend-verification` and `POST /auth/change-email`. Checks on the token itself (such as the one against `password_changed_at`) belong here, so both enforce them.
- Name-only Players the GM adds have no User and no email; the Verified-email rule is only about the User making the request.
- GM-only: `if game.game_master_id != current_user.id: raise HTTPException(403, ...)`. Look-ups: `_get_game` (404) and `_get_active_game` (404, 400 if not active) in `rounds.py`.
- A broken rule is `HTTPException(400, detail="English sentence")`; the frontend shows `detail` as is. Not found is 404, not allowed 403.
- Input checks that need no database go in the schema (`field_validator`); checks against game state go in the endpoint.
- Rate limits: `@limiter.limit(...)` on the endpoint, with `request: Request` as a parameter. Tests set `TESTING=1`, which raises the limits.

## Logging in

- `POST /auth/login` takes a username or an email in its `username` field: input with "@" is matched against emails (lowercased first), anything else against usernames. Every failed login, unknown or wrong password, gets the same 401 `Incorrect username, email or password`; only a disabled User who gave the right password gets their own 400 `Account is disabled`.
- `POST /auth/forgot-password` finds the User the same way (`_find_by_identifier` in `routers/auth.py`).
- A login token (`create_access_token` in `auth.py`) carries `sub` (the username), `exp` and `iat`, the issued-at time as a float timestamp kept to the microsecond. `iat` comes from `clock.now()`, like `password_changed_at`, so the two compare on one clock (PyJWT's own future-`iat` check is off, since it uses the real clock); `exp` stays on real time, because PyJWT checks it against the real clock. `get_logged_in_user` (and so `get_current_user`) refuses a token whose `iat` is before the User's `password_changed_at` (or that has no `iat`, once a password has been reset), so a reset signs out every other device. The reset's own token is issued at exactly `password_changed_at`, so it works while a token from earlier in the same second doesn't; whole-second `iat` would get this wrong.
- That rests on two rules `POST /auth/register` enforces: a username can't contain "@" (400, in the endpoint so the frontend gets a readable `detail`), and the email is stored in lowercase (`LowercaseEmail` in `schemas.py`, used by `UserCreate`, `ChangeEmailRequest` and `set_verified_email.py`), so an email differing only in case is "already registered".
- The start-up check, `check_user_data` in `startup_check.py`, runs first in `lifespan`, before `create_all` and the migrations. If any User's email isn't lowercase or any username contains "@", it logs which rule failed and for which Users, and raises `UserDataCheckFailed`, so the app doesn't start until the data is fixed by hand. It only reads; a database without a `users` table passes. A new rule that login or register relies on, and that old rows might break, belongs there too.

## Schema changes

There is no Alembic. `create_all` makes new tables; a new column on an existing table needs a line in `_MIGRATIONS` in `main.py` (`ALTER TABLE ... ADD COLUMN ...`, with a `DEFAULT` when `NOT NULL`), because the live database already has the table. The list only grows: lines already there have run on the VPS. Renaming or dropping a column needs a plan first (SQLite), and a backup.
