#!/usr/bin/env bash
# Chess MythLab | Copyright © 2026 Sumit Suman. All rights reserved.
#
# Resolve the third-party image tags in deploy/.env to digests and write them
# back as name:tag@sha256:..., so later pulls cannot receive different bytes.
#   deploy/pin-images.sh            (run on the server, after reviewing the tags)
# The Chess MythLab image is not touched: its digest comes from the release workflow.
set -euo pipefail
ENV_FILE="${1:-$(dirname "$0")/.env}"
for key in LITESTREAM_IMAGE_REF CLOUDFLARED_IMAGE_REF RCLONE_IMAGE_REF; do
  ref="$(grep -E "^${key}=" "${ENV_FILE}" | cut -d= -f2-)"
  tag="${ref%@*}"
  docker pull --quiet "${tag}" >/dev/null
  digest="$(docker image inspect --format '{{index .RepoDigests 0}}' "${tag}")"
  pinned="${tag}@${digest#*@}"
  sed -i "s|^${key}=.*|${key}=${pinned}|" "${ENV_FILE}"
  echo "${key}=${pinned}"
done
