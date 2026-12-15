# Tests (`backend/tests/`)

Backend tests only; the frontend has none. Run them all, inside Docker, with `docker compose run --rm backend pytest -v` (about 2½ minutes). Write the test first.

## The seam

- Tests go through the HTTP API with FastAPI's `TestClient` (the `client` fixture), not by calling router functions or touching the ORM. The exception is code that isn't an endpoint, such as `scripts/backup_db.py` (`test_backup.py`), `scripts/set_verified_email.py` (`test_set_verified_email.py`, which calls `main` and checks the result through the API) and the start-up check (`test_startup_check.py`, which puts rules-breaking Users straight into the test database). Two more reach past the API on purpose: `disable_user` (no endpoint disables a User; it is done by hand in the database) and `test_verify_email.py::test_only_a_hash_of_the_token_is_stored` (reads `email_links`, since what is stored isn't observable through the API).
- `conftest.py` sets the environment before the app is imported: a SQLite file `test_mogspar.db`, a test `SECRET_KEY`, `INVITE_CODE=invite`, `TESTING=1` (raises the auth rate limits), an empty `RESEND_API_KEY` and `APP_BASE_URL=https://mogspar.test`. The autouse `clean_db` fixture wipes every table after each test; a test file that doesn't use the app's database overrides it with a no-op fixture of the same name.

## The fake mailbox (`conftest.py`)

The autouse `mailbox` fixture replaces `mail.send_email` with a `FakeMailbox` that keeps every message; ask for `mailbox` by name to read it. Use a link the way a person clicks it: take the token out of the mail and call the API with it.

- `mailbox.messages`, `mailbox.sent_to(address)`, `mailbox.latest(to=None)` → a `SentMail` (`to`, `subject`, `body`, `link`, `token`).
- `mailbox.latest_link(to=None)`, `mailbox.latest_token(to=None)`.
- `mailbox.fail_sending()`: every send raises `mail.MailError`, as a Resend outage would.
- The Resend limit is kept in the database, so the table wipe between tests resets it; it is tested as it runs in production, with `clock.advance` instead of waiting, and does not depend on `TESTING`. `test_verify_email.py`'s `resend_in_another_worker` asks for a link from a separate Python process on the test database, as production's second worker would.

## The fake clock (`conftest.py`)

The autouse `clock` fixture replaces `clock.now`, the app's one clock, with real time plus an offset. Ask for `clock` by name and call `clock.advance(hours=49)` to make a link expire, or a limit's window pass, without sleeping. Login tokens' `iat` and `password_changed_at` move with it.

## Helpers (`conftest.py`)

- `register(client, **fields)` → the response of registering alice (`ALICE`, password `PASSWORD`), with `fields` overriding any of it, e.g. `register(client, username="bob", email="bob@example.com")`. Her email is not verified.
- `login(client, username="alice", password=PASSWORD)` → the response (a username or an email); `login_header(...)` → the `Authorization` header dict; `bearer(token)` → the header dict for a token; `me(client, headers)` → `/auth/me`'s body.
- `verify(client, token)`: opens a verify link, as `/verify-email` does.
- `disable_user(username)`: disables a User in the database (see The seam).
- `register_and_login(client, username, email)` → an `Authorization` header dict for a User whose email is verified through the fake mailbox (every protected endpoint but `/auth/me` and resend refuses an unverified User). A test that needs an unverified User registers with its own `POST /auth/register` instead.
- `make_active_game(client, "alice", "bob", ...)` → `(code, [headers])`: the first user creates the game as game master, the others join, and it is started.
- `bid_round(client, code, n, alice_h, bob_h, alice_bid, bob_bid)`: both Players bid in round *n*.
- Add new shared set-ups here rather than copying request sequences between files.

## Where a test goes

One file per area: `test_auth.py`, `test_games.py` (create, join, list), `test_lobby.py` (GM lobby actions), `test_bidding.py` (rounds, bids, the forbidden bid), `test_scoring.py` (results and scores, both variants), `test_stats.py`, `test_players.py`, `test_health.py`, `test_backup.py`, `test_set_verified_email.py`, `test_startup_check.py`, `test_verify_email.py` (verify links, the block on unverified Users, resend and its limit), `test_change_email.py` (changing the email, the pending address, the address taken by another User), `test_change_username.py` (renaming a User and their Player, the new token, names already taken), `test_current_variant.py` (the account's current game, the game list's `variant` filter, the GM following a lobby switch), `test_password_reset.py` (forgot password, reset links, tokens issued before a reset), `test_mail.py` (the mail module on its own), `test_admin.py` (the admin page's API and `scripts/set_admin.py`, which its `make_admin` helper calls to make a User admin), `test_admin_activity.py` (the Activity tab's logins and mails, and their log lines), `test_admin_view_games.py` (admins reading games they have no seat in).

## Checking by hand

`docker compose up` serves the dev app at http://localhost:5173 (hot reload), the API at http://localhost:8000 and its docs at `/docs`. On Marc's desktop its database is the volume `mogspar_mogspar_db`, the old production database from before the move to the VPS: real games, but no longer live. The dev and prod Compose files share container names, so stop the old production stack's containers before `docker compose up` there (`docs/hosting.md`).
