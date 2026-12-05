# The server needs two workspace members - the agents package and its own - so
# the build context is the repository root rather than this directory. The
# other members' `pyproject.toml` files are copied because uv has to see the
# whole workspace to resolve the lock; their sources are not, because
# `--package meeting-server` never builds them.
FROM python:3.12-slim

# git for the memory journal (design_memory.md M1): every change to a memory
# tree is a commit naming who made it. Without git on the PATH the workspace
# tool quietly writes no journal, so the history a person reads is missing.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

WORKDIR /app

# Install into the image's own Python rather than a virtualenv, so the
# entry point works without an activation step.
ENV UV_PROJECT_ENVIRONMENT=/usr/local

COPY pyproject.toml uv.lock ./
COPY services/meeting-service/pyproject.toml services/meeting-service/
COPY services/location-service/pyproject.toml services/location-service/
COPY services/nomnom-service/pyproject.toml services/nomnom-service/
COPY agents/pyproject.toml agents/
COPY agents/src agents/src
COPY server/pyproject.toml server/
COPY server/src server/src

RUN uv sync --frozen --no-dev --package meeting-server

# The catalog travels with the image; URLs and keys stay in the environment as
# ${VAR} placeholders, resolved when a team is built (design_akgents.md §3).
COPY agents/catalog ./catalog

# The commit this image was built from, for /platform/version and every team's
# TeamStarted (design_versioning.md R7). The build context has no .git, so the
# Makefile passes it in; empty means unknown.
ARG GIT_COMMIT=
ENV GIT_COMMIT=${GIT_COMMIT}

ENV CATALOG_PATH=/app/catalog
ENV EVENT_STORE_PATH=/data/events
ENV WORKSPACES_ROOT=/data/workspaces
VOLUME ["/data"]

EXPOSE 8200

CMD ["python", "-m", "meeting_server.app"]
