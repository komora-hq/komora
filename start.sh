#!/bin/sh
# Starts Komora with Docker, also after changes. The first run creates .env with random passwords.
# "./start.sh --sample-data" also adds a few people and things to try it out with.
set -eu
cd "$(dirname "$0")"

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

docker compose up --build --detach --wait

# Keycloak only reads docker/realm.json on its first start, so later changes in .env are made here.
if docker compose ps --status running --services | grep -qx keycloak; then
  docker compose exec -T keycloak bash -c '
    set -eu
    case "$KOMORA_REGISTRATION" in false | False | FALSE | 0 | no | off) open=false ;; *) open=true ;; esac
    kcadm() { /opt/keycloak/bin/kcadm.sh "$@" --config /tmp/kcadm.config; }
    kcadm config credentials --server http://localhost:8080 --realm master \
      --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null 2>&1 ||
      { echo "Could not sign in to Keycloak to update its settings." >&2; exit 1; }
    kcadm update realms/komora -s registrationAllowed=$open
    rm /tmp/kcadm.config'
fi

echo
if [ "${1-}" = --sample-data ]; then
  KEYCLOAK_ADMIN_PASSWORD=$(sed -n 's/^KEYCLOAK_ADMIN_PASSWORD=//p' .env)
  export KEYCLOAK_ADMIN_PASSWORD
  docker compose exec --env KEYCLOAK_ADMIN_PASSWORD app python -m komora.sample_data
fi
echo "Komora is running at $(sed -n 's/^KOMORA_PUBLIC_URL=//p' .env)"
echo "To stop it: docker compose stop"
