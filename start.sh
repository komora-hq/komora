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

# Komora and Keycloak must agree on this, so both get exactly true or false, read as Komora reads it.
registration=${KOMORA_REGISTRATION-$(sed -n 's/^KOMORA_REGISTRATION=//p' .env | tail -n 1 | tr -d "\"'")}
case $(printf %s "$registration" | tr '[:upper:]' '[:lower:]') in
  '' | 1 | on | t | true | y | yes) KOMORA_REGISTRATION=true ;;
  0 | off | f | false | n | no) KOMORA_REGISTRATION=false ;;
  *) echo "KOMORA_REGISTRATION in .env must be true or false, not \"$registration\"." >&2; exit 1 ;;
esac
export KOMORA_REGISTRATION

if [ "$build" ]; then
  docker compose --file compose.yaml --file compose.build.yaml up --build --detach --wait
else
  docker compose up --detach --wait
fi

# Keycloak only reads docker/realm.json on its first start, so later changes in .env are made here,
# such as a new KOMORA_PUBLIC_URL when Komora moves to a server.
# It signs in with the first admin account, which Keycloak suggests replacing: then this is skipped.
if docker compose ps --status running --services | grep -qx keycloak; then
  docker compose exec -T keycloak bash -c '
    kcadm() { /opt/keycloak/bin/kcadm.sh "$@" --config /tmp/kcadm.config; }
    kcadm config credentials --server http://localhost:8080 --realm master \
      --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null 2>&1 &&
      kcadm update realms/komora -s registrationAllowed="$KOMORA_REGISTRATION" &&
      client=$(kcadm get clients -r komora -q clientId=komora --fields id --format csv --noquotes) &&
      kcadm update "clients/$client" -r komora -s baseUrl="$KOMORA_PUBLIC_URL/" \
        -s "redirectUris=[\"$KOMORA_PUBLIC_URL/api/auth/callback/keycloak\"]" \
        -s "attributes.\"post.logout.redirect.uris\"=$KOMORA_PUBLIC_URL/"
    done=$?
    rm -f /tmp/kcadm.config
    exit $done' ||
    echo "Warning: could not update Keycloak. If KOMORA_REGISTRATION or KOMORA_PUBLIC_URL changed, set" \
      "\"User registration\" under Realm settings, Login, and the addresses under Clients, komora," \
      "in Keycloak's admin page." >&2
fi

if docker compose ps --status running --services | grep -qx backup; then
  docker compose exec -T backup bash /backup.sh check ||
    echo "Warning: backups cannot be made. Check the KOMORA_BACKUP_ lines in .env." >&2
fi

echo
if [ "$sample" ]; then
  KEYCLOAK_ADMIN_PASSWORD=$(sed -n 's/^KEYCLOAK_ADMIN_PASSWORD=//p' .env)
  export KEYCLOAK_ADMIN_PASSWORD
  docker compose exec --env KEYCLOAK_ADMIN_PASSWORD app python -m komora.sample_data
fi
echo "Komora is running at $(sed -n 's/^KOMORA_PUBLIC_URL=//p' .env)"
echo "To stop it: docker compose stop"
