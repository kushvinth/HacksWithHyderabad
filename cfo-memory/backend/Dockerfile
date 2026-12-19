# syntax=docker/dockerfile:1
# CFO-Memory backend (FastAPI) + the static MANI UI served at /app.
# Build context is cfo-memory/ so ../ui can be copied:  docker build -f backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UI_DIR=/app/ui \
    PORT=8000 \
    WORKERS=2 \
    DB_AUTO_MIGRATE=true \
    FORWARDED_ALLOW_IPS=*

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app

COPY --chown=app:app backend/pyproject.toml backend/alembic.ini ./
COPY --chown=app:app backend/alembic ./alembic
COPY --chown=app:app backend/app ./app
COPY --chown=app:app ui ./ui

USER app

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health', timeout=4)" || exit 1

# Migrate first (set DB_AUTO_MIGRATE=false to skip, e.g. when a release job owns migrations),
# then serve. --proxy-headers trusts X-Forwarded-* from FORWARDED_ALLOW_IPS (narrow it in prod).
CMD ["sh", "-c", "if [ \"${DB_AUTO_MIGRATE:-true}\" != \"false\" ]; then alembic upgrade head || exit 1; fi; exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT}\" --workers \"${WORKERS}\" --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS}\""]
