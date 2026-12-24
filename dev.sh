#!/bin/sh
# Runs Komora for development at http://localhost:5173, reloading when the code changes.
# PostgreSQL and Keycloak run in Docker, apart from the ones ./start.sh uses. Ctrl+C stops it all.
set -eu
cd "$(dirname "$0")"
unset VIRTUAL_ENV # Use the server's own Python packages, whatever this terminal has active.

compose() {
  docker compose --env-file dev.env --project-name komora-dev --profile keycloak \
    --file compose.yaml --file compose.dev.yaml "$@"
}

stop() {
  trap - EXIT INT TERM
  kill "$server" 2>/dev/null || true
  compose stop
}

compose up --detach --wait db keycloak
(
  cd backend
  uv run --env-file ../dev.env alembic upgrade head
  exec uv run --env-file ../dev.env uvicorn komora.main:create_app --factory --reload --port 8010
) &
server=$!
trap stop EXIT INT TERM
(
  cd frontend
  [ -d node_modules ] || npm ci
  npm run dev
)
