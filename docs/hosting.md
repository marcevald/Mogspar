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

The backups folder belongs to uid 1000, which is both `administrator` on the VPS and `appuser` in the container (pinned in `backend/Dockerfile.prod`), so the backup service can write it and `administrator` can read it.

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

