#!/usr/bin/env bash
# Chess MythLab | Copyright © 2026 Sumit Suman. All rights reserved.
#
# Backup and restore drill without Docker or R2: runs nightly.sh and restore.sh
# with the mythlab CLI and a real rclone binary against a local folder used as
# the remote. Used by CI (.github/workflows/ci.yml, job "backup-drill"); can be
# run on any machine with mythlab and rclone installed:
#   deploy/backup/drill.sh /tmp/mythlab-drill
set -euo pipefail

WORK="${1:?usage: drill.sh WORK_DIR}"
HERE="$(cd "$(dirname "$0")" && pwd)"
rm -rf "${WORK}" && mkdir -p "${WORK}/live/var" "${WORK}/live/data" "${WORK}/remote" "${WORK}/restored/var" "${WORK}/restored/data"

export RCLONE_CONFIG_DRILL_TYPE=local
export RCLONE="${RCLONE:-rclone}" REMOTE="drill:${WORK}/remote"
export CHESSMYTHLAB_MODE=public CHESSMYTHLAB_ALLOWED_ORIGINS=http://localhost:5173
export CHESSMYTHLAB_FRONTEND_URL=http://localhost:5173 CHESSMYTHLAB_PUBLIC_API_URL=http://localhost:8000
export CHESSMYTHLAB_MIN_INTERNAL_FREE_GB=0.5 CHESSMYTHLAB_WARN_INTERNAL_FREE_GB=0.5
export CHESSMYTHLAB_MIN_EXTERNAL_FREE_GB=0.5 CHESSMYTHLAB_WARN_EXTERNAL_FREE_GB=0.5

live() {
  CHESSMYTHLAB_DB_PATH="${WORK}/live/var/mythlab.db" CHESSMYTHLAB_DATA_DIR="${WORK}/live/data" \
  CHESSMYTHLAB_SCRATCH_DIR="${WORK}/live/var/scratch" mythlab "$@"
}
restored() {
  CHESSMYTHLAB_DB_PATH="${WORK}/restored/var/mythlab.db" CHESSMYTHLAB_DATA_DIR="${WORK}/restored/data" \
  CHESSMYTHLAB_SCRATCH_DIR="${WORK}/restored/var/scratch" mythlab "$@"
}
export -f live restored
export WORK

echo "== live server with one curated dataset"
live db upgrade
live storage init --allow-same-device
printf '%s\n' "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1" \
  "8/5pk1/6p1/3R4/5P2/6PK/r7/8 b - - 0 45" > "${WORK}/positions.fen"
live foundry fen "${WORK}/positions.fen" --name "Drill sample" --now \
  --source-name "drill" --licence CC0-1.0
mkdir -p "${WORK}/remote/db-snapshots/2020-01-01"   # an expired day that retention must remove
echo old > "${WORK}/remote/db-snapshots/2020-01-01/old.txt"

echo "== nightly backup"
MYTHLAB="live" DATA_DIR="${WORK}/live/data" SNAPSHOT_DIR="${WORK}/live/var/backups" \
  "${HERE}/nightly.sh"
test ! -e "${WORK}/remote/db-snapshots/2020-01-01" || { echo "retention did not run" >&2; exit 1; }

echo "== restore into an empty server"
DAY="$(date -u +%Y-%m-%d)"
MYTHLAB="restored" DATA_DIR="${WORK}/restored/data" SNAPSHOT_DIR="${WORK}/restored/var/backups" \
  "${HERE}/restore.sh" "${DAY}"

echo "== the restored server matches"
live datasets list > "${WORK}/live.txt"
restored datasets list > "${WORK}/restored.txt"
diff "${WORK}/live.txt" "${WORK}/restored.txt"
manifest="$(ls "${WORK}/live/var/backups"/data-manifest-*.sha256 | tail -n 1)"
restored backup verify-data "${manifest}" --root "${WORK}/restored/data"
echo "drill passed"
