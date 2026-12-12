# Public Mode

Copyright © 2026 Sumit Suman. All rights reserved.

Chess MythLab runs in one of two modes, selected with `CHESSMYTHLAB_MODE`:

| | Local mode (default) | Public mode |
|---|---|---|
| Who uses it | One person on their own machine | Visitors of <https://chess.sumitsuman.com> |
| Identity | None needed | Anonymous visitors, plus optional GitHub sign-in |
| Data visibility | Everything | Curated content for all; own content for signed-in users |
| Administration | Web interface and command line | Command line on the server only |
| Limits | Machine limits only | Per-request, per-tier and per-account limits |
| Deletion | Never; removal moves folders to `trash/` | Permanent deletion after a grace period |
| Outbound network calls | None | GitHub, during sign-in only |

One code base serves both. Every public-mode rule is a branch on `settings.is_public`, so local behaviour is the Phase 1 to 3 behaviour, and the full test suite runs against both modes.

## 1. Deployment shape

```
Browser ── https://chess.sumitsuman.com ──▶ Cloudflare Pages (static frontend, _headers)
   │
   └──── https://api.chess.sumitsuman.com ──▶ Cloudflare edge ──▶ Tunnel ──▶ cloudflared
                                                                              │
                         VM (Docker Compose) ◀────────────────────────────────┘
                         ├─ app: uvicorn API + worker (+ Stockfish child process)
                         │       /srv/mythlab/var   SQLite (WAL), locks, logs
                         │       /srv/mythlab/data  datasets, uploads, deletion ledger
                         └─ litestream: continuous replication of SQLite to R2
```

- The frontend is built with `VITE_API_BASE=https://api.chess.sumitsuman.com` and sends credentials with every request. Both hosts share the site `sumitsuman.com`, so the SameSite=Lax session cookie is sent.
- The API container publishes no ports. Cloudflare reaches it only through the outbound tunnel; the origin IP is not published.
- API and worker run in one container (`mythlab serve --worker`). They share the PID namespace that the worker liveness check uses, and the engine-slot and worker file locks. In public mode the worker is restarted automatically if it exits unexpectedly.
- The image installs Stockfish from Debian at a pinned version; it is registered by SHA-256 at start-up by `mythlab admin bootstrap`.

Deployment steps, backups and restore: [docs/setup/DEPLOYMENT.md](../setup/DEPLOYMENT.md).

## 2. Callers and what they may do

| Capability | Anonymous visitor | Signed-in visitor | Administrator (server shell) |
|---|---|---|---|
| Board, rules, features, PGN import and export | Yes | Yes | Yes |
| Browse and export curated datasets | Yes | Yes | Creates them (`mythlab foundry ... --source-name --licence`) |
| Own datasets (upload PGN, FEN list, random, transform) | No | Yes, within limits | Not applicable |
| Engine analysis | Profiles published for `anonymous` | Profiles published for `signed_in` or `anonymous` | Any profile (`mythlab engine analyse`) |
| Engine registration, profiles, benchmark, determinism check, logs | No (404) | No (404) | Yes |
| Diagnostics and storage status | No (404) | No (404) | `mythlab diagnose`, `mythlab storage status` |
| Accounts and deletion ledger | Not applicable | Own account only | `mythlab users list`, `mythlab deletions ...` |

Profiles are published with `mythlab engine publish <profile> --tier anonymous|signed_in`. Only reproducible profiles can be published: one thread and a node limit no larger than the tier's node cap.

## 3. Controls

| Threat | Control | Where |
|---|---|---|
| Reading another account's data | Every read of a user-owned object checks `owner_id`; another account's object answers 404, exactly like a missing one. Transform sources and uploads used in a dataset must belong to the caller. | `mythlab/access/principal.py`, `app/api/datasets.py`, `app/api/jobs.py`, `app/api/account.py`, `position_foundry/service.py` |
| Changing curated content | Curated datasets (`owner_id="public"`) are read-only for visitors (403). | `app/api/datasets.py` |
| Cross-site request forgery | Session cookie SameSite=Lax; every non-GET request needs an allowed `Origin` and the `X-MythLab-Client: web` header, which a foreign site cannot send without passing CORS. | `app/security.py` |
| Cross-origin reads | CORS allows exactly the configured origins with credentials, methods GET and POST. Public mode refuses to start without an origin list or with `*`. | `app/main.py`, `mythlab/config.py` |
| Login CSRF and code injection | OAuth state is random, single use, valid ten minutes, and bound to the starting browser by an HttpOnly cookie; PKCE (S256) protects the code exchange; the return path must be a path on the frontend. | `mythlab/access/identity.py` |
| Session theft from a database copy | The cookie holds 32 random bytes; the database holds only their SHA-256. Sessions expire after 14 days without use and are deleted on sign-out and account deletion. | `mythlab/access/identity.py` |
| Personal data | Only GitHub user number and login are stored; no scope is requested, no email or token is kept. Client addresses are stored only as salted hashes in short-lived counters. | `mythlab/access/identity.py`, `mythlab/access/quotas.py` |
| Engine abuse | Visitors choose only published profiles; node caps, line caps and a 10-second cap per search per tier; one engine process at a time; a busy engine answers 429 with Retry-After; analyses per minute and per day are counted durably in SQLite. | `app/api/engines.py`, `mythlab/access/quotas.py` |
| Request floods | A per-minute request limit per caller (60 anonymous, 120 signed in), plus Cloudflare edge rules in front. | `app/security.py` |
| Disk exhaustion | Per account: 3 datasets, 50,000 positions each, 200 MB total including uploads, 25 MB per upload; PGN datasets must state `max_games`; request bodies above 4 MB are refused before they are read. | `position_foundry/service.py`, `position_foundry/uploads.py`, `app/security.py` |
| Runaway jobs | Visitor jobs stop after 15 minutes per run (resumable); at most one running and three queued per account; ten job runs per day; jobs are claimed round robin across accounts; memory ceiling, cancellation, checkpoints and stale-job recovery as in Phase 2. | `mythlab/jobs/worker.py`, `mythlab/jobs/queue.py` |
| Malicious uploads | Only `.pgn` and `.pgn.zst`; Zstandard magic number or text content checked; stored under a generated name; written to a `.partial` file and renamed only after all checks pass; parsed by the worker with the existing PGN limits. | `position_foundry/uploads.py` |
| Server details leaking | No server path in any response (path keys removed, absolute paths masked); failed jobs show a reference instead of the error; storage and engine errors are generic; OpenAPI pages are off; uvicorn sends no Server header; unexpected errors return a generic 500. | `app/redaction.py`, `app/main.py`, `mythlab/cli.py` |
| Executable registration | Engine registration does not exist in the public API. Stockfish comes from the image and is registered by the administrator's bootstrap. | `app/api/engines.py`, `mythlab/cli_admin.py` |
| Browser hardening | API responses carry `nosniff`, `no-store`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` and related headers; the frontend's CSP and headers come from `frontend/public/_headers`. | `app/security.py`, `frontend/public/_headers` |

## 4. Deletion and backups

Removing a dataset or upload, or deleting an account, hides it at once and records it in the deletion ledger with `purge_after = request + 7 days`. The worker deletes files and rows when the date passes. Account deletion also signs the user out everywhere and cancels their queued jobs; signing in again before the date allows cancelling.

Backups can contain deleted data. Two copies of the ledger make sure it never returns to service:

1. the `deletion_ledger` table, replicated continuously with the database, and
2. `system/deletion-ledger.jsonl` in the data directory, appended and flushed on every change.

`reapply_ledger` merges every copy it is given with the table and deletes again whatever the newest state says is deleted. The API runs it at every start in public mode; the restore procedure runs it explicitly with every ledger copy available. Backups expire after 30 days, so deleted data is gone from all copies at most 37 days after the request. The privacy notice in the web interface reads both periods from the server's configuration.

## 5. Limits are configuration

Every number in section 3 is a `CHESSMYTHLAB_*` setting (see `deploy/mythlab.env.example`). Engine limits start deliberately low. `mythlab capacity` times real searches with the published profiles on the server and reports how many searches a day the single engine slot can absorb at a chosen utilisation; daily quotas are set from that measurement.

## 6. Known limits of this design

- The per-minute request limiter lives in memory, which is correct for the single API process the server runs. A second API process would need a shared counter.
- SQLite and the data directory live on one VM. Litestream keeps the database recoverable within seconds of the last change. The data directory is copied to R2 once a night (the copy job is set up in Stage C), so a total loss of the VM can lose up to a day of datasets; the database still records which ones existed.
- Analysis caps bound engine time per request, but a sustained flood of anonymous analyses from many addresses can still keep the engine busy; Cloudflare rate-limiting rules on `/api/engines/*/analyse` are the first line of defence.
