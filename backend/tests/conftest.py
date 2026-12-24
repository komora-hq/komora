from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from provider import CLIENT_ID, CLIENT_SECRET, OUTSIDE, FakeProvider, running_provider
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from testcontainers.community.postgres import PostgresContainer

from komora.main import create_app
from komora.settings import Settings

SITE = "http://komora.test"


class Browser:
    """One person's browser: it keeps cookies, and can sign in the way a person would."""

    def __init__(self, app: FastAPI, provider: FakeProvider) -> None:
        transport = httpx2.ASGITransport(app)
        self.http = httpx2.AsyncClient(transport=transport, base_url=SITE)
        self.provider = provider

    async def start_sign_in(self, provider: str = "keycloak", return_to: str = "/") -> str:
        """Press the sign-in button. Returns the provider's address the browser is sent to."""
        started = await self.http.get(
            f"/api/auth/login/{provider}", params={"return_to": return_to}
        )
        assert started.status_code == 302
        return started.headers["location"]

    async def sign_in(
        self, name: str, /, *, provider: str = "keycloak", return_to: str = "/", **claims: Any
    ) -> httpx2.Response:
        """Sign in as `name`. Extra claims replace what the provider says about them."""
        details = {"sub": f"id-of-{name}", "name": name} | claims
        page = await self.start_sign_in(provider, return_to)
        return await self.http.get(self.provider.approve(page, details))

    async def user(self) -> dict[str, Any] | None:
        user: dict[str, Any] | None = (await self.http.get("/api/session")).json()["user"]
        return user


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    with PostgresContainer("pgvector/pgvector:0.8.7-pg18-trixie", driver="psycopg") as postgres:
        url = postgres.get_connection_url()
        with pytest.MonkeyPatch.context() as environment:
            environment.setenv("KOMORA_DATABASE_URL", url)
            config = Config(toml_file=Path(__file__).parent.parent / "pyproject.toml")
            command.upgrade(config, "head")
            command.check(config)  # Fails if the models have changed without a migration.
        yield url


@pytest.fixture(scope="session")
def provider() -> Iterator[FakeProvider]:
    with running_provider() as provider:
        yield provider


@pytest.fixture(scope="session")
def settings(database_url: str, provider: FakeProvider) -> Settings:
    def oidc(name: str, **changes: Any) -> dict[str, Any]:
        return {
            "id": name,
            "name": name.title(),
            "issuer": f"{provider.url}/{name}",
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
        } | changes

    def inside(name: str) -> str:
        return f"{provider.url}/{name}/.well-known/openid-configuration"

    return Settings.model_validate(
        {
            "database_url": database_url,
            "public_url": SITE,
            "secret_key": "test" * 8,
            "oidc_providers": [
                oidc("keycloak", trust_email=True),
                oidc("company", trust_email=True),
                oidc("untrusted"),
                oidc("docker", issuer=f"{OUTSIDE}/docker", discovery_url=inside("docker")),
                oidc("offline", issuer="http://127.0.0.1:1"),
                oidc("mistyped", issuer=f"{OUTSIDE}/typo", discovery_url=inside("mistyped")),
            ],
        }
    )


@pytest.fixture(scope="session")
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture
async def db(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.db() as session:
        yield session


@pytest.fixture(autouse=True)
async def empty_database(app: FastAPI) -> None:
    async with app.state.db.begin() as session:
        await session.execute(text("TRUNCATE users, communities CASCADE"))


@pytest.fixture
def new_browser(app: FastAPI, provider: FakeProvider) -> Callable[[], Browser]:
    return lambda: Browser(app, provider)


@pytest.fixture
def browser(new_browser: Callable[[], Browser]) -> Browser:
    return new_browser()
