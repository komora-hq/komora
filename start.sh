#!/bin/sh
# Starts Komora with Docker, also after changes. The first run creates .env with random passwords.
# "./start.sh --sample-data" also adds a few people and things to try it out with.
# "./start.sh --build" makes the images from this folder instead of downloading them.
set -eu
cd "$(dirname "$0")"

build= sample=
for option; do
  case $option in
    --build) build=1 ;;
    --sample-data) sample=1 ;;
    *) echo "Unknown option: $option" >&2; exit 2 ;;
  esac
done

if [ ! -f .env ]; then
  (umask 077 && while IFS= read -r line; do
    case $line in
      *=generate-me) echo "${line%generate-me}$(openssl rand -hex 32)" ;;
      *=find-out) echo "${line%find-out}$(readlink /etc/localtime | sed -n 's|.*/zoneinfo/||p')" ;;
      *) printf '%s\n' "$line" ;;
    esac
  done < .env.example > .env)
  echo "Created .env with new passwords. Keep a copy: they protect your data."
fi

# A .env from before there were versions starts with the version this folder came with.
if ! grep -q '^KOMORA_VERSION=' .env; then
  { echo; grep '^KOMORA_VERSION=' .env.example; } >> .env
fi

if [ "$build" ]; then
  docker compose --file compose.yaml --file compose.build.yaml up --build --detach --wait
else
  docker compose up --detach --wait
fi

echo
if [ "$sample" ]; then
  KEYCLOAK_ADMIN_PASSWORD=$(sed -n 's/^KEYCLOAK_ADMIN_PASSWORD=//p' .env)
  export KEYCLOAK_ADMIN_PASSWORD
  docker compose exec --env KEYCLOAK_ADMIN_PASSWORD app python -m komora.sample_data
fi
echo "Komora is running at $(sed -n 's/^KOMORA_PUBLIC_URL=//p' .env)"
echo "To stop it: docker compose stop"
