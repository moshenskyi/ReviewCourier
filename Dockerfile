# syntax=docker/dockerfile:1.7
FROM node:26-alpine AS assets

WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY app/templates ./app/templates
COPY app/static/css/input.css ./app/static/css/input.css
RUN npm run build:css

FROM python:3.13-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build
COPY pyproject.toml requirements.lock README.md ./
COPY app ./app
RUN python -m pip wheel --wheel-dir /wheels --requirement requirements.lock \
    && python -m pip wheel --wheel-dir /wheels --no-deps .

FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright \
    PATH=/opt/venv/bin:$PATH \
    REVIEWCOURIER_ENV=production

RUN groupadd --system reviewcourier \
    && useradd --system --gid reviewcourier --home-dir /app reviewcourier \
    && python -m venv /opt/venv

COPY --from=builder /wheels /wheels
RUN python -m pip install --no-cache-dir /wheels/* \
    && python -m playwright install --with-deps chromium \
    && chmod -R a+rX /opt/playwright \
    && rm -r /wheels \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --chown=reviewcourier:reviewcourier alembic.ini wsgi.py ./
COPY --chown=reviewcourier:reviewcourier app ./app
COPY --from=assets --chown=reviewcourier:reviewcourier /build/app/static/css/app.css ./app/static/css/app.css
COPY --chown=reviewcourier:reviewcourier migrations ./migrations

USER reviewcourier
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; port = os.environ.get('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health/live', timeout=2)"]

CMD ["sh", "-c", "gunicorn --bind=0.0.0.0:${PORT:-8000} --workers=2 --threads=4 --timeout=30 --no-control-socket --access-logfile=- --error-logfile=- wsgi:app"]
