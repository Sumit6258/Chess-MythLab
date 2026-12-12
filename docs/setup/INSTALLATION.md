# Installation and First Run

This guide installs Chess MythLab 0.1.0 for local use. The application runs entirely on the local machine: a Python API on `127.0.0.1` and a browser interface.

## 1. Requirements

| Tool | Version | Notes |
|---|---|---|
| Python | 3.12 or newer (developed and tested on 3.14) | A native build for the machine's architecture; on Apple silicon, avoid x86_64 Python under Rosetta |
| Node.js | 22.12 or newer, or 24 and newer | Needed to build the web interface |
| uv | Recent release | Recommended for Python environments; `python -m venv` and `pip` also work |
| Git | Any recent release | |
| External drive | Optional for 0.1.0, required from the Position Foundry onwards | Holds all bulk data |

Stockfish and PyTorch are not needed for 0.1.0.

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

## 6. Run

From `backend/` with the virtual environment active:

```bash
mythlab serve
```

Open <http://127.0.0.1:8000>. The API serves the built interface from `frontend/dist` and applies database migrations at start-up. API documentation is available at <http://127.0.0.1:8000/docs>.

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
| `mythlab serve [--host] [--port] [--reload]` | Run the API (default `127.0.0.1:8000`) |

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `data directory ... does not exist` | The external drive is not mounted, or the folder was not created. Connect the drive and check the path in `.env`. |
| `... is on the same disk as the repository` | `CHESSMYTHLAB_DATA_DIR` points at internal storage. Point it at the external drive. |
| `... is not writable` on macOS | NTFS drives mount read-only on macOS; use APFS or exFAT, or fix folder permissions. |
| `Refusing to write ... to internal storage` | The free-space guard is protecting the internal disk. Free space or lower `CHESSMYTHLAB_MIN_INTERNAL_FREE_GB` deliberately. |
| `Python is an x86_64 build running under Rosetta` | Install a native arm64 Python and recreate `.venv`. |
| The interface shows "Cannot reach the Chess MythLab API" | Start the API with `mythlab serve`. |
| Orphaned `.partial` files reported by `storage doctor` | A write was interrupted (crash or unplugged drive). The previous file, if any, is intact. Inspect the orphan and delete it manually when it is no longer needed. |

---

Copyright © 2026 Sumit Suman. All rights reserved.
