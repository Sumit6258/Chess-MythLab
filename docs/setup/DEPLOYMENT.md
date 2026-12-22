# Deployment

Copyright © 2026 Sumit Suman. All rights reserved.

How the public site at <https://chess.sumitsuman.com> is deployed, secured, backed up, restored and upgraded. The architecture and its security controls are in [PUBLIC_MODE.md](../architecture/PUBLIC_MODE.md).

The public site today is a **static site on Cloudflare Pages (free tier)** with no backend; the next section covers it. Sections 1 to 15 describe a server-backed public lab, which is not approved.

## Public static site on Cloudflare Pages

The site is built in static mode: the analysis board checks moves, FEN and PGN in the browser with chess.js, and Explore data and Experiments read published JSON files under `/research/`. It sends no request to any API, so no API hostname, server, Worker, Function or storage bucket is involved, and the free tier covers it.

### Why the old build failed

The Pages build had no `VITE_API_BASE`, so the frontend called relative paths such as `/api/session` on `chess.sumitsuman.com` itself. Pages has no such files and, with no `404.html` in the build, answers every unknown path with `index.html` and status 200. The frontend received the site's own HTML instead of JSON and showed "The API address returned a web page instead of data." Static mode removes those calls entirely: a request to the API is refused in the browser before any network traffic.

### Build modes

| Mode | When | API requests |
|---|---|---|
| `local` | `npm run dev` and `npm run build` by default | `/api` on the same origin; the dev server forwards it to `VITE_API_BASE` (default `http://127.0.0.1:8000`) |
| `static` | `npm run build:static`, `VITE_APP_MODE=static`, or any build on Cloudflare Pages (`CF_PAGES=1`) | none |

The build stops with an error instead of guessing when the settings conflict: `VITE_API_BASE` set for a static build, `VITE_APP_MODE=local` on Cloudflare Pages, or an unknown mode. The first line of the build log names the mode, for example `Chess MythLab: static mode (VITE_APP_MODE=static)`.

### Cloudflare Pages settings

| Setting | Value |
|---|---|
| Production branch | `main` |
| Framework preset | None (or React (Vite), with the build command below) |
| Root directory | `frontend` |
| Build command | `npm run build:static` |
| Build output directory | `dist` |
| Environment variables (Production and Preview) | `VITE_APP_MODE` = `static`. No `VITE_API_BASE`: delete it if present, or the build stops. |
| Node.js | The build image default (Node 22) satisfies `engines`; `NODE_VERSION=22` pins it if wanted. |
| Custom domain | `chess.sumitsuman.com`, unchanged |
| Functions, KV, R2, D1 | none |

`frontend/public/_headers` sets the security headers. Its `connect-src` allows the site's own origin, which serves `/research/`, `https://lichess.org`, used when a visitor opens a Lichess game link, and `https://api.chess.com`, which the analysis board asks for a player's recent games when a visitor uses "Load a game from Chess.com"; published research files are cached for five minutes. `script-src` includes `'wasm-unsafe-eval'` so the game review's WebAssembly engine can compile; it does not allow `eval()`.

### Games from Chess.com

The analysis board's "Load a game from Chess.com" makes plain GET requests from the visitor's browser to `https://api.chess.com/pub/player/...`, with no cookies and no referrer, and only when the visitor asks. Whether a browser may read the answer depends on the CORS headers Chess.com sends, which could not be confirmed while building this feature. Before deploying, check it on the local static build (`npm run build:static`, then `npx vite preview --mode static`): open the analysis board, load a known player's games, and watch the browser console. If Chess.com does not allow it, the page shows how to paste a game's PGN instead and nothing else breaks. Opening a Lichess game link makes one GET request to `https://lichess.org/game/export/<id>` in the same way, which is why `connect-src` also names `https://lichess.org`. Learning progress never leaves the browser except as a file the visitor exports.

### The game review engine

Every build (`npm run dev`, `npm run build`, `npm run build:static`) first runs `scripts/copy-engine.mjs`. It copies Stockfish.js 19.0.2 (lite, single-threaded, about 1.9 MB) from the pinned npm package into `frontend/public/engine/`, checks each file's SHA-256 against `frontend/engine/engine.json`, and adds the GPL text and a notice saying where the engine's source is. It stops the build on any mismatch. Nothing is downloaded at build time beyond `npm ci`; note that the npm package is about 200 MB installed, because it also contains the full engine builds the site does not use.

The engine is GPL-3.0 and the site distributes it, so the owner keeps a public mirror of its source: see "Stockfish in the browser" in [THIRD_PARTY_AUDIT.md](../legal/THIRD_PARTY_AUDIT.md). Engine files are cached for one day.

### Deploying (the owner's steps)

1. Check that the Stockfish source mirror named under `"mirror"` in `frontend/engine/engine.json` is public and opens without signing in (see the audit). A new engine version needs a new snapshot there first.
2. Confirm the Git identity, then commit and push to `main`.
3. In the Cloudflare dashboard, open the Pages project for `chess.sumitsuman.com`, then **Settings > Build**: check the production branch, root directory, build command and output directory in the table above.
4. In **Settings > Variables and Secrets**, add `VITE_APP_MODE` = `static` for Production and Preview, and delete `VITE_API_BASE` if it exists.
5. Start a deployment (a push to `main`, or **Retry deployment** on the latest one) and check that the build log names static mode.
6. Open the site with the browser's network panel: no request goes to `/api`, the analysis board loads FEN and PGN, and Explore data and Experiments show the published catalogue or the "not published yet" message. Start a game review: the only new requests are `/engine/stockfish-19-lite-single.js` and `.wasm`, and `/engine/NOTICE.txt` opens from the About page.

None of these steps creates a paid resource.

### Publishing research to the site

`mythlab publish` writes the static catalogue from the local research lab: `catalogue.json` and one read-only report per locked experiment. The IDs given are the complete published set, so an ID left out is removed from the site. It refuses datasets owned by a user account, datasets without a recorded source and licence, synthetic datasets unless `--allow-synthetic` is given, draft experiments, and experiments whose datasets are not published with them. Fields are copied from an allow-list and the result is scanned for file-system paths. Unmeasured experiments are published as awaiting evaluation with no result. An analysed experiment is published with its latest stored analysis (report format 2): the classification, intervals, tests, subgroups, sensitivity, counterexamples, method and reproducibility details, copied through the allow-list in `backend/mythlab/evidence/publishing.py`. Engine options are published only when they cannot hold a file path. The analysis is never recomputed while publishing.

With the lab in Docker, publish into the mounted var folder and copy the result into the site:

```bash
$ COMPOSE="docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.local.yml --env-file deploy/local.env"
$ mkdir -p deploy/local-var/research && cp -R frontend/public/research/. deploy/local-var/research/
$ $COMPOSE run --rm api publish --output /srv/mythlab/var/research --dataset <dataset-id> --experiment <experiment-id> --dry-run
$ $COMPOSE run --rm api publish --output /srv/mythlab/var/research --dataset <dataset-id> --experiment <experiment-id>
$ rm -rf frontend/public/research && cp -R deploy/local-var/research frontend/public/research
```

With the lab running natively, write straight into the site:

```bash
$ cd backend && .venv/bin/mythlab publish --output ../frontend/public/research --dataset <dataset-id> --experiment <experiment-id> --dry-run
```

Run it again without `--dry-run` to write. Review the files before committing: they become public with the next deployment.

### Publishing puzzles to the site

Puzzles are published separately, so research publishing and puzzle publishing never remove each other's files. With the lab running natively and the data drive mounted:

```bash
$ cd backend
$ .venv/bin/mythlab puzzles download          # once: the Lichess file onto the data drive (resumable)
$ .venv/bin/mythlab puzzles build             # about 3,000 puzzles, a few minutes; Ctrl-C writes nothing
$ .venv/bin/mythlab puzzles show              # balance, filters, rejects and source hash
$ .venv/bin/mythlab puzzles publish --output ../frontend/public/research --dry-run
$ .venv/bin/mythlab puzzles publish --output ../frontend/public/research
```

`build --engine <engine-id> [--profile <profile-id>]` adds the optional engine check (slower). `publish` writes `research/puzzles/index.json` and one file per level, and removes level files it no longer writes. The source file stays on the data drive and is never committed.

## Server-backed public lab (not approved)

Status: **on hold, not approved.** The owner has not approved paid hosting, and none of sections 3 to 15 has been carried out: there is no server, Cloudflare Tunnel, `api.chess.sumitsuman.com` route, R2 bucket, production OAuth app or published image. The DigitalOcean server in this procedure (about $24 a month) is one option under review, not a decision; a zero-cost architecture is being evaluated first. Section 8 (a sample of the Lichess monthly archive) is superseded: real games will come from small batches through public APIs instead.

The files this procedure uses exist and are tested (sections 2, 9 and 11 also run in CI), so the procedure remains usable if a server is approved later. Every account, payment method, OAuth application and credential belongs to the owner.

Commands prefixed with `$` run on the owner's computer; commands without a prefix run on the server as the admin user (with `sudo` where shown). On the server, `docker compose` commands run in `/opt/chess-mythlab/deploy`.

## 1. What runs

| Service | Image | Memory limit | Role |
|---|---|---|---|
| `api` | Chess MythLab (private GHCR) | 1,200 MB | FastAPI, one process; runs capped Stockfish searches |
| `worker` | the same image | 1,500 MB | Background jobs; liveness in the database |
| `litestream` | `litestream/litestream` | 256 MB | Continuous database replication to R2 |
| `cloudflared` | `cloudflare/cloudflared` | 256 MB | Cloudflare Tunnel; the only way in |
| `backup` | `rclone/rclone` | (runs nightly) | Nightly data and snapshot copy to R2 |

Server: 2 vCPU, 4 GB memory, 80 GB disk, Ubuntu 24.04 LTS. The limits above total 3.2 GB, leaving room for the operating system. The API and worker share `/srv/mythlab/var` (database, locks, logs, local snapshots) and `/srv/mythlab/data` (data directory). No port is published on the host.

## 2. Local rehearsal (no cost)

```bash
$ docker build -f deploy/docker/Dockerfile -t chess-mythlab-api:local .
$ cp deploy/local.env.example deploy/local.env
$ mkdir -p deploy/local-var deploy/local-data
$ COMPOSE="docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.local.yml --env-file deploy/local.env"
$ $COMPOSE run --rm api storage init --allow-same-device
$ $COMPOSE up api worker
$ curl http://127.0.0.1:8000/api/ready
$ cd frontend && VITE_API_BASE=http://127.0.0.1:8000 npm run dev
```

On Linux, give the local folders to uid 10001 first: `sudo chown -R 10001:10001 deploy/local-var deploy/local-data`. Sign-in needs a GitHub OAuth app with callback `http://localhost:8000/api/auth/github/callback`; everything else works without one.

CI covers the same ground: the **Container** workflow (started by hand) builds the image, runs the API and worker as separate containers, checks readiness, an analysis, gating and worker recovery; the **backup-drill** job in CI runs a nightly backup and a full restore with the pinned rclone on every push.

## 3. Accounts the owner creates

| Item | Purpose | Cost |
|---|---|---|
| DigitalOcean: Basic droplet, 2 vCPU / 4 GB / 80 GB SSD, Bangalore (BLR1), Ubuntu 24.04, Monitoring enabled | The server | About $24 a month; billing alert at $30 (an alert, not a cap) |
| Cloudflare Tunnel `chess-mythlab` | Carries API traffic | Free |
| Cloudflare R2 bucket `chess-mythlab-backups`, two API tokens each limited to Object Read & Write on that bucket (one for Litestream, one for rclone) | Backups | Free within 10 GB-month storage; then $0.015 per GB-month, no egress fees |
| GitHub OAuth app | Sign-in | Free |
| GitHub Container Registry package `chess-mythlab-api`, private | Image storage | Free within the account's included package storage |
| Uptime monitor (free tier) on `https://api.chess.sumitsuman.com/api/ready` | Alerts | Free |

Secrets live only in `deploy/*.env` on the server (mode 600), in the owner's password manager and, for publishing, in GitHub's own token. `.gitignore` excludes `deploy/*.env`.

## 4. Container registry (private)

A package first created by a workflow inherits the repository's visibility, and this repository is public. So the owner creates the package once, privately, from their own computer, and the release workflow only ever pushes to that existing private package.

1. Create a classic personal access token with only `write:packages`, valid 7 days.
2. Push a first image; a package created this way, without a repository link, is private:
   ```bash
   $ echo "$TOKEN" | docker login ghcr.io -u Sumit6258 --password-stdin
   $ docker build -f deploy/docker/Dockerfile -t ghcr.io/sumit6258/chess-mythlab-api:bootstrap .
   $ docker push ghcr.io/sumit6258/chess-mythlab-api:bootstrap
   ```
3. On GitHub, open the package: confirm **Private**; under **Manage Actions access** add the `Chess-MythLab` repository with the **Write** role. Delete the token.
4. Release: set `__version__` in `backend/mythlab/__init__.py`, commit, then tag and push (`git tag v0.3.1 && git push origin v0.3.1`). The **Release image** workflow refuses to run unless the package is private, refuses to overwrite an existing version, and prints the line `MYTHLAB_IMAGE_REF=ghcr.io/sumit6258/chess-mythlab-api:0.3.1@sha256:...` for the server.
5. For the server, create a classic token with only `read:packages` (90 days, renewed by the owner).

## 5. Prepare the server

### 5.1 Admin user and SSH

Create the droplet with the owner's SSH key (no password). Then, as root, the only time root is used:

```bash
adduser --disabled-password --gecos "" sumit
usermod -aG sudo sumit
install -d -m 700 -o sumit -g sumit /home/sumit/.ssh
install -m 600 -o sumit -g sumit /root/.ssh/authorized_keys /home/sumit/.ssh/authorized_keys
passwd sumit        # a long password, needed for sudo only; SSH never accepts passwords
```

Harden SSH. Keep the current session open until a new login as `sumit` works:

```bash
sudo tee /etc/ssh/sshd_config.d/60-mythlab.conf >/dev/null <<'EOF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthenticationMethods publickey
AllowUsers sumit
MaxAuthTries 3
LoginGraceTime 30
X11Forwarding no
AllowAgentForwarding no
AllowTcpForwarding no
EOF
sudo sshd -t && sudo systemctl reload ssh
$ ssh sumit@<droplet ip>     # in a second terminal, before closing the first
```

### 5.2 Firewalls

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw limit OpenSSH        # allows SSH, rate-limits repeated connections
sudo ufw enable
sudo ufw status verbose
```

In the DigitalOcean control panel, also create a Cloud Firewall for the droplet: inbound TCP 22 only; outbound all. The tunnel is outbound, so no web port is ever opened. Docker's published ports would bypass ufw, which is why the Compose file publishes none.

### 5.3 Automatic security updates

```bash
sudo apt-get update && sudo apt-get install -y unattended-upgrades
sudo dpkg-reconfigure -f noninteractive unattended-upgrades
sudo tee /etc/apt/apt.conf.d/52mythlab-reboot >/dev/null <<'EOF'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "03:30";
EOF
sudo unattended-upgrade --dry-run --debug | tail -n 5
```

Security updates install daily; when a kernel update needs it, the server reboots at 03:30 UTC and the stack restarts itself (`restart: unless-stopped`). Docker packages are upgraded by hand (section 12).

### 5.4 Docker Engine (official repository)

```bash
sudo apt remove $(dpkg --get-selections docker.io docker-compose docker-compose-v2 docker-doc podman-docker containerd runc | cut -f1)
sudo apt update
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl status docker --no-pager
sudo docker run --rm hello-world
sudo usermod -aG docker sumit       # log out and in again to use docker without sudo
```

The first command reports nothing to remove on a fresh droplet. Membership of the `docker` group is equivalent to root; only `sumit` is added.

### 5.5 Logs, folders and configuration

```bash
sudo tee /etc/systemd/journald.conf.d/60-mythlab.conf >/dev/null <<'EOF'
[Journal]
SystemMaxUse=500M
EOF
sudo systemctl restart systemd-journald
sudo install -d -o 10001 -g 10001 -m 750 /srv/mythlab/var /srv/mythlab/data /srv/mythlab/var/backups
sudo git clone https://github.com/Sumit6258/Chess-MythLab.git /opt/chess-mythlab
sudo chown -R sumit:sumit /opt/chess-mythlab
cd /opt/chess-mythlab/deploy
for f in mythlab litestream cloudflared backup; do cp $f.env.example $f.env; chmod 600 $f.env; done
cp versions.env.example .env
```

Fill in the four env files. Put the release workflow's `MYTHLAB_IMAGE_REF` line into `.env`, then pin the third-party images to digests:

```bash
echo "$READ_TOKEN" | docker login ghcr.io -u Sumit6258 --password-stdin
./pin-images.sh
cat .env
```

## 6. First start

```bash
docker compose pull
docker compose run --rm api storage init --allow-same-device   # once: marks the data directory
docker compose up -d
docker compose ps                                              # api and worker become "healthy"
docker compose logs api | head -n 20                           # bootstrap: engine and public profiles
docker compose exec api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/ready').read().decode())"
```

`mythlab admin bootstrap` runs at every API start: it registers `/usr/games/stockfish` (idempotent, by SHA-256) and creates and publishes `public-quick` (everyone) and `public-standard` (signed-in visitors) at the node caps in `mythlab.env`. Then check reproducibility and measure the server:

```bash
docker compose exec api mythlab engine list
docker compose exec api mythlab engine published
docker compose exec api mythlab engine check <engine id> --profile <public-quick profile id>
docker compose exec api mythlab engine check <engine id> --profile <public-standard profile id>
docker compose exec api mythlab jobs list                      # wait for the check to complete
docker compose exec api mythlab engine show <engine id>        # both determinism checks must pass
docker compose exec api mythlab capacity --rounds 3
```

The checks are queued for the worker (the worker holds the job lock, so `--now` would refuse). Experiments can be locked only with a profile whose determinism check passed on this server, so both published profiles need one; run the checks again after any Stockfish or image upgrade that changes the engine binary. Set the daily analysis quotas in `mythlab.env` from the `capacity` report, dividing each tier's total by the expected number of visitors a day, then `docker compose up -d` to apply them.

## 7. Cloudflare

- **Tunnel:** the public hostname `api.chess.sumitsuman.com` → service `http://api:8000` creates the proxied DNS record.
- **Edge rate limit:** one rule on `api.chess.sumitsuman.com/api/engines/*/analyse`, for example 20 requests per minute per IP, block for one minute.
- **Pages:** the Pages project builds the static site, which has no backend. A server-backed public lab would need its own local-mode build pointed at `https://api.chess.sumitsuman.com`, and that origin added to `connect-src` in `frontend/public/_headers`; neither exists today.

## 8. Curated public dataset (owner decision 10)

The first curated dataset samples one month of the Lichess standard rated database (CC0). The sampler reads the stream only until it has the requested number of complete, valid games, so the multi-gigabyte file is never downloaded in full:

```bash
MONTH=2026-11
URL="https://database.lichess.org/standard/lichess_db_standard_rated_${MONTH}.pgn.zst"
curl -fsSL "$URL" | docker compose exec -T worker mythlab pgn sample --games 25000 \
  --source-url "$URL" --output /srv/mythlab/data/imports/lichess-${MONTH}-sample.pgn
cat /srv/mythlab/data/imports/lichess-${MONTH}-sample.pgn.sample.json
```

The sampler writes a game only if it has tags, ends with a result marker, parses without errors and has at least one move; the output ends exactly at a game boundary and is read back to confirm the count. The report records counts, skipped games by reason, the output's SHA-256 and the first and last games' headers. Then build the dataset with its provenance:

```bash
docker compose exec api mythlab foundry pgn /srv/mythlab/data/imports/lichess-${MONTH}-sample.pgn \
  --name "Lichess ${MONTH} sample" --max-games 25000 --per-game 4 --seed 1 \
  --source-name "Lichess open database (standard rated games)" \
  --source-url "$URL" --licence CC0-1.0 --source-date ${MONTH} --retrieved-at $(date -u +%Y-%m-%d) \
  --processing "First 25,000 complete, valid games of the monthly file, taken by the pgn sample command. 4 positions per game, seed 1."
docker compose exec api mythlab jobs list
docker compose exec api mythlab datasets list
docker compose exec api mythlab datasets show <dataset id>
```

Validate before announcing it: status `available`, about 100,000 rows, `manifest.json` lists the input SHA-256 equal to the sample report's `output_sha256`, and the provenance shows CC0-1.0. On a public server, curated PGN and FEN datasets cannot be created without `--source-name` and `--licence`.

## 9. Backups

Two independent copies, both in R2, both kept 30 days (`CHESSMYTHLAB_BACKUP_RETENTION_DAYS`):

| | Litestream | Nightly backup |
|---|---|---|
| What | The database, every change | Database snapshot and the whole data directory |
| How often | Pushed every 10 seconds | Daily at 02:30 UTC |
| Format | Litestream LTX files | Plain SQLite (zstd) with SHA-256; files mirrored as they are |
| Restore needs | Litestream | rclone, or any S3 client, plus `mythlab backup` (or `zstd` and `sqlite3`) |
| Retention | Snapshots and changes kept 720 hours | Dated folders older than 30 days are removed |
| Credentials | Its own R2 token | A second R2 token |

Nightly layout in the bucket: `data/current/` (mirror), `data/history/<date>/` (files changed or deleted that night), `db-snapshots/<date>/`, `manifests/<date>/` (SHA-256 of every data file). Each run checks the mirror with `rclone check`, re-downloads and compares tonight's snapshot, then applies retention. Any failure stops the run with an error, recorded by systemd.

```bash
sudo cp /opt/chess-mythlab/deploy/systemd/mythlab-backup.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mythlab-backup.timer
sudo systemctl start mythlab-backup.service       # the first run, now
journalctl -u mythlab-backup.service --no-pager | tail -n 30
docker compose exec api mythlab backup status
```

After the first successful run, add `CHESSMYTHLAB_BACKUP_MAX_AGE_HOURS=36` to `mythlab.env` and `docker compose up -d api`: `/api/ready` then reports `"backup": false` when the newest snapshot is older than 36 hours, which the uptime monitor turns into an alert.

## 10. Monitoring

- **Uptime monitor** on `/api/ready` every 5 minutes. It fails when the database, data directory, worker, engine, free disk space (`CHESSMYTHLAB_MIN_INTERNAL_FREE_GB`) or, once enabled, the nightly backup is not right.
- **DigitalOcean Monitoring** alert policies (email): disk utilisation above 80 % for 10 minutes; memory above 90 % for 10 minutes; CPU above 90 % for 30 minutes.
- **Spot checks:** `docker compose ps` (health), `docker compose logs --since 1h worker`, `df -h /srv`, `docker compose exec api mythlab backup status`.
- **Disk housekeeping:** container logs rotate at 5 × 10 MB per service; journald is capped at 500 MB; old images are removed after an upgrade with `docker image prune -a --filter "until=720h"`.

## 11. Restore

**From Litestream** (first choice: up to the last 10 seconds):

```bash
docker compose down
sudo mv /srv/mythlab/var/mythlab.db /srv/mythlab/var/mythlab.db.before-restore
docker compose run --rm --no-deps litestream restore -config /etc/litestream.yml -o /srv/mythlab/var/mythlab.db /srv/mythlab/var/mythlab.db
docker compose run --rm api deletions reapply
docker compose up -d
```

**From the nightly backup** (when Litestream is unavailable, or for the data directory):

```bash
docker compose down
set -a; . ./backup.env; set +a
./backup/restore.sh 2026-12-14
docker compose up -d
```

`restore.sh` installs that day's verified snapshot (the replaced database is kept as `.replaced-<time>`), copies `data/current` back and verifies it against that day's manifest, then reapplies the deletion ledger. The API also reapplies the ledger at every start, so data deleted after the backup was taken does not return. Run a restore drill on a scratch droplet before release and after any change to the backup set-up; `deploy/backup/drill.sh` is the same drill without R2.

## 12. Upgrades and rollback

1. Release a new version (section 4) and put its `MYTHLAB_IMAGE_REF` into `.env`.
2. `docker compose pull api worker && docker compose up -d api worker`. The worker finishes its current unit, checkpoints and stops within 60 seconds; interrupted jobs can be resumed.
3. Migrations run at start and only move forward. To roll back past a migration, restore the database to a point before the upgrade (section 11), then set the previous `MYTHLAB_IMAGE_REF`.
4. Docker itself: `sudo apt update && sudo apt install --only-upgrade docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin`, then `docker compose up -d`.

A Stockfish upgrade is a new image: it registers as a new engine. `mythlab admin bootstrap` publishes the public profiles for it; withdraw the old engine's profiles with `mythlab engine unpublish`.

## 13. Rotating secrets

| Secret | How |
|---|---|
| GitHub client secret | New secret in the OAuth app → `mythlab.env` → `docker compose up -d api` → delete the old one |
| R2 tokens | New bucket-limited token → `litestream.env` or `backup.env` → `docker compose up -d litestream` (the backup reads its file at each run) → revoke the old one |
| Tunnel token | Rotate in Cloudflare → `cloudflared.env` → `docker compose up -d cloudflared` |
| GHCR read token | New `read:packages` token → `docker login ghcr.io` |
| Every sign-in session | `docker compose exec api mythlab users signout-all` |

## 14. Verifying deletion and retention on the live server

- Seven-day deletion: remove a test dataset as a test account; `docker compose exec api mythlab deletions list` shows it pending with its purge date; after that date the worker deletes it (or run `mythlab deletions purge`).
- Ledger copies: `/srv/mythlab/data/system/deletion-ledger.jsonl` has a line for every change; the database table is replicated by Litestream.
- Thirty-day retention: `rclone lsf r2:<bucket>/db-snapshots` (with `backup.env` loaded) lists at most 31 dated folders; `litestream.yml` keeps 720 hours. `backend/tests/test_backup.py` fails if these values and the privacy notice ever disagree.

## 15. Checkpoint C

- An anonymous visitor can explore, browse the curated dataset and run a capped analysis on <https://chess.sumitsuman.com>.
- A signed-in visitor can upload a PGN file, build a dataset, browse it, remove it and delete the account.
- `/api/ready` reports every check as `true`; the uptime monitor watches it.
- The determinism check passes on the server for every published profile (locking an experiment requires it).
- A signed-in visitor can compile a question, build an experiment on the curated dataset, lock it and verify it.
- A restore drill from R2 into a scratch droplet succeeds, including the deletion ledger.
