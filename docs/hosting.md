# Hosting

Møgspar runs on the VPS (one.com, `85.190.126.168`, user `administrator`) at `https://spil.eltonevald.dk`, next to Kuverter. Four containers, from `docker-compose.prod.yml`:

| Service | What it does |
|---|---|
| `backend` | FastAPI on port 8000, reached only by nginx |
| `nginx` | Serves the built frontend and proxies `/api/` to the backend, plain HTTP on port 80, reached only by cloudflared |
| `cloudflared` | The Cloudflare Tunnel. It only dials out, so the VPS opens no port; Cloudflare serves HTTPS |
| `backup` | A consistent copy of the database every night into `/srv/mogspar/backups` |

No service publishes a port. Docker's published ports go around ufw, so keep it that way.

| Inside the containers | On the VPS | Holds |
|---|---|---|
| `/app/data` | Docker volume `mogspar_mogspar_db` | `mogspar.db` (SQLite) |
| `/backups` (backup service) | `/srv/mogspar/backups` | The nightly backups, kept 30 days |

The repo is cloned to `/srv/mogspar/app`. Every `docker compose` command below runs from there with `-f docker-compose.prod.yml`; to save typing, put `export COMPOSE_FILE=docker-compose.prod.yml` in `~/.bashrc` and drop the `-f`.

Before the move, the app ran on Marc's desktop from `D:\dev\mogspar` with nginx + certbot and ports 80/443 forwarded by the home router. That setup is the tag `desktop-hosting`; the way back is in *Rolling back to the desktop*.

On the desktop, the running nginx bind-mounts `D:\dev\mogspar\nginx\nginx.conf`, and that file is now the VPS's HTTP-only config. The desktop's stack no longer serves anything (DNS points at the tunnel); to start it again, check out `desktop-hosting` first (*Rolling back*).

## The VPS

SSH (keys only), ufw (only SSH in) and Docker are already set up for Kuverter; see Kuverter's `docs/hosting.md`. Nothing changes there.

```
sudo mkdir -p /srv/mogspar/backups
sudo chown administrator:administrator /srv/mogspar /srv/mogspar/backups
git clone https://github.com/marcevald/Mogspar.git /srv/mogspar/app
cd /srv/mogspar/app
```

The backups folder belongs to uid 1000, which is both `administrator` on the VPS and `appuser` in the container (pinned in `backend/Dockerfile.prod`), so the backup service can write it and `administrator` can read it.

## The `.env` file

Copy `.env.production.example` to `.env` and fill it in (`chmod 600 .env`).

- `SECRET_KEY`: copy it from the desktop's `D:\dev\mogspar\.env`, so the sign-ins on everyone's phones keep working. A new one signs everybody out, which is harmless.
- `ALLOWED_ORIGINS=https://spil.eltonevald.dk`
- `INVITE_CODE`: same as on the desktop.
- `CLOUDFLARE_TUNNEL_TOKEN`: from the next section.
- `MOGSPAR_BACKUPS=/srv/mogspar/backups`
- `RESEND_API_KEY`: from *Email (Resend)* below. Left empty, no mail is sent: the backend writes each message, link included, to its log.
- `MAIL_FROM=Møgspar <noreply@eltonevald.dk>`: the sender of every email; its domain must be verified in Resend.
- `APP_BASE_URL=https://spil.eltonevald.dk`: the links in the emails start with it. No trailing slash.

## The Cloudflare Tunnel

Møgspar gets its own tunnel, separate from Kuverter's, so the two Compose projects stay apart.

1. Cloudflare dashboard → *Zero Trust → Networks → Tunnels → Create a tunnel*, type *Cloudflared*, name `mogspar`.
2. On *Install and run a connector*, pick Docker and copy the token at the end of the command into `.env` as `CLOUDFLARE_TUNNEL_TOKEN`. Don't run the command.
3. **Don't add the public hostname yet.** `spil.eltonevald.dk` still has a DNS record pointing at the home IP, and Cloudflare won't add the hostname while it exists. That is the cut-over step below.
4. Plain HTTP must go to HTTPS: if *SSL/TLS → Edge Certificates → Always Use HTTPS* is on for the zone, nothing to do. Otherwise add a redirect rule for hostname `spil.eltonevald.dk` (*Rules → Redirect Rules*, template *Redirect from HTTP to HTTPS*).

## Email (Resend)

The backend mails two kinds of link: a verify link (after registering, or when a User asks for a new one) and a password-reset link. It sends them through Resend's HTTP API (`backend/mail.py`), so the VPS needs no mail server and opens no port.

Switching it on, once:

1. **The account.** Sign up at resend.com; the free tier is plenty for a handful of Users.
2. **The domain.** In Resend, add the domain `eltonevald.dk`. Resend then lists the DNS records it needs (for DKIM, SPF and the bounce address; MX and TXT records on names of its own, such as `resend._domainkey`). In the Cloudflare dashboard, *DNS → Records* for `eltonevald.dk`, add each one exactly as Resend gives it: type, name, value, and the priority for the MX record. They must be *DNS only* (grey cloud), not proxied. Don't change or delete any existing record. Back in Resend, start the check of the records; the domain shows as verified once Cloudflare serves them, usually within minutes.
3. **The API key.** In Resend, create an API key with sending access only (limited to `eltonevald.dk` if it offers that). Resend shows the key once: put it straight into the VPS's `.env` as `RESEND_API_KEY`, and set `MAIL_FROM` and `APP_BASE_URL` as in *The `.env` file*. The key is a secret: never in git, never in a chat.
4. **A check by hand**, before the live app depends on it. On the desktop, put the same key in `D:\dev\mogspar\.env` (keep `APP_BASE_URL=http://localhost:5173` there), start the dev stack with `docker compose up`, and register a new User at `http://localhost:5173` with your own email address. The verify mail must arrive from `MAIL_FROM` (look in spam too), and its link must open the dev app and confirm the email; *Forgot password?* on the login screen must bring a reset mail the same way. Resend's dashboard lists each email it sent and whether it was delivered. If nothing arrives, `docker compose logs backend` shows why (`Could not send the verify link …` or `Could not send the reset link …`, followed by Resend's refusal; `Mail not sent (no RESEND_API_KEY)` means the key didn't reach the backend). Afterwards empty `RESEND_API_KEY` in the desktop's `.env` again, so development never sends real mail.
5. **Going live.** Update as in *Start, stop, update*, **outside game nights**: from the first request after the update, every existing User sees *Check your email* instead of the app and can do nothing else until they have tapped *Resend the link* and opened the mail. That takes each person a minute, but not in the middle of a round. Then do it yourself on `https://spil.eltonevald.dk`: the mail's link must start with `https://spil.eltonevald.dk`, and opening it lets you in. Tell the others before the next game night.

A User who can't receive mail at their address can't open a verify link. Set their email and mark it verified by hand:

```
docker compose -f docker-compose.prod.yml exec backend python -m scripts.set_verified_email USERNAME EMAIL
```

It stores the email in lowercase, and refuses, changing nothing, an unknown username, something that isn't an email, and an email another User already has.

## Moving from the desktop

What moves is one SQLite file. The app is down from step 2 to step 6, about 15 minutes: do it when nobody is in the middle of a game.

1. On the VPS, build the images without starting anything:

   ```
   docker compose -f docker-compose.prod.yml build
   ```

2. On the desktop (PowerShell, in `D:\dev\mogspar`), stop the backend and copy the database out of the volume `mogspar_mogspar_db`.

   The desktop's database is in WAL mode, and the backend's stop does not fold `mogspar.db-wal` back into `mogspar.db`: on 2026-12-13 the `-wal` held the last game's final rounds. Copying `mogspar.db` alone loses them. So copy all three files out (read-only, the volume is not changed), then let SQLite merge them into one file, in normal (non-WAL) mode:

   ```
   docker compose -f docker-compose.prod.yml stop backend
   mkdir D:\mogspar-move
   docker run --rm -v mogspar_mogspar_db:/data:ro -v D:/mogspar-move:/out alpine sh -c 'cp -p /data/mogspar.db* /out/ && ls -la /out'
   docker run --rm -v D:/mogspar-move:/w python:3.12-slim python -I -c "import sqlite3; s=sqlite3.connect('/w/mogspar.db'); d=sqlite3.connect('/w/mogspar-moved.db'); s.backup(d); s.close(); d.execute('PRAGMA journal_mode=DELETE'); print(d.execute('PRAGMA integrity_check').fetchone()[0], d.execute('select count(*) from trick_results').fetchone()[0])"
   ```

   The last command prints `ok` and the number of trick results.

3. Copy it to the VPS and check it arrived unchanged; the two hashes must match:

   ```
   scp D:\mogspar-move\mogspar-moved.db administrator@85.190.126.168:/tmp/
   certutil -hashfile D:\mogspar-move\mogspar-moved.db SHA256   # on the desktop
   sha256sum /tmp/mogspar-moved.db                              # on the VPS
   ```

4. On the VPS, keep a copy in the backups folder and put it in place as the database before the first start:

   ```
   install -m 644 /tmp/mogspar-moved.db /srv/mogspar/backups/mogspar-moved.db
   docker compose -f docker-compose.prod.yml run --rm --no-deps \
     -v /srv/mogspar/backups/mogspar-moved.db:/moved.db:ro \
     --entrypoint cp backend /moved.db /app/data/mogspar.db
   docker compose -f docker-compose.prod.yml up -d
   docker compose -f docker-compose.prod.yml ps                 # all four Up, backend healthy
   docker compose -f docker-compose.prod.yml logs cloudflared   # "Registered tunnel connection"
   ```

5. Cut over DNS in Cloudflare:
   - *DNS → Records*: delete the record for `spil` (the A record pointing at the home IP). Leave every other record alone.
   - *Zero Trust → Networks → Tunnels → mogspar → Published application routes → Add*: subdomain `spil`, domain `eltonevald.dk`, path empty, service `HTTP`, URL `nginx:80`. Cloudflare creates the proxied DNS record itself.

6. Open `https://spil.eltonevald.dk`: sign in, check the past games and the statistics are there, and that a new game can be created. On the VPS, `docker compose -f docker-compose.prod.yml logs backup` shows the first backup, written at start-up.

7. Leave the desktop's stack as it is (backend stopped, nginx and certbot up) for a few weeks as the way back. Its certbot will start failing to renew once the DNS no longer points home; that is harmless. Then retire it: `docker compose -f docker-compose.prod.yml down` in `D:\dev\mogspar`, and remove the port forwarding of 80/443 on the home router.

## Rolling back to the desktop

Games played on the VPS after the cut-over are not on the desktop: copy the VPS's database back first (steps 2–4 the other way) if they matter.

1. Cloudflare: remove the `spil` route from the `mogspar` tunnel, and add back the A record `spil` → the home IP.
2. On the desktop, in `D:\dev\mogspar`: `git checkout desktop-hosting`, then `docker compose -f docker-compose.prod.yml up -d`. Afterwards `git checkout master` again before working on the code.
3. On the VPS: `docker compose -f docker-compose.prod.yml stop`.

## Start, stop, update

```
git pull && docker compose -f docker-compose.prod.yml up -d --build   # update
docker compose -f docker-compose.prod.yml logs -f backend             # follow a service's log
docker compose -f docker-compose.prod.yml stop                        # stop; `start` starts again
docker compose -f docker-compose.prod.yml down                        # remove the containers; the data volume stays
```

Never run `docker compose down -v`: `-v` deletes the database volume.

### If the backend won't start: the start-up check

Before it touches the database, the backend checks that the Users follow two rules login relies on: every email is in lowercase, and no username contains `@`. If any User breaks one, it refuses to start, so the update ends with the backend not healthy and the site is down. The check only reads, and it runs before the migrations, so the database is still exactly as it was. The log says which rule failed and for which usernames:

```
docker compose -f docker-compose.prod.yml logs backend | grep "Start-up check failed"
```

Fix the rows by hand, then start again:

1. Stop the backend, so it stops retrying, and take a backup:

   ```
   docker compose -f docker-compose.prod.yml stop backend
   docker compose -f docker-compose.prod.yml run --rm --no-deps --entrypoint python backup scripts/backup_db.py /app/data/mogspar.db /backups
   ```

2. Fix what the log names. The backend's image has no `sqlite3` command, so run each SQL statement with Python's:

   ```
   docker compose -f docker-compose.prod.yml run --rm --no-deps backend python -c "import sqlite3, sys; c = sqlite3.connect('/app/data/mogspar.db'); n = c.execute(sys.argv[1]).rowcount; c.commit(); print(n, 'rows changed')" "THE SQL"
   ```

   - *emails must be lowercase*: `UPDATE users SET email = lower(email) WHERE email != lower(email)`. If two Users have the same address in different case, it fails on the unique email and changes nothing: decide whose address it is, and give the other User theirs with `scripts.set_verified_email` (above, with `run --rm --no-deps` instead of `exec`, since the backend isn't running), then run the `UPDATE` again.
   - *usernames must not contain "@"*: give each named User a new username, 3–50 characters without `@`, that nobody else has: `UPDATE users SET username = 'new' WHERE username = 'old'`. Tell them; they have to sign in again, with the new username or their email.

3. `docker compose -f docker-compose.prod.yml up -d`; the backend comes up healthy.

If it can't be fixed right away, the previous version starts on the unchanged database: `git checkout` the commit before the update, `docker compose -f docker-compose.prod.yml up -d --build`, and `git checkout master` again once the rows are fixed.

## Backups

Two layers:

1. **On the VPS.** The `backup` service runs `backend/scripts/backup_db.py` at start-up and then every 24 hours. It uses SQLite's online backup, so the copy is consistent while the app runs, checks it with `PRAGMA integrity_check`, and writes `mogspar-<UTC time>.db` to `/srv/mogspar/backups`. Backups older than `BACKUP_KEEP_DAYS` (30) are deleted; files not named `mogspar-*.db` are left alone. A backup by hand: `docker compose -f docker-compose.prod.yml restart backup`.
2. **Off the VPS.** one.com's own daily backup of the whole VPS. It copies the disk, `/srv/mogspar/backups` included, so it holds consistent database copies even if its snapshot of the live database file itself catches a write half-done. Restore from it in one.com's control panel, then restore the newest `mogspar-*.db` as below.

### Restoring a backup

```
docker compose -f docker-compose.prod.yml stop backend
docker compose -f docker-compose.prod.yml run --rm --no-deps \
  -v /srv/mogspar/backups/<the backup>.db:/restore.db:ro \
  --entrypoint sh backend -c 'rm -f /app/data/mogspar.db-wal /app/data/mogspar.db-shm /app/data/mogspar.db-journal && cp /restore.db /app/data/mogspar.db'
docker compose -f docker-compose.prod.yml start backend
```

The `rm` matters: a `-wal` or `-journal` left over from the old database would be applied to the restored one and corrupt it.

