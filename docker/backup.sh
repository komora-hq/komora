#!/bin/bash
# Backs up both databases every night, and the photos if they are kept in Docker's volume, to S3 storage
# such as Cloudflare R2. Runs while COMPOSE_PROFILES in .env has "backup" in it. Everything is encrypted
# with KOMORA_BACKUP_PASSWORD before it leaves this server, so keep that password somewhere else too.
#
#   bash /backup.sh               every night at KOMORA_BACKUP_HOUR
#   bash /backup.sh now           once, right away
#   bash /backup.sh list          the backups there are
#   bash /backup.sh restore NAME  puts one back, while Komora and Keycloak are stopped
#   bash /backup.sh check         whether the settings work, which ./start.sh asks
set -euo pipefail

missing=
[ "${KOMORA_BACKUP_PASSWORD:-}" ] ||
  missing="Add KOMORA_BACKUP_PASSWORD to .env, such as with: openssl rand -hex 32"
[ "${KOMORA_BACKUP_BUCKET:-}" ] ||
  missing="Add KOMORA_BACKUP_BUCKET and the other KOMORA_BACKUP_ lines to .env, see .env.example"
if [ "$missing" ]; then
  echo "No backups: $missing" >&2
  # Exiting would make Docker start this again and again, and ./start.sh wait for it forever.
  [ "${1:-nightly}" = nightly ] && exec sleep infinity
  exit 1
fi
hour=${KOMORA_BACKUP_HOUR:-3}
days=${KOMORA_BACKUP_DAYS:-30}

# rclone reads its settings from these, not from a file. "store" is the bucket, and "safe" encrypts what
# goes through it.
export RCLONE_CONFIG=/dev/null
export RCLONE_CONFIG_STORE_TYPE=s3
export RCLONE_CONFIG_STORE_PROVIDER=${KOMORA_BACKUP_ENDPOINT:+Other}
export RCLONE_CONFIG_STORE_PROVIDER=${RCLONE_CONFIG_STORE_PROVIDER:-AWS}
export RCLONE_CONFIG_STORE_ENDPOINT=${KOMORA_BACKUP_ENDPOINT:-}
export RCLONE_CONFIG_STORE_REGION=${KOMORA_BACKUP_REGION:-us-east-1}
export RCLONE_CONFIG_STORE_ACCESS_KEY_ID=${KOMORA_BACKUP_ACCESS_KEY:-}
export RCLONE_CONFIG_STORE_SECRET_ACCESS_KEY=${KOMORA_BACKUP_SECRET_KEY:-}
export RCLONE_CONFIG_STORE_ENV_AUTH=${KOMORA_BACKUP_ACCESS_KEY:+false}
export RCLONE_CONFIG_STORE_ENV_AUTH=${RCLONE_CONFIG_STORE_ENV_AUTH:-true}
# A key that may only use one bucket is not allowed to ask whether it exists.
export RCLONE_CONFIG_STORE_NO_CHECK_BUCKET=true
export RCLONE_CONFIG_SAFE_TYPE=crypt
export RCLONE_CONFIG_SAFE_REMOTE="store:$KOMORA_BACKUP_BUCKET"
RCLONE_CONFIG_SAFE_PASSWORD=$(rclone obscure "$KOMORA_BACKUP_PASSWORD")
export RCLONE_CONFIG_SAFE_PASSWORD
# The contents are encrypted, the names are not: then the bucket shows which day each backup is from.
export RCLONE_CONFIG_SAFE_FILENAME_ENCRYPTION=off
export RCLONE_CONFIG_SAFE_DIRECTORY_NAME_ENCRYPTION=false

work=/tmp/backup

# Tells a monitor such as Better Stack or Healthchecks.io how it went, so that nobody has to look.
ping() {
  if [ "${KOMORA_BACKUP_PING_URL:-}" ]; then
    curl -fsS --max-time 10 --retry 3 --output /dev/null "$KOMORA_BACKUP_PING_URL$1" ||
      echo "Could not reach KOMORA_BACKUP_PING_URL" >&2
  fi
}

back_up() {
  local name databases
  name=$(date +%Y-%m-%dT%H%M)
  rm -rf "$work" && mkdir -p "$work"
  databases=$(psql --no-align --tuples-only --dbname postgres \
    --command "SELECT datname FROM pg_database WHERE datname IN ('komora', 'keycloak')")
  for database in $databases; do
    pg_dump --format custom --dbname "$database" --file "$work/$database.dump"
  done
  rclone copy "$work" "safe:databases/$name"
  rm -rf "$work"
  # Photos are never changed, only added and removed, so only new ones are sent. Removed ones are kept
  # as long as the databases that still mention them.
  rclone sync /photos safe:photos --backup-dir "safe:removed-photos/$name"
  for folder in databases removed-photos; do
    rclone delete "safe:$folder" --min-age "${days}d"
    rclone rmdirs "safe:$folder" --leave-root
  done
  echo "Backed up as $name"
}

backup_or_tell() {
  if back_up; then
    ping ""
  else
    echo "The backup failed" >&2
    ping /fail
    return 1
  fi
}

restore() {
  local name=${1:?Say which backup to put back. These are there: $(list | tr '\n' ' ')}
  rm -rf "$work" && mkdir -p "$work"
  rclone copy "safe:databases/$name" "$work"
  [ "$(ls -A "$work")" ] || { echo "There is no backup called $name" >&2; exit 1; }
  for dump in "$work"/*.dump; do
    pg_restore --clean --if-exists --create --dbname postgres "$dump"
  done
  rm -rf "$work"
  rclone copy safe:photos /photos
  # Komora runs as nobody, and must be able to remove the photos it put back.
  chown -R 65534:65534 /photos
  echo "Put back $name. Start Komora again with ./start.sh"
}

list() {
  rclone lsf safe:databases --dirs-only | tr -d /
}

case ${1:-nightly} in
  nightly)
    printf -v at '%02d:00' "$hour"
    echo "Backing up every night at $at (${TZ:-UTC}), keeping $days days"
    while :; do
      next=$(date -d "today $at" +%s)
      [ "$next" -gt "$(date +%s)" ] || next=$(date -d "tomorrow $at" +%s)
      sleep $((next - $(date +%s)))
      backup_or_tell || true
    done
    ;;
  now) backup_or_tell ;;
  list) list ;;
  # Bad keys or a wrong address show up here, instead of on the first night.
  check) rclone lsf safe: --max-depth 1 >/dev/null ;;
  restore) restore "${2:-}" ;;
  *) echo "Unknown command: $1. Use now, list, restore or check." >&2; exit 2 ;;
esac
