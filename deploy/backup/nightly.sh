#!/usr/bin/env bash
# Chess MythLab | Copyright © 2026 Sumit Suman. All rights reserved.
#
# Nightly backup, independent of Litestream. Run by mythlab-backup.timer on the
# server (deploy/systemd/), or by hand. Steps:
#   1. database snapshot: SQLite online backup, integrity_check, zstd, SHA-256
#   2. SHA-256 manifest of the data directory
#   3. rclone: mirror the data directory to data/current; files changed or
#      deleted since last night move to data/history/<date>/
#   4. rclone: upload the snapshot and manifest under dated prefixes
#   5. integrity: rclone check of data/current against the local data directory,
#      and a re-download of tonight's snapshot verified against its hash
#   6. retention: dated prefixes older than RETENTION_DAYS are removed from R2;
#      local snapshot files older than LOCAL_KEEP_DAYS are pruned
# Any failure stops the run with a non-zero exit, so systemd records it, and no
# success marker is written.
#
# The commands are variables so the same script runs in the CI backup drill
# with a plain rclone binary and a local "remote" (see .github/workflows/container.yml).
set -euo pipefail

DEPLOY_DIR="${DEPLOY_DIR:-/opt/chess-mythlab/deploy}"
COMPOSE="${COMPOSE:-docker compose --project-directory ${DEPLOY_DIR} -f ${DEPLOY_DIR}/docker-compose.yml}"
MYTHLAB="${MYTHLAB:-${COMPOSE} exec -T api mythlab}"
RCLONE="${RCLONE:-${COMPOSE} run --rm --no-deps backup}"
REMOTE="${REMOTE:-r2:${BACKUP_BUCKET:?set BACKUP_BUCKET in deploy/backup.env}}"
DATA_DIR="${DATA_DIR:-/srv/mythlab/data}"            # as seen by the containers
SNAPSHOT_DIR="${SNAPSHOT_DIR:-/srv/mythlab/var/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"               # = CHESSMYTHLAB_BACKUP_RETENTION_DAYS
LOCAL_KEEP_DAYS="${LOCAL_KEEP_DAYS:-7}"
TODAY="$(date -u +%Y-%m-%d)"

log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*"; }

log "1/6 database snapshot"
snapshot_line="$(${MYTHLAB} backup db --output "${SNAPSHOT_DIR}")"
snapshot_path="${snapshot_line%%  *}"
snapshot_name="$(basename "${snapshot_path}")"
log "    ${snapshot_line}"

log "2/6 data manifest"
stamp="${snapshot_name#mythlab-}"
stamp="${stamp%.db.zst}"
manifest_path="${SNAPSHOT_DIR}/data-manifest-${stamp}.sha256"
log "    $(${MYTHLAB} backup manifest --root "${DATA_DIR}" --output "${manifest_path}")"

log "3/6 mirror the data directory"
${RCLONE} sync "${DATA_DIR}" "${REMOTE}/data/current" \
  --backup-dir "${REMOTE}/data/history/${TODAY}" \
  --exclude "scratch/**" --exclude "*.partial" --exclude "*.tmp" \
  --fast-list --transfers 4 --checkers 8

log "4/6 upload snapshot and manifest"
${RCLONE} copy "${SNAPSHOT_DIR}" "${REMOTE}/db-snapshots/${TODAY}" \
  --include "${snapshot_name}" --include "${snapshot_name}.sha256"
${RCLONE} copy "${SNAPSHOT_DIR}" "${REMOTE}/manifests/${TODAY}" \
  --include "$(basename "${manifest_path}")"

log "5/6 integrity checks"
${RCLONE} check "${DATA_DIR}" "${REMOTE}/data/current" --one-way \
  --exclude "scratch/**" --exclude "*.partial" --exclude "*.tmp"
${RCLONE} check "${SNAPSHOT_DIR}" "${REMOTE}/db-snapshots/${TODAY}" --one-way --download \
  --include "${snapshot_name}" --include "${snapshot_name}.sha256"

log "6/6 retention (${RETENTION_DAYS} days in R2, ${LOCAL_KEEP_DAYS} days locally)"
cutoff="$(date -u -d "${RETENTION_DAYS} days ago" +%Y-%m-%d)"
for prefix in data/history db-snapshots manifests; do
  for dir in $(${RCLONE} lsf --dirs-only "${REMOTE}/${prefix}" 2>/dev/null || true); do
    day="${dir%/}"
    if [[ "${day}" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ && "${day}" < "${cutoff}" ]]; then
      log "    removing ${prefix}/${day}"
      ${RCLONE} purge "${REMOTE}/${prefix}/${day}"
    fi
  done
done
${MYTHLAB} backup prune --dir "${SNAPSHOT_DIR}" --keep-days "${LOCAL_KEEP_DAYS}"

log "done: ${snapshot_name}"
