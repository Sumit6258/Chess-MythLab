# Deployment

Copyright © 2026 Sumit Suman. All rights reserved.

How the public site at <https://chess.sumitsuman.com> is deployed, backed up, restored and upgraded. The architecture and its security controls are described in [PUBLIC_MODE.md](../architecture/PUBLIC_MODE.md).

Status: the code and configuration for this procedure exist (release 0.3.1 candidate). No server, account or paid resource has been created. Sections 2 onwards are carried out by the owner in Stage C, after approval; every account, payment method, OAuth application and credential belongs to the owner and stays with the owner.

## 1. Local rehearsal (optional, no cost)

The public stack can be rehearsed on a development machine with Docker Desktop (about 2 GB of memory while running). The everyday workflow does not need Docker.

```bash
# From the repository root
docker build -f deploy/docker/Dockerfile -t chess-mythlab-api:local .
cp deploy/local.env.example deploy/local.env
mkdir -p deploy/local-var deploy/local-data
COMPOSE="docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.local.yml --env-file deploy/local.env"
$COMPOSE run --rm app storage init --allow-same-device
$COMPOSE up app
```

The API answers on <http://127.0.0.1:8000> in public mode: `curl http://127.0.0.1:8000/api/ready` should report every check as `true`. To use it from the frontend:

```bash
cd frontend
VITE_API_BASE=http://localhost:8000 npm run dev
```

GitHub sign-in needs a GitHub OAuth application whose callback is `http://localhost:8000/api/auth/github/callback`; without one, everything except sign-in works. On Linux, give the two local folders to uid 10001 first (`sudo chown -R 10001:10001 deploy/local-var deploy/local-data`).

The **Container** workflow in GitHub Actions (`.github/workflows/container.yml`, started by hand) builds the same image and runs a smoke test: migrations, engine registration, readiness, one analysis and route gating. It pushes nothing.

## 2. Accounts and secrets the owner creates

| Item | Purpose | Notes |
|---|---|---|
| DigitalOcean account, Basic droplet 2 vCPU / 4 GB / 80 GB, Bangalore | The server | About $24 a month; set a billing alert at $30 (an alert, not a cap) |
| Cloudflare Tunnel `chess-mythlab` | Carries API traffic to the server | Public hostname `api.chess.sumitsuman.com` → service `http://app:8000`; token goes into `deploy/cloudflared.env` |
| Cloudflare R2 bucket `chess-mythlab-backups` and an API token limited to that bucket | Database replication, nightly data copy | Token goes into `deploy/litestream.env`; add a lifecycle rule that expires objects after 30 days in the data-copy prefix |
| GitHub OAuth application | Sign-in | Homepage `https://chess.sumitsuman.com`; callback `https://api.chess.sumitsuman.com/api/auth/github/callback`; no scopes; client ID and secret go into `deploy/mythlab.env` |
| GitHub Container Registry package `chess-mythlab-api`, private | Stores the image | Never made public (licensing: [THIRD_PARTY_AUDIT.md](../legal/THIRD_PARTY_AUDIT.md)) |
| Uptime monitor (free tier) | Alerts when `/api/ready` fails | Check `https://api.chess.sumitsuman.com/api/ready` every 5 minutes |

Secrets live only in the three `deploy/*.env` files on the server (mode 600, owner `root`), in the owner's password manager, and, for the deploy workflow added in Stage C, in GitHub Actions secrets. They are never committed: `.gitignore` excludes `deploy/*.env`.

## 3. Prepare the server

On a fresh Ubuntu 24.04 droplet:

```bash
# Firewall: SSH only. The tunnel is outbound; no web port is opened.
ufw default deny incoming && ufw allow OpenSSH && ufw enable
# Docker Engine and the compose plugin from Docker's apt repository (docs.docker.com/engine/install/ubuntu)
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin zstd
# Folders for the database and the data directory, owned by the container user
install -d -o 10001 -g 10001 -m 750 /srv/mythlab/var /srv/mythlab/data
# The deploy folder: compose file, Litestream config and the env templates
git clone https://github.com/Sumit6258/chess-mythlab.git /opt/chess-mythlab
cd /opt/chess-mythlab/deploy
for f in mythlab litestream cloudflared; do cp $f.env.example $f.env; chmod 600 $f.env; done
cp versions.env.example .env
```

Fill in the three env files and `deploy/.env` (image tags). Pin each image by digest (`name:tag@sha256:...`) before the first production start.

## 4. Build and ship the image

The image is built from a tagged commit and pushed to the private registry (the push workflow is added in Stage C):

```bash
docker build -f deploy/docker/Dockerfile -t ghcr.io/sumit6258/chess-mythlab-api:0.3.1 .
docker push ghcr.io/sumit6258/chess-mythlab-api:0.3.1
```

On the server, log in to GHCR with a token that can only read packages: `docker login ghcr.io -u Sumit6258`.

## 5. First start

```bash
cd /opt/chess-mythlab/deploy
docker compose run --rm app storage init --allow-same-device   # once: marks the data directory
docker compose up -d
docker compose logs app | head -20                             # bootstrap: engine and public profiles
docker compose exec app python -c \
  "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/ready').read().decode())"
```

`mythlab admin bootstrap` runs at every start. It registers `/usr/games/stockfish` (idempotent, by SHA-256) and creates and publishes two profiles: `public-quick` for everyone and `public-standard` for signed-in visitors, at the node caps in `mythlab.env`. Then verify the engine and measure the server:

```bash
docker compose exec app mythlab engine list
docker compose exec app mythlab engine check <engine id> --profile <public-standard profile id> --now
docker compose exec app mythlab capacity --rounds 3
```

The determinism check must pass. Set the daily analysis quotas in `mythlab.env` from the `capacity` report (divide the tier totals by the expected number of visitors a day), then `docker compose up -d` to apply them.

## 6. Cloudflare

- **DNS and tunnel:** the tunnel's public hostname creates the proxied `api.chess.sumitsuman.com` record.
- **Edge rate limiting:** one rule on `api.chess.sumitsuman.com/api/engines/*/analyse`, for example 20 requests per minute per IP with a one-minute block. The application enforces its own limits behind it.
- **Pages:** in the `chess-mythlab` Pages project, set the build environment variable `VITE_API_BASE=https://api.chess.sumitsuman.com` and redeploy. `frontend/public/_headers` sets the frontend's Content Security Policy; its `connect-src` must name the same API origin.

## 7. Curated public dataset (owner decision 10)

The first curated dataset is a sample of one month of the Lichess standard rated game database, which is published under CC0. Its source, licence, date and processing are recorded with it, shown on the dataset page and written to `provenance.json` beside the data; the generation parameters and the SHA-256 of the input file are in `manifest.json`.

```bash
# On the server: take the start of one monthly file without downloading all of it
MONTH=2026-11
install -d -o 10001 -g 10001 /srv/mythlab/data/imports
curl -L "https://database.lichess.org/standard/lichess_db_standard_rated_${MONTH}.pgn.zst" \
  | zstd -dc | head -n 1500000 > /srv/mythlab/data/imports/lichess-${MONTH}-sample.pgn
chown 10001:10001 /srv/mythlab/data/imports/lichess-${MONTH}-sample.pgn
docker compose exec app mythlab foundry pgn /srv/mythlab/data/imports/lichess-${MONTH}-sample.pgn \
  --name "Lichess ${MONTH} sample" --max-games 25000 --per-game 4 --seed 1 \
  --source-name "Lichess open database (standard rated games)" \
  --source-url "https://database.lichess.org/" --licence CC0-1.0 \
  --source-date ${MONTH} --retrieved-at $(date -u +%Y-%m-%d) \
  --processing "First 1,500,000 lines of the decompressed monthly file; up to 25,000 games, 4 positions per game, seed 1."
```

On a public server, curated PGN and FEN datasets cannot be created without `--source-name` and `--licence`.

## 8. Backups

- **Database:** Litestream replicates every change to R2 within seconds and takes a daily snapshot, kept 30 days (`deploy/litestream.yml`). Check it with `docker compose logs litestream`.
- **Data directory:** copied to R2 once a night, including `system/deletion-ledger.jsonl`. The copy job and its tool are set up in Stage C; an R2 lifecycle rule expires copies after 30 days.
- The retention stated in the privacy notice is `CHESSMYTHLAB_BACKUP_RETENTION_DAYS` (30). If the backup retention changes, change that setting with it.

## 9. Restore

Run a restore drill before release and after any change to the backup set-up.

```bash
# On a fresh server prepared as in section 3, with the stack stopped:
docker compose run --rm litestream restore \
  -config /etc/litestream.yml -o /srv/mythlab/var/mythlab.db /srv/mythlab/var/mythlab.db
# Copy the newest data-directory copy back to /srv/mythlab/data (tool from Stage C).
# Apply every deletion ledger copy available, newest last; deleted data stays deleted:
docker compose run --rm app deletions reapply --ledger /srv/mythlab/data/system/deletion-ledger.jsonl
docker compose up -d
```

The API also reapplies the ledger at every start. `mythlab deletions list` shows what is pending and what has been deleted.

## 10. Upgrades and rollback

1. Build and push a new tag; set `MYTHLAB_TAG` in `deploy/.env`.
2. `docker compose pull app && docker compose up -d app`. The worker finishes its current unit, checkpoints and stops within 60 seconds; interrupted jobs can be resumed.
3. Migrations run at start and only move forward. To roll back past a migration, restore the database from Litestream to a point before the upgrade (section 9), then start the previous tag.

A Stockfish upgrade is a new image. By design it registers as a new engine record; republish profiles for it (`mythlab admin bootstrap` does this for the two public profiles) and unpublish the old engine's profiles with `mythlab engine unpublish`.

## 11. Rotating secrets

| Secret | How |
|---|---|
| GitHub client secret | Generate a new one in the OAuth app, update `mythlab.env`, `docker compose up -d app`, delete the old one |
| R2 token | Create a new bucket-limited token, update `litestream.env`, `docker compose up -d litestream`, revoke the old one |
| Tunnel token | Rotate in the Cloudflare dashboard, update `cloudflared.env`, `docker compose up -d cloudflared` |
| Every sign-in session | `docker compose exec app mythlab users signout-all` (everyone signs in again; accounts and data are untouched) |

## 12. Checkpoint C

- An anonymous visitor can explore, browse the curated dataset and run a capped analysis on <https://chess.sumitsuman.com>.
- A signed-in visitor can upload a PGN file, build a dataset, browse it, remove it and delete the account.
- `/api/ready` reports every check as `true`, and the uptime monitor watches it.
- The determinism check passes on the server.
- A restore drill into a scratch server succeeds, including `mythlab deletions reapply`.
