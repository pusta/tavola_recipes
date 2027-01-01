# The web build produces only static files, so it runs on the build machine's own architecture.
FROM --platform=$BUILDPLATFORM node:24-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TAVOLA_DATA_DIR=/data \
    TAVOLA_STATIC_DIR=/app/static

RUN useradd --system --uid 1000 --home-dir /app tavola \
    && mkdir /data \
    && chown tavola:tavola /data

WORKDIR /app
COPY backend/ /tmp/backend/
RUN pip install --no-cache-dir /tmp/backend && rm -rf /tmp/backend
COPY --from=web /web/dist /app/static

USER tavola
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/v1/health', timeout=3)"]
CMD ["uvicorn", "tavola.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080"]
