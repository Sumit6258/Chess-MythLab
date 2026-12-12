#!/bin/sh
# Chess MythLab | Copyright © 2026 Sumit Suman. All rights reserved.
#
# Container entry point.
#   server  (default) migrate, prepare the engine, then run the API with the worker
#   <other> run any mythlab command, e.g. "storage init --allow-same-device"
set -eu

case "${1:-server}" in
  server)
    mythlab db upgrade
    if [ "${MYTHLAB_BOOTSTRAP:-1}" = "1" ]; then
      mythlab admin bootstrap
    fi
    # One process tree: the API and its worker share the PID namespace that
    # the worker liveness check relies on. The worker is restarted if it dies.
    exec mythlab serve --host 0.0.0.0 --port 8000 --worker
    ;;
  *)
    exec mythlab "$@"
    ;;
esac
