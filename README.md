# Komora

Share things with the people around you: a ladder, a drill, a tent.

Komora is at an early stage. People can sign in, create communities and invite others. Adding and
borrowing things comes next.

## Run it

You need Docker.

```sh
./start.sh
```

Then open http://localhost:8000. The first run creates `.env` with random passwords, and starts
PostgreSQL, Keycloak and Komora.

- Stop it with `docker compose stop`. Remove it with all its data with `docker compose down --volumes`.
- Keycloak's admin page is http://localhost:8008. The user is `admin`, and the password is
  `KEYCLOAK_ADMIN_PASSWORD` in `.env`.
- Anyone who can open the page can create an account, but only an invite link lets them into a
  community.
- The bundled Keycloak has no mail server, so it cannot check email addresses or reset passwords.
- This setup is for one computer. Running it on the internet, with HTTPS, is not covered yet.

### Use your own Keycloak

1. In your realm, add an OpenID Connect client with client authentication on. Its redirect address is
   `<KOMORA_PUBLIC_URL>/api/auth/callback/keycloak`, and its post-logout redirect address is
   `<KOMORA_PUBLIC_URL>/`.
2. In `.env`, remove the line `COMPOSE_PROFILES=keycloak`.
3. In `KOMORA_OIDC_PROVIDERS`, set `issuer` to `https://<your Keycloak>/realms/<your realm>`, set
   `client_id` and `client_secret`, and remove `discovery_url`.

Other OpenID Connect providers work the same way. The list can hold several.

## Work on it

You need Docker, [uv](https://docs.astral.sh/uv/) and Node.js 24 or 26.

```sh
./dev.sh
```

This opens http://localhost:5173 and reloads when the code changes. It has its own database and
Keycloak. The API is described at http://localhost:5173/api/docs.

| | |
|---|---|
| Test the server | `cd backend && uv run pytest` |
| Check its code | `uv run ruff check . && uv run mypy` |
| Test the web app | `cd frontend && npm test` |
| Check its code | `npm run lint && npm run build` |
| Test everything in Chrome, while `./dev.sh` runs | `cd frontend && npm run e2e` |
| After changing the API | `cd frontend && npm run api-types` |
| After changing `models.py` | `cd backend && uv run --env-file ../dev.env alembic revision --autogenerate -m "what changed"` |

Texts are in `frontend/src/i18n`, one file per language.

## Licence

[AGPL-3.0](LICENSE)
