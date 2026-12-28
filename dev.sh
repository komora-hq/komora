#!/bin/sh
# Runs Komora for development at http://localhost:5173, reloading when the code changes.
# PostgreSQL, Keycloak, MinIO and a mailbox run in Docker, apart from what ./start.sh uses.
# Ctrl+C stops everything.
set -eu
cd "$(dirname "$0")"
unset VIRTUAL_ENV # Use the server's own Python packages, whatever this terminal has active.
KOMORA_TIME_ZONE=$(readlink /etc/localtime | sed -n 's|.*/zoneinfo/||p')
export KOMORA_TIME_ZONE

own=
[ ! -f dev.local.env ] || own=1
export COMPOSE_ENV_FILES="dev.env${own:+,dev.local.env}" UV_ENV_FILE="../dev.env${own:+ ../dev.local.env}"

compose() {
  docker compose --project-name komora-dev --profile keycloak --profile minio \
    --file compose.yaml --file compose.build.yaml --file compose.dev.yaml "$@"
}

stop() {
  trap - EXIT INT TERM
  kill "$server" 2>/dev/null || true
  compose stop
}

compose up --build --detach --wait db keycloak mail minio
(
  cd backend
  uv run alembic upgrade head
  uv run python -m komora.sample_data
  exec uv run uvicorn komora.main:create_app --factory --reload --port 8010
) &
server=$!
trap stop EXIT INT TERM
echo "Komora: http://localhost:5173. Emails, such as the one that confirms a new account: http://localhost:8025"
(
  cd frontend
  [ -d node_modules ] || npm ci
  npm run dev
)
