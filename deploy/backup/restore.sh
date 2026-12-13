#!/usr/bin/env bash
# Chess MythLab | Copyright © 2026 Sumit Suman. All rights reserved.
#
# Restore from the nightly backup (not Litestream) into this server's folders.
#   deploy/backup/restore.sh <YYYY-MM-DD>
# The stack must be stopped (docker compose down). Steps:
#   1. download that day's database snapshot, verify hash and integrity, install it
#   2. download data/current into the data directory and verify it against
#      that day's manifest (files added after that day are reported, not removed)
#   3. reapply the deletion ledger, so nothing deleted comes back
# Litestream's point-in-time restore is the first choice when it is available;
# this path exists for when it is not (DEPLOYMENT.md, "Restore").
set -euo pipefail

DAY="${1:?usage: restore.sh YYYY-MM-DD}"
DEPLOY_DIR="${DEPLOY_DIR:-/opt/chess-mythlab/deploy}"
COMPOSE="${COMPOSE:-docker compose --project-directory ${DEPLOY_DIR} -f ${DEPLOY_DIR}/docker-compose.yml}"
MYTHLAB="${MYTHLAB:-${COMPOSE} run --rm --no-deps api}"
RCLONE="${RCLONE:-${COMPOSE} run --rm --no-deps backup-restore}"
REMOTE="${REMOTE:-r2:${BACKUP_BUCKET:?set BACKUP_BUCKET in deploy/backup.env}}"
DATA_DIR="${DATA_DIR:-/srv/mythlab/data}"
SNAPSHOT_DIR="${SNAPSHOT_DIR:-/srv/mythlab/var/backups}"
RESTORE_DIR="${SNAPSHOT_DIR}/restore-${DAY}"

log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*"; }

log "1/3 database snapshot of ${DAY}"
${RCLONE} copy "${REMOTE}/db-snapshots/${DAY}" "${RESTORE_DIR}"
snapshot="$(${RCLONE} lsf "${REMOTE}/db-snapshots/${DAY}" --include 'mythlab-*.db.zst' | sort | tail -n 1)"
[ -n "${snapshot}" ] || { echo "no snapshot for ${DAY}" >&2; exit 1; }
${MYTHLAB} backup restore-db "${RESTORE_DIR}/${snapshot}" --force

log "2/3 data directory"
${RCLONE} copy "${REMOTE}/manifests/${DAY}" "${RESTORE_DIR}"
${RCLONE} copy "${REMOTE}/data/current" "${DATA_DIR}"
manifest="$(${RCLONE} lsf "${REMOTE}/manifests/${DAY}" --include 'data-manifest-*.sha256' | sort | tail -n 1)"
if ! ${MYTHLAB} backup verify-data "${RESTORE_DIR}/${manifest}" --root "${DATA_DIR}"; then
  echo "Some files differ from the ${DAY} manifest: they changed after that night or are in data/history/." >&2
  echo "Files changed later can be taken from ${REMOTE}/data/history/<later date>/." >&2
fi

log "3/3 deletion ledger"
# reapply reads the restored data directory's ledger file and the restored
# database's ledger table, newest state wins. Pass extra copies with --ledger.
${MYTHLAB} deletions reapply
log "done. Start the stack with: docker compose up -d"
