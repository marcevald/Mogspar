# Splitting Møgspar and Pirat Bridge — design

## Why

Møgspar and Pirat Bridge are mixed together on Home and in Statistics today: one list of games
with a small type label, and an All / Møgspar / Pirat Bridge toggle in Statistics. Groups mostly
stick to one game, so the other game is noise. The user picks a game, and from then on the app is
about that game only.

## Goals

- A front picker: Møgspar or Pirat Bridge.
- The choice is stored on the account, so every device the user signs in on opens their game.
- Home (active games, past games), New game and Statistics show only the chosen game.
- A switch in the header goes to the other game and stores the new choice.

## Non-goals

- Two separate sites, apps or accounts. Accounts, profile and the player list (guests) stay shared.
- Changing the web addresses. `/game/CODE` stays as it is.
- Admin. It keeps showing both games.

## Approaches considered

1. **Choice stored per device (browser storage).** No server change, but every new device or
   cleared browser asks again.
2. **Choice stored on the account (picked).** A new account setting and a small server change.
   Every device opens the user's game.
3. **Game in the web address** (`/mogspar/…`, `/pirat-bridge/…`). Lets you bookmark or install each
   game on its own, but every address changes and installed apps would break. Too much upheaval.

The user picked 2.

## Design

### Server

- `users.current_variant`: a nullable game type column, added to `_MIGRATIONS` in `main.py`. `NULL`
  means "not picked yet". Existing users start as `NULL` and see the picker once.
- `UserResponse` (`/auth/me`) gains `current_variant`.
- `POST /auth/current-variant` `{variant}` sets it (`get_current_user`) and returns the user.
  Unknown values give 422.
- The game lists that Home uses (`GET /games`) get the same optional `variant` filter that stats
  and `/players/frequent` already have. Without it they return what they return today.

### Screens

- **Picker.** Shown after login whenever `current_variant` is `NULL`. It reuses the two cards from
  the New game page (name, round shape, scoring). Choosing one stores it and opens Home.
- **Header switch.** Home's header shows the current game's name with a "Switch to {other}" control,
  which stores the new choice.
- **Home.** Active and past games are only of the current game. The type label on each row goes
  away, since it's always the same.
- **New game.** The "Which game are you playing?" step goes away: the dock's button reads
  "New {game} game" (e.g. "New Møgspar game"), creates a game of the current type and opens the lobby.
- **Switched notice.** When the app switches you because you opened a game of the other type, Home
  shows a dismissible info line: "Switched to {game}, the game you just opened."
- **Statistics.** The All / Møgspar / Pirat Bridge toggle goes away. Every stats call passes the
  current game.
- **Profile.** Unchanged.

### Edge cases

- **Opening a game of the other type** (a shared link, a join by code, a game an admin opens):
  the game opens as usual. A player in that game (not an admin who has no seat in it) also has
  `current_variant` switched to that game's type, so Home matches the game they were just in.
  The game page does this with `POST /auth/current-variant`; reading a game stays free of side effects.
  *(My call: going back to Home and not finding the game you just played would be confusing.)*
- **The lobby's "Switch to …" link** stays for a game in the lobby: it's how a GM fixes a wrong
  pick. If the GM switches the game, their `current_variant` follows. *(My call.)*
- **"You often play with"** already uses the game's type; no change.

## Left to the builder

- Exact wording and layout of the header switch and the picker, following `docs/mogspar-mockups.html`
  and the existing styles.
- Tests: the new endpoint, the migration default, the `/games` filter, and the switch on joining
  or opening a game of the other type. Run with `docker compose run --rm backend pytest -v`.
- Update `docs/agents/backend.md` and `frontend.md`.
