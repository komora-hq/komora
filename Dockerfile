# The web app is the same on every processor, so it is built once, on the processor doing the build.
FROM --platform=$BUILDPLATFORM node:26-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

# The server's Python packages
FROM ghcr.io/astral-sh/uv:0.14.0-python3.14-trixie-slim AS server
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/src ./src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.14-slim-trixie
WORKDIR /app
COPY --from=server /app/.venv ./.venv
COPY --from=server /app/pyproject.toml ./
COPY --from=web /web/dist ./web
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 KOMORA_WEB_DIR=/app/web KOMORA_PHOTO_DIR=/photos
RUN install --directory --owner=nobody --group=nogroup /photos
USER nobody
EXPOSE 8000
HEALTHCHECK --start-period=60s --start-interval=1s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"]
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn komora.main:create_app --factory --host 0.0.0.0 --port 8000"]
