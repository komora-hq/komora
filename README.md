# Komora

Share things with the people around you: a ladder, a drill, a tent.

People join a community with an invite link: their building, their office, a club. They add what they are
happy to lend, find what they need in Ukrainian or English, and borrow it for a few days. When nobody has
something yet, they ask everyone at once.

Komora is at an early stage.

## Run it

You need Docker.

```sh
./start.sh --sample-data
```

Then open http://localhost:8000. The first run creates `.env` with random passwords, downloads the
version of Komora named in it, and starts PostgreSQL, Keycloak and Komora.

`--sample-data` adds four people and their things, to look around with: `olena@example.org`,
`taras@example.org`, `iryna@example.org` and `emma@example.org`. Their password is `komora`, which everyone
knows, so leave it out if strangers can reach your Komora.

- Stop it with `docker compose stop`. Remove it with all its data with `docker compose down --volumes`.
- New people press "Create an account". Only an invite link lets them into a community. To only let in
  people who already have an account, set `KOMORA_REGISTRATION=false`.
- Keycloak's admin page is http://localhost:8008. The user is `admin`, and the password is
  `KEYCLOAK_ADMIN_PASSWORD` in `.env`.
- This setup is for one computer. To run it on a server for others, see below.
- `./start.sh --build` makes Komora from this folder instead, such as after you changed something.

## Run it on a server

For a pilot of up to a few thousand people, one server runs everything: Komora, PostgreSQL and Keycloak.
Give it 4 CPUs, 8 GB of memory and 80 GB of disk, with Docker on it. With your provider, turn on its
snapshots of the server too, besides the backups below.

### HTTPS

Komora can get HTTPS certificates from Let's Encrypt by itself, with [Caddy](https://caddyserver.com).

1. Choose two addresses, one for Komora and one for signing in, such as `komora.example.org` and
   `id.komora.example.org`. Point both at the server in your DNS. In your provider's firewall, open ports
   80 and 443, and SSH only to yourself. Docker opens nothing else to the internet.
2. Run `./start.sh` once, so that it creates `.env`. In it, set `KOMORA_PUBLIC_URL` and
   `KEYCLOAK_PUBLIC_URL` to the two addresses with `https://`, set `KEYCLOAK_ADMIN_URL=http://localhost:8008`,
   and add `https` to `COMPOSE_PROFILES`, such as `COMPOSE_PROFILES=keycloak,https`.
3. Run `./start.sh` again. Caddy gets a certificate for each address within a minute, and the bundled
   Keycloak learns Komora's new address.

Only Keycloak's sign-in pages can be reached from the internet. Its admin page stays on the server: open
a tunnel to it with `ssh -L 8008:127.0.0.1:8008 <server>`, then http://localhost:8008.

### The rest of a pilot

Each of these is a few lines in `.env`, explained there and under [Settings](#settings).

- **Admins.** Put your own address in `KOMORA_ADMINS`. If only the companies' own people may join, set
  `KOMORA_REGISTRATION=false` and create their accounts in Keycloak, or let them [sign in with Google or
  Microsoft](#signing-in-with-google-microsoft-and-others).
- **Photos** in S3 storage, so that the server's disk does not fill up. For Cloudflare R2, create a bucket
  and an API token that can read and write its objects, then set `KOMORA_S3_BUCKET`, the token's keys,
  `KOMORA_S3_ENDPOINT=https://<account id>.r2.cloudflarestorage.com` and `KOMORA_S3_REGION=auto`.
- **Email** from a service such as Brevo, Amazon SES or Postmark, in the `KOMORA_SMTP_` lines, before the
  first start: see [Emails](#emails). The service shows which DNS records let your address send mail.
- **Backups** every night, to a second bucket: see [Every night](#every-night). Try putting one back once,
  on another computer, before people depend on it.
- **Monitoring.** Ask a monitor such as Better Stack or UptimeRobot to open
  `https://<Komora's address>/api/health` every few minutes. It answers 503 when something is wrong,
  also when notifications have stopped going out. Add `KOMORA_BACKUP_PING_URL` for backups, and
  [`KOMORA_SENTRY_DSN`](#errors) for errors.
- **AI**, optional: any service with an OpenAI-style API, see [AI](#ai). Search by meaning is only tuned
  for the models named there. Another search model needs its own `KOMORA_AI_SEARCH_CUTOFF` and
  `KOMORA_AI_REQUEST_CUTOFF`, found as in docs/search.md.

## Settings

They are in `.env`, with an explanation for each one. Run `./start.sh` again after a change. When you update
Komora, look for new ones in `.env.example`.

### Emails

Without a mail server, people only see notifications inside Komora, and Keycloak cannot check addresses or
reset passwords. Enter yours in the `KOMORA_SMTP_` lines before the first start.

If you add it later, tell Keycloak too. On its admin page, choose the realm `komora`, and open Realm
settings. Enter the mail server under "Email", and turn on "Forgot password" and "Verify email" under
"Login".

### Telegram

People can also get notifications from a Telegram bot. Create one with @BotFather in Telegram: send it `/newbot`,
and put the token it gives you in `KOMORA_TELEGRAM_TOKEN`, or under Server settings. Then each person connects
it in their own settings. Komora asks Telegram for new messages itself, so the bot also works on a server that
the internet cannot reach.

### Photos

They are kept in a Docker volume, or in S3 storage if you fill in the `KOMORA_S3_` lines. That can be Amazon
S3, or a MinIO that `./start.sh` runs for you. Only Komora connects to it, and it hands out the photos itself.

If people have added photos before you switch to S3, copy them there after changing `.env` and running
`./start.sh`:

```sh
docker compose exec app python -m komora.photos_to_s3
```

New photos wait in a folder named `unsaved`, and only move in with the others when the thing they belong to is
saved. If that never happens, they are deleted after 30 days. This does it sooner, for all that are more than a
day old. Without `--delete`, it only counts them:

```sh
docker compose exec app python -m komora.unsaved_photos --delete
```

### AI

An AI service lets people find things by what they mean, such as a ladder for "reach the ceiling". It also
suggests categories, and can fill in the form for a thing from its photos. Any service with an OpenAI-style API
works. With [Ollama](https://ollama.com) on the same computer, get two models, and fill in the `KOMORA_AI_` lines:

```sh
ollama pull qwen3-embedding:0.6b
ollama pull gemma4:31b
```

The first one is small and answers every search. The second one needs about 20 GB of memory, but only works
for a few seconds when someone adds a thing. The other text models we tried made too many mistakes. Use both
or neither: with only the first, most of what it finds is wrong.

`KOMORA_AI_PHOTO_MODEL` adds the button that fills in the form from photos. It needs a model that can look at
pictures, which `gemma4:31b` can. Photos are only sent to the AI service when someone presses that button.
Afterwards they can report what it got wrong. Admins see the photos next to what the AI wrote about them, what
the thing says now, and what people reported, under Server settings, AI answers. That covers the last 30 days,
also for things that were never saved.

### Errors

Komora writes errors to its log, which `docker compose logs app` shows. To hear of them without looking,
fill in `KOMORA_SENTRY_DSN` with a project's DSN from [Sentry](https://sentry.io), or from any service
that takes the same reports, such as GlitchTip. Reports never say who was signed in, what they sent, or
which address they opened, so invite links stay secret.

### Changing settings on screen

The people in `KOMORA_ADMINS` find Server settings in their account menu. There they can change the AI
service and the mail server, check that they work, and go back to what `.env` says. A change made there wins
over `.env` until then. Passwords and keys are kept encrypted with `KOMORA_SECRET_KEY`: if that changes, enter
them again.

Someone only counts as an admin once the identity provider has confirmed their address.

### Signing in with Google, Microsoft and others

Admins add them under Server settings, Sign-in, which explains what to do at Google or Microsoft first. Any
other OpenID Connect provider works too. Those in `KOMORA_OIDC_PROVIDERS` can only be changed in `.env`.

### Your own Keycloak

1. In your realm, add an OpenID Connect client with client authentication on. Its redirect address is
   `<KOMORA_PUBLIC_URL>/api/auth/callback/keycloak`, and its post-logout redirect address is
   `<KOMORA_PUBLIC_URL>/`. Under "Logout settings", set the backchannel logout URL to
   `<KOMORA_PUBLIC_URL>/api/auth/backchannel-logout/keycloak`, with "Backchannel logout session required"
   on. Then Komora signs people out as soon as Keycloak does, for example when they are switched off there.
2. In `.env`, take `keycloak` out of `COMPOSE_PROFILES`.
3. In `KOMORA_OIDC_PROVIDERS`, set `issuer` to `https://<your Keycloak>/realms/<your realm>`, set
   `client_id` and `client_secret`, and remove `discovery_url`. Remove `registration` if people cannot create
   accounts there by themselves.

The bundled Keycloak is set up like this on its first start. If yours started with an older Komora, set the
backchannel logout URL by hand in its admin page, under Clients, komora: `http://app:8000/api/auth/backchannel-logout/keycloak`.

## Back it up

Keep a copy of `.env` somewhere else than the server, whichever way you back up.

### Every night

Komora can back up both databases every night to S3 storage, such as a bucket in Cloudflare R2. So can
the photos, if they are in Docker's volume. Photos in S3 storage are not copied: that storage keeps its own
copies.

1. Make a bucket for the backups, not the one for photos, and a key that can read and write it.
2. Fill in the `KOMORA_BACKUP_` lines in `.env`, and add `backup` to `COMPOSE_PROFILES`. If `.env` has no
   `KOMORA_BACKUP_PASSWORD` yet, add one, such as from `openssl rand -hex 32`.
3. Run `./start.sh`. It says so if it cannot reach the bucket.

Everything is encrypted with `KOMORA_BACKUP_PASSWORD` before it leaves the server: without it, nobody can
read the backups, including you. Backups are kept for 30 days. Set `KOMORA_BACKUP_PING_URL` to a heartbeat
of Better Stack or a check of Healthchecks.io, which both have free plans, to be told when one does not
arrive.

| | |
|---|---|
| Make a backup now | `docker compose exec backup bash /backup.sh now` |
| List the backups | `docker compose exec backup bash /backup.sh list` |

To put one back, also on a new server, start Komora there with the same `.env` first. Then:

```sh
docker compose stop app keycloak
docker compose run --rm backup restore 2026-12-29T0300
./start.sh
```

### By hand

Keep a copy of the two databases and the photos:

```sh
for name in komora keycloak; do
  docker compose exec -T db pg_dump --username postgres --format custom $name > $name.dump
done
docker compose exec -T app tar -C /photos -c . > photos.tar
```

If the photos are in S3, copy the bucket instead of the last line. For the bundled MinIO, that is
`docker compose cp minio:/data minio-data`.

To put a copy back, also on another computer, start Komora with the same `.env` first. Then:

```sh
docker compose stop app keycloak
for name in komora keycloak; do
  docker compose exec -T db pg_restore --username postgres --clean --if-exists --create --dbname postgres < $name.dump
done
./start.sh
docker compose exec -T app tar -C /photos -x < photos.tar
```

For the bundled MinIO, run this instead of the last two lines:

```sh
docker compose stop minio
docker compose cp minio-data/. minio:/data
./start.sh
```

## Update it

1. Make a backup, as above. Going back to an older version means putting it back, because a newer
   version can change the database in ways an older one does not understand.
2. In `.env`, change `KOMORA_VERSION` to the new version. Look for new settings in its `.env.example`.
3. Run `./start.sh`.

The versions are listed on the project's GitHub page under Packages. Each one has two images,
`komora` and `komora-db`, for Intel and ARM processors. To use a copy of them in your own registry, set
`KOMORA_IMAGES` in `.env`.

## Work on it

You need Docker, [uv](https://docs.astral.sh/uv/) and Node.js 24 or 26.

```sh
./dev.sh
```

This opens http://localhost:5173 and reloads when the code changes. It is separate from what `./start.sh`
runs, and has the sample people and things in it.

| | |
|---|---|
| Emails, which are never really sent | http://localhost:8025 |
| Photos in MinIO | http://localhost:9003, `komora` and `only-for-development` |
| Keycloak | http://localhost:8009, `admin` and `admin` |
| The API | http://localhost:5173/api/docs |

Your own settings, such as an AI service, go in `dev.local.env`. Git ignores it, and it wins over `dev.env`. To
start again with only the sample data, run `docker compose --project-name komora-dev down --volumes`.

| | |
|---|---|
| Test the server | `cd backend && uv run pytest` |
| Check its code | `uv run ruff check . && uv run ruff format --check . && uv run mypy` |
| Test the web app | `cd frontend && npm test` |
| Check its code | `npm run lint && npm run build` |
| Test everything in Chrome, while `./dev.sh` runs | `cd frontend && npm run e2e` |
| After changing the API | `cd frontend && npm run api-types` |
| Fix imports, format and tidy up on every commit (once per clone) | `uvx pre-commit install` |
| After changing `models.py` | `cd backend && uv run --env-file ../dev.env alembic revision --autogenerate -m "what changed"` |

To make a new version, set `KOMORA_VERSION` in `.env.example` to it, commit, and push a tag for it, such
as `git tag v0.0.2 && git push origin v0.0.2`. GitHub then tests it and makes the images.

Texts are in `frontend/src/i18n` and `backend/src/komora/notifications`, one file per language.

## Licence

[AGPL-3.0](LICENSE)
