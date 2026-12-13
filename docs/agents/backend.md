# The backend (`backend/`)

Where things are and how a change fits in. Rules a reviewer checks are in `CODING_STANDARDS.md`; hosting is `docs/hosting.md`.

## Layout

- FastAPI + SQLAlchemy 2 (typed `Mapped[...]` models) on SQLite. `main.py` wires the app: CORS, the rate limiter, the routers, `/health`, and on start-up the start-up check (`startup_check.py`), then `Base.metadata.create_all` plus the `_MIGRATIONS` list.
- `config.py`: every setting from the environment (`Settings`, pydantic-settings). Mail settings: `RESEND_API_KEY` (empty = log only), `MAIL_FROM` (default `Møgspar <noreply@eltonevald.dk>`), `APP_BASE_URL` (the origin links in emails point at: `http://localhost:5173` in dev, `https://spil.eltonevald.dk` on the VPS). `database.py`: `engine`, `SessionLocal`, `Base`, and the `get_db` dependency. `limiter.py`: the shared slowapi `limiter`.
- `models.py`: all tables. `schemas.py`: request and response models, with `from_game` / `from_round` / `from_player` / `from_game_player` classmethods that turn ORM rows into responses. `stats.py` keeps its own response models at the top of the router.
- `routers/`: one module per area, each an `APIRouter` with its prefix. In production nginx strips `/api`, so `/api/games/X` reaches `/games/X`.
- `mail.py`: `send_email(to, subject, body)` sends one plain-text message to one address through Resend's HTTP API (`httpx`, no SDK), or with no `RESEND_API_KEY` writes it, link included, to the log as a warning. Raises `MailError` when Resend fails. Callers call it as `mail.send_email` so the tests' fake mailbox can replace it.
- `email_links.py`: one-time email links. `send_verify_link(db, user)` stores a new `verify` link (48 hours) and mails `{APP_BASE_URL}/verify-email?token=…`; `use(db, token, purpose)` marks a link used or raises `InvalidLink` with a message for the User. `with requested_send(user):` wraps a send the User asked for (Resend; the change-email link should use it too): per User, at most 1 a minute and 5 an hour across all such sends, else `TooManySends` (429) before sending; only a send that succeeds counts. It is kept in memory, like slowapi's limits. `now()` is the clock links and that limit are checked against (the fake mailbox moves it).
- `scripts/`: one-off and service scripts run inside the container (`python -m scripts.<name>`): `recompute_scores.py` (re-scores stored results after a formula fix), `backup_db.py` (the nightly backup service).

## The model

- **User**: an account (username, email, bcrypt hash). `email_verified_at` (null = not yet a Verified email; `email_verified` is the bool `/auth/me` returns).
- **EmailLink** (`email_links`): a one-time link mailed to a User: `purpose` (`verify` | `reset`), `token_hash` (SHA-256 of the token, never the token), `new_email` (the address for an email change, else null), `expires_at`, `used_at`, `created_at`. Valid while unused and unexpired; a new link of a purpose deletes the User's older unused ones of that purpose. **Player**: anyone at the table, registered (`user_id` set) or added by the game master by name only (`user_id` null). Bids, results and seats belong to the Player, never the User; `_find_or_create_player` links a User to their Player.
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
| `auth.py` (`/auth`) | `GET /config` (invite code needed?), `POST /register` (5/min; also mails a verify link, and still succeeds if that fails), `POST /login` (form data, username or email, 10/min), `GET /me` (login only), `POST /resend-verification` (login only; mails a new `verify` link to the current address, `{sent_to}`; 429 over `requested_send`'s limit, 502 if the mail fails), `POST /verify-email` `{token}` (public, 10/min; 400 for a bad, used or expired link) |
| `games.py` (`/games`) | list mine, create, get; lobby (GM only, before start): `join`, `gm-add` (by name, creates the Player), remove, `reorder`, `dealer`, `max-cards`, `variant`; `start` (≥ 2 players), `abandon` / `resume`, delete |
| `rounds.py` (`/games/{code}`) | `POST rounds` (GM), `GET rounds/{n}`, `bid` (a Player's own), `gm-bid` (GM for anyone), `results` (GM, POST and GET), `GET score` (scoreboard), `POST finish` |
| `players.py` (`/players`) | search by username prefix (for `gm-add`) |
| `stats.py` (`/stats`) | `leaderboard`, `me`, `scoped` (all / a lineup of players, exact or superset / one game), `lineups`; all over finished games, optionally one `variant`. `_compute_stats_for_games` is the one place figures are made; `skill_score` is the per-round normalised score minus the round's mean, from `_round_score_bounds` |

## Conventions

- Every endpoint but `/health`, `/auth/config`, `/auth/register`, `/auth/login` and `/auth/verify-email` needs a login. Two current-user dependencies in `auth.py`:
  - `get_current_user`, the default: a valid login token **and** a Verified email, else 403 `Email not verified`. Every protected endpoint uses it unless listed below.
  - `get_logged_in_user`: a valid login token only, for what an unverified User may still do: `GET /auth/me` and `POST /auth/resend-verification` (and changing the email, when that comes). Checks on the token itself belong here, so both enforce them.
- Name-only Players the GM adds have no User and no email; the Verified-email rule is only about the User making the request.
- GM-only: `if game.game_master_id != current_user.id: raise HTTPException(403, ...)`. Look-ups: `_get_game` (404) and `_get_active_game` (404, 400 if not active) in `rounds.py`.
- A broken rule is `HTTPException(400, detail="English sentence")`; the frontend shows `detail` as is. Not found is 404, not allowed 403.
- Input checks that need no database go in the schema (`field_validator`); checks against game state go in the endpoint.
- Rate limits: `@limiter.limit(...)` on the endpoint, with `request: Request` as a parameter. Tests set `TESTING=1`, which raises the limits.

## Logging in

- `POST /auth/login` takes a username or an email in its `username` field: input with "@" is matched against emails (lowercased first), anything else against usernames. Every failed login, unknown or wrong password, gets the same 401 `Incorrect username, email or password`.
- That rests on two rules `POST /auth/register` enforces: a username can't contain "@" (400, in the endpoint so the frontend gets a readable `detail`), and the email is stored in lowercase (`UserCreate`), so an email differing only in case is "already registered".
- The start-up check, `check_user_data` in `startup_check.py`, runs first in `lifespan`, before `create_all` and the migrations. If any User's email isn't lowercase or any username contains "@", it logs which rule failed and for which Users, and raises `UserDataCheckFailed`, so the app doesn't start until the data is fixed by hand. It only reads; a database without a `users` table passes. A new rule that login or register relies on, and that old rows might break, belongs there too.

## Schema changes

There is no Alembic. `create_all` makes new tables; a new column on an existing table needs a line in `_MIGRATIONS` in `main.py` (`ALTER TABLE ... ADD COLUMN ...`, with a `DEFAULT` when `NOT NULL`), because the live database already has the table. The list only grows: lines already there have run on the VPS. Renaming or dropping a column needs a plan first (SQLite), and a backup.
