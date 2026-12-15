# Splitting Møgspar and Pirat Bridge — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each account has a current game (Møgspar or Pirat Bridge); Home, New game and Statistics show only that game.

**Architecture:** A nullable `users.current_variant` column, set through `POST /auth/current-variant` and
returned by `/auth/me`. `GET /games` gains the same optional `variant` filter stats already have.
The frontend reads `user.current_variant` from `AuthContext` and passes it to every list and stats call.

**Tech Stack:** FastAPI + SQLAlchemy (SQLite), React + Vite.

**Spec:** `docs/superpowers/specs/2026-12-15-game-split-design.md`

## Global Constraints

- Game type values: `mogspar`, `pirat_bridge` (`models.GameVariant`); names shown: "Møgspar", "Pirat Bridge".
- `current_variant` `NULL` = not picked yet → the picker shows.
- Admin page unchanged; `/game/CODE` addresses unchanged.
- Tests: `docker compose run --rm backend pytest -v`.

## Review Focus

- A user with `current_variant` NULL who opens a shared `/game/CODE` link first: the game opens; their current game becomes that game's type (they are seated) without showing the picker in between.
- An admin opening a game they have no seat in: their current game does not change.
- The GM switching a lobby game's type: their current game follows, and no "Switched to…" notice shows.
- `GET /games` without `variant`: unchanged (all games), so an installed app on the old version keeps working until it reloads.
- Switching on Home while the 10-second poll is in flight: the list ends on the new game's games (ignore a stale response).

---

### Task 1: Server — current game on the account

**Files:**
- Modify: `backend/models.py` (User), `backend/main.py` (`_MIGRATIONS`), `backend/schemas.py`, `backend/routers/auth.py`, `backend/routers/games.py`
- Test: `backend/tests/test_current_variant.py`

**Interfaces:**
- Produces: `User.current_variant: GameVariant | None`; `UserResponse.current_variant: GameVariant | None = None`;
  `SetCurrentVariantRequest(variant: GameVariant)`; `POST /auth/current-variant` → `UserResponse`
  (`get_current_user`); `GET /games?variant=` (optional); `POST /games/{code}/variant` also sets the GM's
  `current_variant` to the new type.

- [ ] **Step 1: Write the failing tests** in `test_current_variant.py`:
  - `test_a_new_user_has_no_current_game`: `me(...)["current_variant"] is None`.
  - `test_setting_the_current_game`: post `{"variant": "pirat_bridge"}` → 200, body and `/auth/me` say `pirat_bridge`.
  - `test_an_unknown_game_type_is_refused`: `{"variant": "chess"}` → 422.
  - `test_needs_a_login`: no header → 401.
  - `test_the_game_list_filters_by_type`: one game of each type; `/games?variant=mogspar` returns only the Møgspar code; `/games` returns both.
  - `test_switching_a_lobby_game_moves_the_gm_too`: GM creates a Møgspar game, posts `/games/{code}/variant` `pirat_bridge` → GM's `current_variant == "pirat_bridge"`.
- [ ] **Step 2: Run** `docker compose run --rm backend pytest tests/test_current_variant.py -v` — expect failures.
- [ ] **Step 3: Implement.** Column `current_variant: Mapped[GameVariant | None] = mapped_column(Enum(GameVariant), nullable=True)`; migration `"ALTER TABLE users ADD COLUMN current_variant VARCHAR(12)"`; the endpoint; the `variant: GameVariant | None = None` query on `list_games`; one line in `set_variant`.
- [ ] **Step 4: Run** the whole suite — all pass.
- [ ] **Step 5: Commit.**

### Task 2: Frontend — picker, Home, New game, Stats, game page

**Files:**
- Create: `frontend/src/components/GameChoice.jsx` (`VARIANT_NAMES`, `otherVariant(v)`, `GameChoiceCards({ onChoose, busy })`, moved from `NewGamePage.jsx`)
- Create: `frontend/src/pages/PickGamePage.jsx` (header "Which game do you play?", sub "Your games and statistics follow the game you pick. You can switch any time.", the cards; choosing calls `api.auth.setCurrentVariant` then `refreshUser`)
- Delete: `frontend/src/pages/NewGamePage.jsx`, its `/new` route in `App.jsx`
- Modify: `frontend/src/api.js` (`auth.setCurrentVariant(variant)`, `games.list(variant)`), `frontend/src/pages/HomePage.jsx`, `frontend/src/components/StatsView.jsx`, `frontend/src/pages/GamePage.jsx`

**Interfaces:**
- Consumes: Task 1's endpoint and `user.current_variant`.
- Produces: `sessionStorage['switchedTo']` = the type the app switched to on opening a game; Home shows and clears it.

- [ ] **Step 1: Home.** `HomePage` renders `PickGamePage` while `user.current_variant` is null. Header: "♠ {name}" and a "Switch to {other}" link button (sets the current game, `refreshUser`, clears the notice). `api.games.list(variant)`, reloaded when the variant changes, stale responses dropped. Rows lose the type label. Dock button "New {name} game" creates with `api.games.create(variant)` and opens the lobby; an error shows as `dock-hint bad`. Notice: info line "Switched to {name}, the game you just opened." with a dismiss button, shown when `sessionStorage.switchedTo === variant`.
- [ ] **Step 2: Stats.** `StatsView({ variant })`: the variant tabs go; a `txt-s` line "Only {name} games count here."; children get `variant`.
- [ ] **Step 3: Game page.** Once per loaded code (a ref): if `user` has a seat (`game.players` has their username) and `game.variant !== user.current_variant`, set the current game, `sessionStorage.switchedTo = game.variant`, `refreshUser`. Admins without a seat: nothing. The lobby's switch calls `refreshUser()` after `setVariant` (Task 1 moved the GM server-side), so no notice.
- [ ] **Step 4: Check** the prod build (`docker compose -f docker-compose.prod.yml build nginx`) and click through in the dev app: picker, switch, new game, stats, join a game of the other type, lobby switch, admin opening a game.
- [ ] **Step 5: Update** `docs/agents/backend.md`, `frontend.md`, `testing.md`; commit.
