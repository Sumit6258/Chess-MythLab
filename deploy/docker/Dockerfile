# Chess MythLab | Copyright © 2026 Sumit Suman. All rights reserved.
#
# One image for the public server's API and worker services. Build from the
# repository root:
#   docker build -f deploy/docker/Dockerfile -t chess-mythlab-api:<tag> .
#
# Licensing: this image contains python-chess and Stockfish, both GPL-3.0.
# It is built for the owner's own server and kept in a private registry; it is
# not distributed. Publishing it would bring GPL distribution obligations
# (see docs/legal/THIRD_PARTY_AUDIT.md). Required notices are kept inside the
# image: Python packages keep their licence files in site-packages, Debian
# keeps /usr/share/doc/*/copyright, and Chess MythLab's own notices are in
# /usr/share/doc/chess-mythlab/.

ARG PYTHON_IMAGE=python:3.14-slim-trixie

# ---------------------------------------------------------------- build stage
FROM ${PYTHON_IMAGE} AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY backend/requirements/server.lock.txt /tmp/requirements.txt
# Every package is pinned to an exact version and verified against its SHA-256.
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --require-hashes --no-deps --only-binary=:all: -r /tmp/requirements.txt

# ---------------------------------------------------------------- runtime stage
FROM ${PYTHON_IMAGE} AS runtime

# Stockfish from Debian: a pinned package version, signature-checked by apt.
# The application never downloads executables; the engine is part of the image
# the administrator builds and is registered by its SHA-256 at start-up.
ARG STOCKFISH_DEB_VERSION=17-1
RUN apt-get update \
    && apt-get install -y --no-install-recommends "stockfish=${STOCKFISH_DEB_VERSION}" \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 mythlab \
    && useradd --system --uid 10001 --gid mythlab --home-dir /srv/mythlab --no-create-home \
       --shell /usr/sbin/nologin mythlab \
    && install -d -o mythlab -g mythlab /srv/mythlab /srv/mythlab/var /srv/mythlab/data

COPY --from=build /opt/venv /opt/venv
COPY backend/app /app/backend/app
COPY backend/mythlab /app/backend/mythlab
COPY backend/migrations /app/backend/migrations
COPY LICENSE.md THIRD_PARTY_NOTICES.md /usr/share/doc/chess-mythlab/
COPY --chmod=0755 deploy/docker/entrypoint.sh /usr/local/bin/mythlab-entrypoint
RUN printf '#!/bin/sh\nexec /opt/venv/bin/python -m mythlab.cli "$@"\n' > /usr/local/bin/mythlab \
    && chmod 0755 /usr/local/bin/mythlab

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app/backend \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CHESSMYTHLAB_MODE=public \
    CHESSMYTHLAB_DB_PATH=/srv/mythlab/var/mythlab.db \
    CHESSMYTHLAB_SCRATCH_DIR=/srv/mythlab/var/scratch \
    CHESSMYTHLAB_DATA_DIR=/srv/mythlab/data \
    CHESSMYTHLAB_STOCKFISH_PATH=/usr/games/stockfish

USER mythlab
WORKDIR /srv/mythlab
EXPOSE 8000
# Health checks are defined per service in deploy/docker-compose.yml: the API
# answers /api/health, the worker reports its database heartbeat.
ENTRYPOINT ["mythlab-entrypoint"]
CMD ["server"]

# No org.opencontainers.image.source label: GHCR links a package to the
# repository named there, and a package linked to a public repository can
# inherit public visibility. The package must stay private (owner decision 12).
LABEL org.opencontainers.image.title="Chess MythLab API" \
      org.opencontainers.image.authors="Sumit Suman" \
      org.opencontainers.image.vendor="Sumit Suman" \
      org.opencontainers.image.licenses="LicenseRef-AllRightsReserved AND GPL-3.0-or-later AND GPL-3.0-only" \
      org.opencontainers.image.description="Chess MythLab API and worker. Copyright © 2026 Sumit Suman. All rights reserved. Contains third-party components under their own licences."
