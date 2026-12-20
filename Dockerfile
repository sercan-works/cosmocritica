# syntax=docker/dockerfile:1.7
# Cosmo Critica — production image.
#   docker build -t cosmocritica .
#   docker run --env-file .env.prod -p 8000:8000 cosmocritica
# Release steps (run once per deploy, same image):
#   docker run --env-file .env.prod cosmocritica python manage.py migrate   # also seeds the KB
#   docker run --env-file .env.prod cosmocritica python manage.py seed_themes
#   docker run --env-file .env.prod cosmocritica python manage.py seed_legal

# --- 1. Frontend: Tailwind, esbuild, self-hosted fonts --------------------------------------
FROM node:22-slim AS assets
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY tsconfig.json ./
COPY frontend ./frontend
# Tailwind scans templates and Python sources for class names.
COPY templates ./templates
COPY cosmocritica ./cosmocritica
RUN npm run build && npx tsc --noEmit

# --- 2. NASA JPL ephemeris (pinned by SHA-256, cached by Docker) ----------------------------
FROM scratch AS ephemeris
ADD --checksum=sha256:c1c7feeab882263fc493a9d5a5b2ddd71b54826cdf65d8d17a76126b260a49f2 \
    https://ssd.jpl.nasa.gov/ftp/eph/planets/bsp/de440s.bsp /de440s.bsp

# --- 3. Python dependencies (hash-pinned) ---------------------------------------------------
FROM python:3.13-slim AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
COPY requirements/prod.txt /tmp/prod.txt
RUN /opt/venv/bin/pip install --require-hashes -r /tmp/prod.txt

# --- 4. Runtime -----------------------------------------------------------------------------
FROM python:3.13-slim AS runtime
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONTZPATH="" \
    DJANGO_SETTINGS_MODULE=config.settings.prod \
    PORT=8000 \
    WEB_CONCURRENCY=3 \
    GUNICORN_THREADS=8
RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin cosmo
WORKDIR /app
COPY --from=deps /opt/venv /opt/venv
COPY . .
COPY --from=assets /src/static/dist ./static/dist
COPY --from=assets /src/static/fonts ./static/fonts
COPY --from=ephemeris /de440s.bsp ./var/ephemeris/de440s.bsp
# Static files are collected at build time; the dummy key never reaches a running container.
RUN DJANGO_SECRET_KEY=collectstatic-only python manage.py collectstatic --noinput --verbosity 0 \
    && chown -R cosmo:cosmo /app/var
USER cosmo
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "tools/docker/healthcheck.py"]
# Threaded workers: a streamed tarot AI summary holds a thread, not a whole worker, for its 10–30 s.
CMD ["sh", "-c", "exec gunicorn config.wsgi --bind 0.0.0.0:${PORT} --workers ${WEB_CONCURRENCY} --worker-class gthread --threads ${GUNICORN_THREADS} --access-logfile - --max-requests 2000 --max-requests-jitter 200 --no-control-socket"]
