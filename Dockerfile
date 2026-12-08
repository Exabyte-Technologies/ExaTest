FROM node:26-bookworm-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
COPY docs/ /src/docs/
RUN npm run build

FROM python:3.13-slim AS python-base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN groupadd --gid 10001 exatest && useradd --uid 10001 --gid exatest --create-home exatest
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.13-slim AS runner-init
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY deploy/runner/init.py /initialize.py
CMD ["python", "/initialize.py", "--managed", "--directory", "/runner/config", "--client-directory", "/runner/client"]

FROM python-base AS report-base
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 fonts-noto-cjk && python -m playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/*

FROM python-base AS app
COPY --chown=exatest:exatest backend/ ./
COPY --from=frontend --chown=exatest:exatest /src/frontend/src/assets/ ./export_assets/
RUN mkdir -p media staticfiles && chown -R exatest:exatest media staticfiles
USER exatest
RUN DEBUG=1 python manage.py collectstatic --noinput
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "4", "--threads", "4", "--timeout", "60", "--access-logfile", "-"]

FROM report-base AS export-worker
COPY --from=app --chown=exatest:exatest /app /app
USER exatest
CMD ["python", "manage.py", "process_exports", "--loop"]

FROM python-base AS media-worker
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg poppler-utils fonts-noto-cjk && rm -rf /var/lib/apt/lists/*
COPY --from=app --chown=exatest:exatest /app /app
USER exatest
CMD ["python", "manage.py", "process_media", "--loop"]

FROM caddy:2-alpine AS proxy
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=frontend /src/frontend/dist /srv

COPY --from=frontend /src/frontend/dist/docs-headers.caddy /etc/caddy/docs-headers.caddy
