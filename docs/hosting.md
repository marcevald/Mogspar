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
| `/backups` (backup service) | `/srv/mogspar/backups` | The nightly backups, shipped to Google Drive by rclone |

The repo is cloned to `/srv/mogspar/app`. Every `docker compose` command below runs from there with `-f docker-compose.prod.yml`; to save typing, put `export COMPOSE_FILE=docker-compose.prod.yml` in `~/.bashrc` and drop the `-f`.

Before the move, the app ran on Marc's desktop from `D:\dev\mogspar` with nginx + certbot and ports 80/443 forwarded by the home router. That setup is the tag `desktop-hosting`; the way back is in *Rolling back to the desktop*.

On the desktop, the running nginx bind-mounts `D:\dev\mogspar\nginx\nginx.conf`, so that folder must stay on `master` (or `desktop-hosting`) until the desktop's stack is retired. Work on this branch in a separate worktree, e.g. `D:\dev\mogspar-vps`, never by switching branches in `D:\dev\mogspar`.

## The VPS

SSH (keys only), ufw (only SSH in) and Docker are already set up for Kuverter; see Kuverter's `docs/hosting.md`. Nothing changes there.

```
sudo mkdir -p /srv/mogspar/backups
sudo chown administrator:administrator /srv/mogspar /srv/mogspar/backups
git clone https://github.com/marcevald/Mogspar.git /srv/mogspar/app
cd /srv/mogspar/app
git checkout vps-cloudflare-tunnel   # until it is merged
```

The backups folder belongs to uid 1000, which is both `administrator` on the VPS and `appuser` in the container (pinned in `backend/Dockerfile.prod`), so the backup service can write it and rclone can read it.

## The `.env` file

Copy `.env.production.example` to `.env` and fill it in (`chmod 600 .env`).

- `SECRET_KEY`: copy it from the desktop's `D:\dev\mogspar\.env`, so the sign-ins on everyone's phones keep working. A new one signs everybody out, which is harmless.
- `ALLOWED_ORIGINS=https://spil.eltonevald.dk`
- `INVITE_CODE`: same as on the desktop.
- `CLOUDFLARE_TUNNEL_TOKEN`: from the next section.
- `MOGSPAR_BACKUPS=/srv/mogspar/backups`

## The Cloudflare Tunnel

Møgspar gets its own tunnel, separate from Kuverter's, so the two Compose projects stay apart.

1. Cloudflare dashboard → *Zero Trust → Networks → Tunnels → Create a tunnel*, type *Cloudflared*, name `mogspar`.
2. On *Install and run a connector*, pick Docker and copy the token at the end of the command into `.env` as `CLOUDFLARE_TUNNEL_TOKEN`. Don't run the command.
3. **Don't add the public hostname yet.** `spil.eltonevald.dk` still has a DNS record pointing at the home IP, and Cloudflare won't add the hostname while it exists. That is the cut-over step below.
4. Plain HTTP must go to HTTPS: if *SSL/TLS → Edge Certificates → Always Use HTTPS* is on for the zone, nothing to do. Otherwise add a redirect rule for hostname `spil.eltonevald.dk` (*Rules → Redirect Rules*, template *Redirect from HTTP to HTTPS*).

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

7. Leave the desktop's stack as it is (backend stopped, nginx and certbot up) for a few weeks as the way back. Its certbot will start failing to renew once the DNS no longer points home; that is harmless. Then retire it: `docker compose -f docker-compose.prod.yml down` in `D:\dev\mogspar`, and remove the port forwarding of 80/443 on the home router. Only after that may `D:\dev\mogspar` switch to this branch.

## Rolling back to the desktop

Games played on the VPS after the cut-over are not on the desktop: copy the VPS's database back first (steps 2–4 the other way) if they matter.

1. Cloudflare: remove the `spil` route from the `mogspar` tunnel, and add back the A record `spil` → the home IP.
2. On the desktop, with `D:\dev\mogspar` on `master` (or `git checkout desktop-hosting`): `docker compose -f docker-compose.prod.yml up -d`.
3. On the VPS: `docker compose -f docker-compose.prod.yml stop`.

## Start, stop, update

```
git pull && docker compose -f docker-compose.prod.yml up -d --build   # update
docker compose -f docker-compose.prod.yml logs -f backend             # follow a service's log
docker compose -f docker-compose.prod.yml stop                        # stop; `start` starts again
docker compose -f docker-compose.prod.yml down                        # remove the containers; the data volume stays
```

Never run `docker compose down -v`: `-v` deletes the database volume.

## Backups

Two layers:

1. **On the VPS.** The `backup` service runs `backend/scripts/backup_db.py` at start-up and then every 24 hours. It uses SQLite's online backup, so the copy is consistent while the app runs, checks it with `PRAGMA integrity_check`, and writes `mogspar-<UTC time>.db` to `/srv/mogspar/backups`. Backups older than `BACKUP_KEEP_DAYS` (30) are deleted; files not named `mogspar-*.db` are left alone. A backup by hand: `docker compose -f docker-compose.prod.yml restart backup`.
2. **Off the VPS.** rclone copies that folder to Google Drive every night (below). Without it, losing the VPS loses the backups too.

### Google Drive with rclone

As of 2026-12-13, Kuverter's backups never reached Drive: its `gdrive` remote was never authorized (no token, so `rclone lsf gdrive:` fails with *empty token found*), it relied on rclone's shared client id that Google is retiring, and there was no cron job. These steps set up Møgspar's and fix Kuverter's in one go.

**A Google OAuth client of your own** (once, for both apps). Its publishing status must be *In production*: in *Testing*, Google expires the refresh token after 7 days, and the backups stop silently a week later.

1. <https://console.cloud.google.com>: create a project `VPS backups`.
2. *APIs & Services → Library*: enable the **Google Drive API**.
3. *Google Auth Platform → Branding*: app name `VPS backups`, your email as support and developer contact.
4. *Audience*: user type *External*, then **Publish app** so the status is *In production*. No verification is needed for your own use; the sign-in shows *Google hasn't verified this app*, which you click through (*Advanced → Go to VPS backups*).
5. *Clients → Create client*, type **Desktop app**, name `rclone`. Keep the client id and secret.

**On the desktop**, install rclone (`winget install Rclone.Rclone`); it is only needed for the sign-in, because the VPS has no browser.

**In Google Drive**, create a folder `mogspar-backups` and copy its id from the address (`…/folders/<id>`).

**On the VPS:**

1. Møgspar's remote:

   ```
   rclone config create mogspar drive scope=drive client_id=<id> client_secret=<secret> \
     root_folder_id=<the mogspar-backups folder's id> config_is_local=false
   ```

   It prints an `rclone authorize "drive" "…"` command: run that on the desktop, sign in with your Google account in the browser that opens, and paste the result back on the VPS.

2. Kuverter's existing remote, with the new client and a real token:

   ```
   rclone config update gdrive client_id=<id> client_secret=<secret>
   rclone config reconnect gdrive:
   ```

   Answer *no* to auto config and do the same `rclone authorize` dance.

3. Check both: `rclone lsf mogspar:` (empty at first) and `rclone lsf gdrive:` (the desktop's old Kuverter backups). Then a first copy by hand:

   ```
   rclone copy /srv/mogspar/backups mogspar: -v
   rclone copy /srv/moneytracker/backups gdrive: -v
   ```

   Kuverter's `moneytracker-before-repair-2026-10-30.db` is root-only and gives one *permission denied*; `sudo chown 1654:1654` it or ignore the line.

4. In `administrator`'s crontab (`crontab -e`), after both apps' nightly backups (Kuverter's at 08:19 UTC, Møgspar's at the container's start time):

   ```
   30 9 * * * rclone copy /srv/mogspar/backups mogspar: --log-file /home/administrator/rclone-mogspar.log --log-level NOTICE
   35 9 * * * rclone copy /srv/moneytracker/backups gdrive: --log-file /home/administrator/rclone-kuverter.log --log-level NOTICE
   ```

`rclone copy` never deletes on Drive, so Drive keeps every backup even after the VPS prunes it.

**Checking it works** (do it the day after, then now and then): `rclone lsf mogspar: | tail -3` shows yesterday's file, and the log files stay empty. An error there, especially `invalid_grant`, means the token is gone: redo `rclone config reconnect <remote>:`.

### Restoring a backup

```
docker compose -f docker-compose.prod.yml stop backend
docker compose -f docker-compose.prod.yml run --rm --no-deps \
  -v /srv/mogspar/backups/<the backup>.db:/restore.db:ro \
  --entrypoint sh backend -c 'rm -f /app/data/mogspar.db-wal /app/data/mogspar.db-shm /app/data/mogspar.db-journal && cp /restore.db /app/data/mogspar.db'
docker compose -f docker-compose.prod.yml start backend
```

The `rm` matters: a `-wal` or `-journal` left over from the old database would be applied to the restored one and corrupt it.

From Drive, first `rclone copy mogspar:<the backup>.db /srv/mogspar/backups/`.
