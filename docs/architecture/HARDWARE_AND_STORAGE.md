# Hardware Target, Storage Layout and Resource Budgets

Status: Updated for version 0.3.0. Sizes marked "measured" were recorded on the dependency set of the version named in the row; sizes marked "estimate" are planning figures to be replaced by measurements in the phase that introduces them.

## 1. Reference hardware

Chess MythLab is designed to run a complete research workflow on a modest laptop. The reference target is:

| Resource | Target | Design consequence |
|---|---|---|
| RAM | 8 GB | The operating system and a browser already use a large share. The application, the engine and training must fit in the remainder, together. |
| Internal storage | Limited: about 7 GB available to the project | Source code, environments and the metadata database must fit with headroom for the operating system. Nothing bulky lives here. |
| External storage | Large HDD (hundreds of GB) | All bulk data lives here. HDDs are fast for large sequential reads and slow for many small random reads. |
| GPU | None required | CPU-only PyTorch. Model and dataset sizes are chosen for CPU training in minutes to hours. |
| Compute | General-purpose CPU | One engine thread by default; no parallel engine pools. |

These are requirements, not tuning targets. A feature that cannot run within them is redesigned or deferred.

The primary development platform is macOS on a recent Python (3.14 at the time of writing). The code is cross-platform; macOS-specific behaviour is called out below where it matters.

## 2. Internal storage budget

| Item | Size | Status | Notes |
|---|---|---|---|
| Git repository (source and documentation) | under 10 MB | measured | Data and checkpoints are never committed |
| Python environment, version 0.1.0 dependencies including development tools | about 150 MB | measured | FastAPI, SQLAlchemy, Alembic, python-chess, psutil, pytest, Hypothesis, Ruff, mypy |
| Additional packages in version 0.2.0 | about 200 MB | measured (Linux wheels) | Polars about 175 MB, zstandard about 22 MB; the whole 0.2.0 environment measured 350 MB. macOS wheel sizes differ slightly |
| `frontend/node_modules` | about 160 MB | measured | React, Vite, TypeScript, react-chessboard, Vitest, jsdom, fonts |
| Rest of the scientific stack (NumPy, SciPy, scikit-learn, Matplotlib) | 0.3 to 0.6 GB | estimate | Installed only by the phases that need each package |
| PyTorch | 0.3 to 1.0 GB | estimate | macOS wheels contain no CUDA libraries and sit at the low end of this range |
| Playwright with one browser | 0.3 to 0.6 GB | estimate | Phase 8; one browser only |
| SQLite metadata database | under 200 MB target | grows slowly | Bulk rows go to Parquet on the HDD |
| Scratch directory | capped at 1 GB by default | as needed | `CHESSMYTHLAB_MAX_SCRATCH_GB` |
| Engine logs | at most about 1.5 MB per engine | capped | 512 KB per file, two backups; next to the database |
| Stockfish (user-installed, not part of the project) | 40 to 100 MB | measured (Debian build: 40 MB) | Installed through Homebrew or by hand; never downloaded by Chess MythLab |
| **Total at full stack** | **about 2 to 3.5 GB** | | Fits within 7 GB with the reserves below |

Rules that keep the budget:

1. Dependencies are installed phase by phase, not all at once.
2. Package download caches can live on the external drive, because they are only read at install time:
   - uv: `UV_CACHE_DIR=<data dir>/caches/uv`
   - pip: `PIP_CACHE_DIR=<data dir>/caches/pip`, or `pip install --no-cache-dir`
   - npm: `npm config set cache <data dir>/caches/npm`
3. The Python environment and `node_modules` stay on internal storage. Running interpreters, imports and Vite from an HDD makes every start slow.
4. A storage guard (`mythlab.storage.guard`) checks every planned write to internal storage and refuses it if less than `CHESSMYTHLAB_MIN_INTERNAL_FREE_GB` (default 2 GB) would remain. `mythlab diagnose` warns below `CHESSMYTHLAB_WARN_INTERNAL_FREE_GB` (default 3 GB).

## 3. RAM budget (estimates)

| Consumer | Target | Control |
|---|---|---|
| Operating system, desktop, browser with the app open | 3 to 4 GB | Outside the project's control; assumed |
| FastAPI process | under 250 MB | No PyTorch import, paginated queries |
| Worker process, excluding engine and training | under 300 MB; 264 MB peak measured while generating 119,764 positions | Streaming I/O, 50,000-row part buffer, enforced memory ceiling |
| Stockfish | about 128 MB hash plus about 150 MB; 277 MB peak measured for Stockfish 16 at `Hash=128` | `Hash=128`, `Threads=1` defaults; profiles capped at `CHESSMYTHLAB_ENGINE_MAX_HASH_MB` (1,024 by default) |
| Dataset queries (Polars, inside the API process) | small; lazy scans read only the needed columns | Keyset pages of at most 200 rows, exports streamed in batches |
| Training run, when active | 1.5 GB cap | Packed dataset, bounded batches, `num_workers=0` |
| Vite development server | 200 to 400 MB | Development only; production serves static files from the API process |

The worker runs one job at a time, so dataset generation, engine analysis and training never compete for memory. It samples its own resident memory between units of work and, if `CHESSMYTHLAB_WORKER_MEMORY_CEILING_MB` (default 1,500) is crossed, stops the job at the next safe point as `interrupted`, with the reason recorded; the job can be resumed after memory is freed. The peak is stored on the job and shown in the interface.

## 4. Rules that follow from the constraints

### Memory
- Never load a whole PGN collection, dataset or result table into memory. PGN is read game by game (`mythlab.chess.iter_games`); Parquet is read by row group; API lists are paginated.
- Every producer-consumer pipeline uses a bounded buffer with an explicit size.
- No multiprocessing pools by default.
- PyTorch `DataLoader(num_workers=0)`.

### Batch size
Memory in MythNet training is dominated by how the dataset is held, not by batch size. One position encoded for the planned MLP is about 3 KB as float32, so even a batch of 1,024 is about 3 MB. Datasets are therefore stored as packed bitboards (12 × 64-bit integers, 96 bytes per position) and unpacked one batch at a time.

Batch size is chosen by measurement. Training starts at a batch size of 8; a probe command (`mythlab ml probe-batch`, Phase 7) runs forward and backward passes at increasing sizes, records peak memory and step time, and recommends the largest size whose peak stays under the training cap. The measured values are written into the model card.

### Stockfish
- Defaults: `Threads=1`, `Hash=128`, configurable per engine profile.
- One engine process at a time, enforced across the API and the worker by a file lock (`engine.lock` next to the database).
- Analysis is cancellable between positions and resumable from stored results.
- Recorded per run: engine `id name`, binary SHA-256, all UCI options sent, limit type and value, and the depth, nodes and time reported for each evaluation.

### MythNet
- CPU-only PyTorch is the supported baseline.
- Order: baselines (linear model, gradient boosting), then a small MLP, then a small CNN only if results justify it.
- Checkpoints: one rolling `last.pt` replaced atomically each epoch, plus `best.pt` when validation improves; stored on the external drive.
- Recorded per run: wall time, peak resident memory, dataset rows and bytes, parameter count, checkpoint size.

### External HDD
- Few large files: Parquet part files of roughly 100 to 500 MB with row groups of roughly 64 to 128 MB, zstd-compressed.
- Raw imports stay compressed (`.pgn.zst`) and are decompressed as a stream, never to disk.
- The active training shard is copied to the internal scratch directory only when the storage guard allows it; otherwise it is read sequentially from the HDD.
- Write order is files first, manifest second, database row last, so a disconnected drive mid-job leaves metadata intact (see [ARCHITECTURE.md](ARCHITECTURE.md#41-mythlabstorage-the-data-dir-contract)).

## 5. macOS notes

| Topic | Behaviour |
|---|---|
| Mount points | External volumes appear under `/Volumes/<name>`. When a drive is unplugged its folder normally disappears. The data directory is still only trusted when its marker file is present, which also covers renamed volumes and other operating systems. |
| Durability | `fsync` on macOS does not force data out of the drive's own cache. Atomic writes therefore use `fcntl(F_FULLFSYNC)` once per file, falling back to `fsync` on filesystems that reject it. |
| exFAT and FAT drives | macOS writes `._*` AppleDouble files beside regular files. `mythlab storage doctor` counts and ignores them. |
| NTFS drives | Mounted read-only by default; `mythlab storage status` reports the data directory as not writable. |
| Spotlight | Indexing large dataset folders wastes I/O. The data folder can be excluded under System Settings, Spotlight, Search Privacy. |
| Rosetta | An x86_64 Python running on Apple silicon works but is markedly slower. `mythlab diagnose` reports it. |

## 6. Compute budget (estimates, to be measured)

`mythlab engine bench` (implemented in 0.3.0) measures speed and memory on the machine in use and reports seconds per evaluation at 50,000, 200,000 and 1,000,000 nodes; its result replaces these planning figures. On the development machine (Linux, 2 cores, Debian's Stockfish 16 build) it measured 618,000 nodes per second with one thread, 0.32 s per 200,000-node evaluation and a 138 ms engine start-up. The reference Mac has not been benchmarked yet.

| Work | Assumption | Estimate |
|---|---|---|
| One static evaluation | 200,000 nodes at 0.5 to 1.5 million nodes/s on one thread | about 0.15 to 0.4 s |
| Bishop-pair experiment, 1,000 position triples | 3,000 evaluations | about 8 to 20 minutes |
| One engine-versus-engine game | 20,000 nodes per move, about 80 plies | a few seconds |
| 1,000 colour-swapped game pairs | 2,000 games | 1 to 3 hours |

Labelling hundreds of thousands of positions locally is the most expensive step in the roadmap. A filtered subset of the Lichess CC0 evaluation file can serve as MythNet training labels (provenance: mixed Stockfish versions and depths, computed in browsers). Controlled experiments always use a local engine with a fixed, recorded profile.

## 7. Diagnostics command

`mythlab diagnose` (implemented) prints a report, or JSON with `--json`, and exits with status 1 if any finding is an error. It runs without PyTorch or Stockfish installed and reports their absence as information. `--no-sizes` skips folder-size measurement.

Reported fields:

- Operating system name, version and architecture; whether Python runs under Rosetta (macOS)
- Python version, implementation, executable and whether a virtual environment is active
- CPU model, logical and physical core counts
- Total and available RAM
- Internal storage: free and total space for the repository disk and the database disk
- Data directory: configuration, marker state, writability, free and total space, and whether it sits on a different device from the repository
- Sizes of the Python environment, `frontend/node_modules`, the SQLite files and the scratch directory
- PyTorch: installed or not, version, CUDA and MPS availability, intra-op threads
- Stockfish: configured path, whether it completes the UCI handshake, `id name`, configured `Threads` and `Hash`
- Syzygy: configured path and number of WDL and DTZ table files
- Verdict: errors, warnings and notes, each tied to a measured value

The same report is available at `GET /api/system/diagnostics` and on the System status page of the web interface.

---

Copyright © 2026 Sumit Suman. All rights reserved.
