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
- This setup is for one computer. Running it on the internet, with HTTPS, is not covered yet.
- `./start.sh --build` makes Komora from this folder instead, such as after you changed something.

## Settings

They are in `.env`, with an explanation for each one. Run `./start.sh` again after a change. When you update
Komora, look for new ones in `.env.example`.

### Before you open it to the public

The law asks a site that keeps personal data to say who is responsible for it and how to reach them.
Komora has a privacy policy at `/privacy` and terms of use at `/terms`, in English and Ukrainian, and links
to them at the bottom of every page. They follow the GDPR and Ukraine's Law on Personal Data Protection.
Fill them in with `KOMORA_OPERATOR`, `KOMORA_CONTACT_EMAIL` and, if you can, `KOMORA_OPERATOR_ADDRESS` and
`KOMORA_HOSTING`. Until then, admins see a reminder on those pages. They only mention what your Komora uses,
such as an AI service or Telegram. To use your own texts instead, set `KOMORA_PRIVACY_URL` and
`KOMORA_TERMS_URL`. Read them before you rely on them: they are a good start, not legal advice.

People can download everything Komora keeps about them, and delete their account, in their settings. Their
account at the identity provider is separate. With the bundled Keycloak, `./start.sh` lets them delete that
too, and the link to it is `account_url` in `KOMORA_OIDC_PROVIDERS`.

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

Komora waits up to five minutes for an answer, `KOMORA_AI_TIMEOUT=300`. Most of that is for Ollama, which puts
a model away after five unused minutes and loads it again for the next question: from a slow disk that took
`gemma4:31b` over three minutes. Ollama's `OLLAMA_KEEP_ALIVE` keeps models loaded for longer.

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
   accounts there by themselves. Set `account_url` to `<issuer>/account`.
4. So that people can delete their account there too: under Authentication, Required actions, turn on
   "Delete Account", and under Realm roles, add the role `delete-account` of the client `account` to
   `default-roles-<your realm>`.

The bundled Keycloak is set up like this on its first start. If yours started with an older Komora, set the
backchannel logout URL by hand in its admin page, under Clients, komora: `http://app:8000/api/auth/backchannel-logout/keycloak`.

## Back it up

Keep a copy of `.env`, the two databases and the photos:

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
