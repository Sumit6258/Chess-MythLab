#!/bin/sh
# Chess MythLab | Copyright © 2026 Sumit Suman. All rights reserved.
#
# Container entry point. The same image runs both services:
#   server  (default) migrate, prepare the engine, then run the API
#   worker  migrate (a no-op when the API already did), then run the background worker
#   <other> run any mythlab command, e.g. "storage init --allow-same-device"
set -eu

case "${1:-server}" in
  server)
    mythlab db upgrade
    if [ "${MYTHLAB_BOOTSTRAP:-1}" = "1" ]; then
      mythlab admin bootstrap
    fi
    exec mythlab serve --host 0.0.0.0 --port 8000
    ;;
  worker)
    mythlab db upgrade
    # Liveness is written to the database (worker_heartbeats), so the API in
    # its own container can report it; the health check reads the same row.
    exec mythlab worker
    ;;
  *)
    exec mythlab "$@"
    ;;
esac
