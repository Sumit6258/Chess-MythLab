# Installation and First Run

This guide installs Chess MythLab 0.3.0 for local use. The application runs entirely on the local machine: a Python API on `127.0.0.1` and a browser interface.

## 1. Requirements

| Tool | Version | Notes |
|---|---|---|
| Python | 3.12 or newer (developed and tested on 3.14) | A native build for the machine's architecture; on Apple silicon, avoid x86_64 Python under Rosetta |
| Node.js | 22.12 or newer, or 24 and newer | Needed to build the web interface |
| uv | Recent release | Recommended for Python environments; `python -m venv` and `pip` also work |
| Git | Any recent release | |
| External drive | Required for the Position Foundry; other features work without it | Holds all bulk data: datasets, imports, trash |
| A UCI chess engine | Optional; needed for engine features | Stockfish is recommended. It is GPL-3.0 software installed separately; Chess MythLab never downloads it |

PyTorch is not needed for 0.3.0. Without an engine, every feature except engine analysis and engine checks works.

## 2. Get the code

```bash
git clone https://github.com/Sumit6258/chess-mythlab.git
cd chess-mythlab
```

## 3. Configure

```bash
cp .env.example .env
```

`.env` is ignored by Git. Set at least:

```bash
CHESSMYTHLAB_DATA_DIR=/absolute/path/to/a/folder/on/the/external/drive
```

On macOS an external drive named `ChessData` is mounted at `/Volumes/ChessData`, so a typical value is `/Volumes/ChessData/chess-mythlab-data`. Create that folder before continuing. Chess MythLab never creates the data folder itself, because a missing folder usually means the drive is not connected.

All variables are listed in [`.env.example`](../../.env.example). Empty values count as "not set".

## 4. Backend

```bash
cd backend
uv venv --python 3.14 .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
uv pip install -e ".[dev]"
```

Without uv:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

Check the environment and initialise the data directory once:

```bash
mythlab diagnose
mythlab storage init
mythlab storage status
```

`mythlab storage init` refuses a folder on the same disk as the repository unless `--allow-same-device` is given, and it refuses a folder that does not exist. It writes a marker file (`.mythlab-datadir.json`) and creates the folder layout described in [ARCHITECTURE.md](../architecture/ARCHITECTURE.md#3-repository-layout).

To keep package caches off the internal disk, set `UV_CACHE_DIR` (or `PIP_CACHE_DIR`) to a folder on the external drive before installing.

## 5. Frontend

```bash
cd ../frontend
npm ci                            # installs the exact versions in package-lock.json
npm run build                     # writes frontend/dist
```

To keep the npm cache on the external drive: `npm config set cache /path/on/external/drive/caches/npm`.

The local build talks to the API on its own origin. A build for a separately hosted API, such as the public site, sets `VITE_API_BASE` to the API's origin at build time (see [DEPLOYMENT.md](DEPLOYMENT.md)).

## 6. Run

From `backend/` with the virtual environment active:

```bash
mythlab serve --worker
```

Open <http://127.0.0.1:8000>. The API serves the built interface from `frontend/dist` and applies database migrations at start-up. API documentation is available at <http://127.0.0.1:8000/docs>.

`--worker` also starts the background worker that generates datasets. Stopping the server (Ctrl+C) stops the worker too: the running job finishes its current unit of work, saves a checkpoint and is marked `interrupted`, ready to resume. The worker can also run on its own in a second terminal with `mythlab worker`, which keeps long jobs running while the API is restarted.

### First dataset

From the Position Foundry page, or from the command line:

```bash
mythlab foundry random --name "Random baseline" --games 1000 --seed 1
mythlab foundry pgn /Volumes/ChessData/chess-mythlab-data/imports/games.pgn.zst --name "Club games" --seed 1
mythlab jobs list
mythlab datasets list
```

Commands without `--now` only queue a job; a worker must be running to process it. `--now` runs the job in the current terminal instead. PGN files can be plain `.pgn` or zstandard-compressed `.pgn.zst`, as published by the Lichess database; compressed files do not need to be unpacked first.

### Engine set-up (optional)

Install Stockfish, register it, then measure it on this machine:

```bash
brew install stockfish                   # or a build from stockfishchess.org, placed anywhere
mythlab engine detect                    # lists existing engine programs; starts nothing
mythlab engine register /opt/homebrew/bin/stockfish
mythlab engine list                      # shows the engine ID
mythlab engine bench ENGINE_ID --now     # speed and memory on this machine, about a minute
mythlab engine check ENGINE_ID --now     # determinism check of the default profile
```

On an Intel Mac, Homebrew installs to `/usr/local/bin/stockfish` instead. Registration records the SHA-256 of the program and creates a `default` profile (200,000 nodes, the configured threads and hash, one line). The same steps are available on the Engines page. A program downloaded by hand may need `chmod +x` and, the first time, approval under System Settings, Privacy and Security.

For interface development with hot reload, run `mythlab serve --reload` in one terminal and `npm run dev` in `frontend/` in another, then open <http://127.0.0.1:5173>. Vite forwards `/api` requests to port 8000.

## 7. Command reference

| Command | Purpose |
|---|---|
| `mythlab version` | Version and copyright |
| `mythlab diagnose [--json] [--no-sizes]` | Hardware, storage and tool report; exits 1 on errors |
| `mythlab storage init [--allow-same-device]` | One-time data-directory set-up |
| `mythlab storage status [--json]` | Data-directory state; exits 1 unless ready |
| `mythlab storage doctor [--json]` | Read-only health check; reports orphaned `.partial` files and never deletes anything |
| `mythlab db upgrade` | Apply database migrations explicitly |
| `mythlab position inspect "<FEN>"` | Validate a FEN and print its ID and features as JSON |
| `mythlab serve [--host] [--port] [--reload] [--worker]` | Run the API (default `127.0.0.1:8000`), optionally with the background worker |
| `mythlab worker [--once]` | Run the background worker; `--once` processes the queue and exits |
| `mythlab foundry pgn PATH --name NAME [--max-games] [--skip-opening-plies] [--per-game] [--min-gap] [--seed] [--now]` | Dataset from a `.pgn` or `.pgn.zst` file |
| `mythlab foundry random --name NAME [--games] [--min-plies] [--max-plies] [--per-game] [--seed] [--now]` | Dataset from random legal play, for tests and baselines |
| `mythlab foundry fen FILE --name NAME [--now]` | Dataset from a file with one FEN per line |
| `mythlab foundry transform SOURCE_ID --name NAME [--transform colour_swap] [--quiet-only] [--quality-min] [--now]` | Constructed dataset derived from an existing one |
| `mythlab jobs list`, `mythlab jobs show JOB_ID` | Job status, progress and worker state |
| `mythlab jobs cancel JOB_ID`, `mythlab jobs resume JOB_ID` | Cancel a job at the next unit boundary; resume an interrupted, cancelled or failed job |
| `mythlab datasets list [--all]`, `mythlab datasets show ID [--stats]` | Datasets, details, manifest and statistics |
| `mythlab datasets export ID OUTPUT [--format fen|csv] [--limit] [--quiet-only] [--quality-min]` | Write positions to a file |
| `mythlab datasets remove ID --yes` | Move a dataset folder to `trash/` on the data drive; nothing is deleted |
| `mythlab engine detect` | List existing engine programs (configured path, `PATH`, usual locations); starts and downloads nothing |
| `mythlab engine register PATH [--name]` | Register an engine program; creates its `default` profile |
| `mythlab engine list [--all]`, `mythlab engine show ID` | Registered engines; details, options, profiles and checks as JSON |
| `mythlab engine profile ID --name NAME [--threads] [--hash] [--nodes \| --depth \| --movetime] [--multipv] [--option NAME=VALUE]` | Create a new profile; profiles are never edited |
| `mythlab engine bench ID [--profile] [--nodes] [--now]` | Benchmark job: speed, start-up time, memory, seconds per evaluation |
| `mythlab engine check ID [--profile] [--repeat] [--now]` | Determinism check job |
| `mythlab engine analyse ID FEN [--profile] [--nodes] [--multipv] [--json]` | Analyse one position, within the interactive caps |
| `mythlab engine log ID [--lines]` | End of the engine's log |
| `mythlab engine retire ID --yes` | Hide an engine from use; profiles and checks are kept |

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `data directory ... does not exist` | The external drive is not mounted, or the folder was not created. Connect the drive and check the path in `.env`. |
| `... is on the same disk as the repository` | `CHESSMYTHLAB_DATA_DIR` points at internal storage. Point it at the external drive. |
| `... is not writable` on macOS | NTFS drives mount read-only on macOS; use APFS or exFAT, or fix folder permissions. |
| `Refusing to write ... to internal storage` | The free-space guard is protecting the internal disk. Free space or lower `CHESSMYTHLAB_MIN_INTERNAL_FREE_GB` deliberately. |
| `Python is an x86_64 build running under Rosetta` | Install a native arm64 Python and recreate `.venv`. |
| The interface shows "Cannot reach the Chess MythLab API" | Start the API with `mythlab serve --worker`. |
| A dataset stays `queued` and the Jobs panel says no worker is running | Start a worker: `mythlab worker`, or restart the API with `mythlab serve --worker`. |
| `Another Chess MythLab worker is already running` | Only one worker per database is allowed. Stop the other worker, or let it process the queue. |
| A job is `interrupted` with "memory ceiling" in its reason | The worker stopped it to protect the machine. Close other applications and resume the job; raise `CHESSMYTHLAB_WORKER_MEMORY_CEILING_MB` only deliberately. |
| A job is `interrupted` with "stopped responding" in its reason | The worker exited without cleanup, for example after a forced quit or sleep. Resume the job; it continues from its last saved part. |
| A dataset is shown as unavailable | Its data directory is not connected, or a different drive is mounted at the configured path. Connect the drive that holds it. |
| Removed datasets still use disk space | Removal only moves the folder to `trash/` inside the data directory. Delete folders there manually once they are no longer needed. |
| "The program at ... has changed since ... was registered" | The engine was upgraded or replaced. Register the path again; it becomes a new engine, and earlier results stay tied to the old binary. Retire the old engine if it is no longer needed. |
| "The engine is in use (...)" | Only one engine runs at a time. Wait for the named job or analysis to finish, or cancel the job. |
| "did not respond as a UCI engine" | The path points to a program that is not a UCI chess engine, or it failed to start. Run it in a terminal and type `uci`; a UCI engine answers with `uciok`. |
| A determinism check fails | Expected for profiles with a time limit or several threads. For a node-limited single-thread profile, keep the result and the engine log: the methodology assumes determinism, so the failure must be investigated before experiments use that profile. |
| An analysis or check reports "time cap" | The search hit the safety cap before its node or depth limit, so the result is not reproducible. Use a smaller limit, or raise `CHESSMYTHLAB_ENGINE_ANALYSE_TIMEOUT_SECONDS` or `CHESSMYTHLAB_ENGINE_JOB_TIMEOUT_SECONDS`. |
| Orphaned `.partial` files reported by `storage doctor` | A write was interrupted (crash or unplugged drive). The previous file, if any, is intact. Inspect the orphan and delete it manually when it is no longer needed. |

---

Copyright © 2026 Sumit Suman. All rights reserved.
