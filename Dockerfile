# BroadcastFlow public demo image (roadmap F3): the built frontend plus the
# API in one container, in demo mode. It contains no Chrome, so it can never
# drive WhatsApp: the real, local app runs on your own computer instead
# (see the README), because it needs a logged-in WhatsApp Web session.
#
#   docker build -t broadcastflow .
#   docker run -p 8000:8000 \
#     -e ALLOWED_HOSTS='["localhost"]' -e FRONTEND_ORIGIN=http://localhost:8000 \
#     broadcastflow

# --- 1. Build the frontend ------------------------------------------------------
FROM node:24-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
# The npm version the lockfile was made with (as in CI); newer npm rejects it.
RUN npm install -g npm@11.6.2 --no-audit --no-fund && npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- 2. Run the API, serving the built frontend ---------------------------------
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/app ./app
# The same layout as the repository, where the API looks for the build.
COPY --from=frontend /app/frontend/dist /app/frontend/dist

# Demo mode can't send (the dry-run sender is forced), which is what makes
# accepting connections from outside the container acceptable here. Set
# ALLOWED_HOSTS and FRONTEND_ORIGIN to the address visitors use.
ENV APP_MODE=demo \
    SENDER=dry_run \
    DRY_RUN_FAILURE_RATE=0.1 \
    MESSAGE_DELAY_SECONDS=1 \
    ALLOW_REMOTE=true \
    DB_PATH=/data/broadcastflow.db \
    PORT=8000

# Run as an unprivileged user; /data holds the SQLite file (mount a volume
# there to keep it, though the demo deletes data after an hour anyway).
RUN useradd --create-home --uid 10001 app && mkdir /data && chown app /data
USER app
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health', timeout=4)"

# Exactly one worker process: sending is coordinated inside the process (one
# sender, one campaign at a time, an in-process lock), so a second worker
# would break those guarantees. PORT is set by hosts such as Render.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\" --workers 1"]
