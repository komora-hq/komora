import asyncio
import re
import subprocess
from collections.abc import AsyncIterator
from collections.abc import Awaitable
from collections.abc import Callable
from collections.abc import Iterator
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from email.message import EmailMessage
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx2
import pytest
from ai_service import IN_PHOTOS
from ai_service import PHOTO_MODEL
from ai_service import SEARCH_MODEL
from ai_service import TEXT_MODEL
from ai_service import FakeAI
from ai_service import running_ai
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from mail_server import FakeMailServer
from PIL import Image
from provider import CLIENT_ID
from provider import CLIENT_SECRET
from provider import OUTSIDE
from provider import FakeProvider
from provider import running_provider
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from telegram_service import TOKEN as TELEGRAM_TOKEN
from telegram_service import FakeTelegram
from telegram_service import running_telegram
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy

from komora.main import create_app
from komora.settings import Settings
from komora.worker import Worker

SITE = "http://komora.test"
APP = Path(__file__).parents[2]


type NewBrowser = Callable[[], Browser]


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
        signed_in = await self.http.get(self.provider.approve(page, details))
        # Lending and borrowing need a way to get in touch. Tests of that remove it again.
        await self.http.patch("/api/me", json={"contacts": {"telegram": f"{name}_tg"}})
        return signed_in

    async def user(self) -> dict[str, Any] | None:
        user: dict[str, Any] | None = (await self.http.get("/api/session")).json()["user"]
        return user

    async def get(self, path: str, **params: Any) -> Any:
        response = await self.http.get(f"/api{path}", params=params)
        assert response.status_code == 200, response.text
        return response.json()

    async def post(self, path: str, status: int = 201, **body: Any) -> Any:
        response = await self.http.post(f"/api{path}", json=body)
        assert response.status_code == status, response.text
        return response.json() if response.content else None

    async def add_item(self, title: str, **changes: Any) -> Any:
        """Add something to lend, shared in building-12 unless told otherwise."""
        fields: dict[str, Any] = {
            "title": title,
            "category_id": "tools",
            "communities": ["building-12"],
        }
        return await self.post("/items", **(fields | changes))

    async def ask(self, item: Any, first: int, last: int, note: str = "") -> Any:
        """Ask to borrow something. The days are counted from today."""
        dates: dict[str, Any] = {"starts_on": in_days(first), "ends_on": in_days(last)}
        return await self.post(f"/items/{item['id']}/loans", **dates, note=note)

    async def refused(self, path: str, status: int = 409, **body: Any) -> str:
        """Try something that is not possible. Returns the reason."""
        problem = await self.post(path, status=status, **body)
        return str(problem["code"])

    async def titles(self, q: str = "", **params: Any) -> list[str]:
        """What a search in building-12 finds, in order."""
        found = await self.get("/communities/building-12/items", q=q, **params)
        return [item["title"] for item in found["items"]]

    async def told(self, **params: Any) -> list[str]:
        """The unread notifications, newest first."""
        latest = (await self.get("/notifications", **params))["latest"]
        return [f"{n['title']}: {n['text']}" for n in latest if not n["read"]]


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    # With a build record, every run would leave another image behind.
    built = subprocess.run(
        ["docker", "build", "--quiet", "--provenance=false", APP / "docker" / "postgres"],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    with PostgresContainer(built.stdout.strip(), driver="psycopg") as postgres:
        url = postgres.get_connection_url()
        with pytest.MonkeyPatch.context() as environment:
            environment.setenv("KOMORA_DATABASE_URL", url)
            config = Config(toml_file=Path(__file__).parents[1] / "pyproject.toml")
            command.upgrade(config, "head")
            command.check(config)  # Fails if the models have changed without a migration.
        yield url


@pytest.fixture(scope="session")
def bucket() -> Iterator[dict[str, Any]]:
    """The settings for a bucket in the same MinIO that compose.yaml uses."""
    image = re.search(r"image: (\S*minio\S*)", (APP / "compose.yaml").read_text())
    assert image
    minio = (
        DockerContainer(image[1])
        .with_command("server /data")
        .with_envs(MINIO_ROOT_USER="komora", MINIO_ROOT_PASSWORD="secret-key")
        .with_exposed_ports(9000)
        .waiting_for(HttpWaitStrategy(9000, "/minio/health/live"))
    )
    with minio:
        yield {
            "s3_bucket": "komora",
            "s3_endpoint": f"http://{minio.get_container_host_ip()}:{minio.get_exposed_port(9000)}",
            "s3_access_key": "komora",
            "s3_secret_key": SecretStr("secret-key"),
        }


@pytest.fixture(scope="session")
def provider() -> Iterator[FakeProvider]:
    with running_provider() as provider:
        yield provider


@pytest.fixture(scope="session")
def ai_service() -> Iterator[FakeAI]:
    with running_ai() as ai:
        yield ai


@pytest.fixture
def ai(ai_service: FakeAI) -> FakeAI:
    ai_service.down = ai_service.nonsense = False
    ai_service.pause = 0
    ai_service.asked, ai_service.read, ai_service.shown = [], [], []
    ai_service.sees = IN_PHOTOS
    return ai_service


@pytest.fixture(scope="session")
def telegram_service() -> Iterator[FakeTelegram]:
    with running_telegram() as service:
        yield service


@pytest.fixture
def telegram(telegram_service: FakeTelegram) -> FakeTelegram:
    """Telegram's Bot API, as Komora's bot sees it."""
    telegram_service.reset()
    return telegram_service


@pytest.fixture(scope="session")
def running_mail_server() -> FakeMailServer:
    return FakeMailServer()


@pytest.fixture(scope="session")
async def mail_port(running_mail_server: FakeMailServer) -> AsyncIterator[int]:
    async with await asyncio.start_server(running_mail_server.serve, "127.0.0.1") as server:
        yield server.sockets[0].getsockname()[1]


@pytest.fixture
def mail_server(running_mail_server: FakeMailServer) -> FakeMailServer:
    running_mail_server.reset()
    return running_mail_server


@pytest.fixture
def outbox(mail_server: FakeMailServer) -> list[EmailMessage]:
    """The emails that Komora sent."""
    return mail_server.delivered


@pytest.fixture(scope="session")
def settings(
    database_url: str,
    provider: FakeProvider,
    ai_service: FakeAI,
    mail_port: int,
    telegram_service: FakeTelegram,
    tmp_path_factory: pytest.TempPathFactory,
) -> Settings:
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
            "photo_dir": tmp_path_factory.mktemp("photos"),
            "ai_url": ai_service.url,
            "ai_key": "ai-key",
            "ai_text_model": TEXT_MODEL,
            "ai_photo_model": PHOTO_MODEL,
            "ai_search_model": SEARCH_MODEL,
            "admins": "Boss@Example.org, other@example.org",
            "operator": "Building 12 Association",
            "contact_email": "privacy@komora.test",
            "telegram_token": TELEGRAM_TOKEN,
            "telegram_api": telegram_service.url,
            "smtp_host": "127.0.0.1",
            "smtp_port": mail_port,
            "oidc_providers": [
                oidc(
                    "keycloak",
                    trust_email=True,
                    registration=True,
                    account_url=f"{provider.url}/keycloak/account",
                ),
                oidc("company", trust_email=True),
                oidc("untrusted"),
                oidc("docker", issuer=f"{OUTSIDE}/docker", discovery_url=inside("docker")),
                oidc("offline", issuer="http://127.0.0.1:1"),
                oidc("broken"),
                oidc("mistyped", issuer=f"{OUTSIDE}/typo", discovery_url=inside("mistyped")),
            ],
        }
    )


@pytest.fixture(scope="session")
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    """The worker does not run by itself, so that tests decide when it does its work."""
    app = create_app(settings, run_worker=False)
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture
def worker(app: FastAPI) -> Worker:
    worker: Worker = app.state.worker
    return worker


@pytest.fixture
async def db(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.db() as session:
        yield session


@pytest.fixture(autouse=True)
async def empty_database(app: FastAPI) -> None:
    async with app.state.db.begin() as session:
        await session.execute(text("TRUNCATE users, communities, saved_settings CASCADE"))
        await app.state.live.load(session)


@pytest.fixture
def new_browser(app: FastAPI, provider: FakeProvider) -> NewBrowser:
    return lambda: Browser(app, provider)


@pytest.fixture
def browser(new_browser: NewBrowser) -> Browser:
    return new_browser()


@pytest.fixture
async def olena(new_browser: NewBrowser) -> Browser:
    """Signed in, and the owner of the community building-12."""
    browser = new_browser()
    await browser.sign_in("Olena", email="olena@example.org", email_verified=True)
    await browser.post("/communities", name="  Building 12 ")
    return browser


@pytest.fixture
async def admin(new_browser: NewBrowser) -> Browser:
    """Signed in as one of the people who run this Komora, as KOMORA_ADMINS says."""
    browser = new_browser()
    await browser.sign_in("Boss", email="boss@example.org", email_verified=True)
    return browser


@pytest.fixture
async def taras(new_browser: NewBrowser) -> Browser:
    """Signed in, and not in any community."""
    browser = new_browser()
    await browser.sign_in("Taras", email="taras@example.org", email_verified=True)
    return browser


type Join = Callable[..., Awaitable[Browser]]


@pytest.fixture
def join(olena: Browser, new_browser: NewBrowser) -> Join:
    """Sign someone in and bring them into building-12."""

    async def join(name: str, browser: Browser | None = None) -> Browser:
        if browser is None:
            browser = new_browser()
            address = f"{name.lower()}@example.org"
            await browser.sign_in(name, email=address, email_verified=True)
        invite = await olena.post("/communities/building-12/invites")
        await browser.post(f"/invites/{invite['url'].rsplit('/', 1)[1]}/accept", status=200)
        return browser

    return join


@pytest.fixture
async def neighbour(join: Join, taras: Browser) -> Browser:
    """Taras, now also in building-12."""
    return await join("Taras", taras)


def in_days(days: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


def picture(width: int = 40, height: int = 30, format: str = "JPEG", **details: Any) -> bytes:
    file = BytesIO()
    Image.new("RGB", (width, height), "steelblue").save(file, format, **details)
    return file.getvalue()
