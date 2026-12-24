#!/bin/sh
# Starts Komora with Docker. The first run creates .env with random passwords.
set -eu
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  (umask 077 && while IFS= read -r line; do
    case $line in
      *=generate-me) echo "${line%generate-me}$(openssl rand -hex 32)" ;;
      *) printf '%s\n' "$line" ;;
    esac
  done < .env.example > .env)
  echo "Created .env with new passwords. Keep a copy: they protect your data."
fi

docker compose up --build --detach --wait

echo
echo "Komora is running at $(sed -n 's/^KOMORA_PUBLIC_URL=//p' .env)"
echo "To stop it: docker compose stop"
