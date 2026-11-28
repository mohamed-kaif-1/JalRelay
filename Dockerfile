# syntax=docker/dockerfile:1
FROM python:3.13.18-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3 AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

FROM base AS dev
WORKDIR /work
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
COPY requirements-dev.lock /tmp/requirements-dev.lock
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && python -m pip install --no-cache-dir -r /tmp/requirements-dev.lock \
    && python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

FROM base AS runtime
WORKDIR /srv/jalrelay
COPY requirements.lock /tmp/requirements.lock
RUN python -m pip install --no-cache-dir -r /tmp/requirements.lock \
    && rm /tmp/requirements.lock \
    && groupadd --gid 10001 jalrelay \
    && useradd --uid 10001 --gid 10001 --no-create-home jalrelay \
    && install -d -o jalrelay -g jalrelay -m 0750 /data
COPY app/ app/
USER jalrelay
VOLUME ["/data"]
EXPOSE 3000
HEALTHCHECK --interval=5s --timeout=3s --start-period=10s --retries=4 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:3000/healthz', timeout=2).close()"]
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3000"]
