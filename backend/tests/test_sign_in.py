from collections.abc import Callable
from typing import Any

import pytest
from conftest import SITE
from conftest import Browser
from fastapi import FastAPI
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora.models import LoginSession
from komora.models import User

type NewBrowser = Callable[[], Browser]


async def test_visitor_sees_how_to_sign_in(browser: Browser) -> None:
    session = (await browser.http.get("/api/session")).json()
    assert session["user"] is None
    keycloak = {"id": "keycloak", "name": "Keycloak", "registration": True}
    assert session["providers"][0].items() >= keycloak.items()
    assert not session["providers"][1]["registration"]


async def test_first_sign_in_creates_an_account_and_returns_to_the_page(browser: Browser) -> None:
    response = await browser.sign_in("Olena", return_to="/join/abc?x=1", email="Olena@Example.org")
    assert response.headers["location"] == f"{SITE}/join/abc?x=1"
    user = await browser.user()
    assert user and user["name"] == "Olena" and user["email"] == "olena@example.org"


async def test_new_people_go_straight_to_registration(browser: Browser) -> None:
    pages = [
        (await browser.http.get(f"/api/auth/login/keycloak{query}")).headers["location"]
        for query in ("", "?new=true")
    ]
    assert ["prompt=create" in page for page in pages] == [False, True]


async def test_creating_accounts_can_be_turned_off(
    app: FastAPI, browser: Browser, admin: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app.state.live.settings, "registration", False)
    session = (await browser.http.get("/api/session")).json()
    assert not any(provider["registration"] for provider in session["providers"])
    page = (await browser.http.get("/api/auth/login/keycloak?new=true")).headers["location"]
    assert "prompt=create" not in page
    assert (await admin.get("/admin/providers"))["registration"] is False
    # People who already have an account still sign in.
    await browser.sign_in("Olena")
    assert await browser.user()


async def test_session_cookie_is_kept_from_scripts_and_only_its_hash_is_stored(
    browser: Browser, db: AsyncSession
) -> None:
    response = await browser.sign_in("Olena")
    cookie = next(c for c in response.headers.get_list("set-cookie") if "komora_session" in c)
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    stored = await db.scalar(select(LoginSession.token_hash))
    assert stored and browser.http.cookies["komora_session"].encode() not in stored


@pytest.mark.parametrize(
    "claims",
    [
        {"nonce": "from another sign-in"},
        {"aud": "another-app"},
        {"iss": "https://elsewhere.example"},
        {"exp": 1},
    ],
    ids=lambda claims: next(iter(claims)),
)
async def test_token_that_was_not_meant_for_this_sign_in_is_refused(
    browser: Browser, claims: dict[str, Any]
) -> None:
    response = await browser.sign_in("Olena", return_to="/join/abc", **claims)
    assert response.headers["location"] == f"{SITE}/join/abc?signin=failed"
    assert await browser.user() is None


async def test_sign_in_started_in_another_browser_is_refused(new_browser: NewBrowser) -> None:
    attacker, victim = new_browser(), new_browser()
    page = await attacker.start_sign_in()
    link = attacker.provider.approve(page, {"sub": "attacker", "name": "Attacker"})
    response = await victim.http.get(link)
    assert response.headers["location"] == f"{SITE}/?signin=failed"
    assert await victim.user() is None


@pytest.mark.parametrize("address", ["https://elsewhere.example", "@elsewhere.example", ".evil"])
async def test_sign_in_never_returns_to_another_site(browser: Browser, address: str) -> None:
    response = await browser.sign_in("Olena", return_to=address)
    assert response.headers["location"] == f"{SITE}/"


async def test_provider_with_one_address_for_browsers_and_another_for_the_server(
    browser: Browser,
) -> None:
    assert (await browser.start_sign_in("docker")).startswith("http://id.komora.test/docker/")
    await browser.sign_in("Olena", provider="docker")
    assert await browser.user()


@pytest.mark.parametrize("broken", ["offline", "mistyped", "broken"])
async def test_provider_that_does_not_work_sends_people_back(browser: Browser, broken: str) -> None:
    response = await browser.http.get(f"/api/auth/login/{broken}?return_to=/c/a?b=1")
    assert response.headers["location"] == f"{SITE}/c/a?b=1&signin=failed"


async def test_signing_in_again_updates_the_same_account(
    browser: Browser, db: AsyncSession
) -> None:
    await browser.sign_in("Olena")
    first = await browser.user()
    await browser.sign_in("Olena", name="Olena Koval")
    second = await browser.user()
    assert first and second and first["id"] == second["id"]
    assert second["name"] == "Olena Koval"
    assert await db.scalar(select(func.count()).select_from(LoginSession)) == 1


async def test_trusted_providers_with_the_same_verified_email_share_an_account(
    new_browser: NewBrowser,
) -> None:
    home, work = new_browser(), new_browser()
    await home.sign_in("Olena", email="olena@example.org", email_verified=True)
    await work.sign_in(
        "Olena K", provider="company", email="olena@example.org", email_verified=True
    )
    first, second = await home.user(), await work.user()
    assert first and second and first["id"] == second["id"]


@pytest.mark.parametrize(
    ("via", "verified"), [("untrusted", True), ("company", False), ("company", "true")]
)
async def test_claiming_an_email_does_not_open_someone_elses_account(
    new_browser: NewBrowser, via: str, verified: object
) -> None:
    olena, other = new_browser(), new_browser()
    await olena.sign_in("Olena", email="olena@example.org", email_verified=True)
    await other.sign_in("Other", provider=via, email="olena@example.org", email_verified=verified)
    first, second = await olena.user(), await other.user()
    assert first and second and first["id"] != second["id"]


async def test_verified_email_is_not_lost_to_an_unverified_one(
    browser: Browser, db: AsyncSession
) -> None:
    await browser.sign_in("Olena", email="olena@example.org", email_verified=True)
    await browser.sign_in("Olena", email="new@example.org", email_verified=False)
    user = await db.scalar(select(User))
    assert user and user.email == "olena@example.org" and user.email_verified


async def test_email_used_as_a_username_is_not_shown_to_others(browser: Browser) -> None:
    await browser.sign_in("Olena", name="", preferred_username="olena@example.org")
    user = await browser.user()
    assert user and user["name"] == "olena"


async def test_sign_out_ends_the_session_and_names_the_providers_page(browser: Browser) -> None:
    await browser.sign_in("Olena")
    cookie = browser.http.cookies["komora_session"]
    response = await browser.http.post("/api/auth/logout")
    assert response.json()["redirect_to"].startswith(f"{browser.provider.url}/keycloak/logout?")
    browser.http.cookies.set("komora_session", cookie)  # Someone kept a copy.
    assert await browser.user() is None


@pytest.mark.parametrize("broken", ["offline", "broken", "removed"])
async def test_sign_out_works_when_the_provider_does_not(
    browser: Browser, db: AsyncSession, broken: str
) -> None:
    await browser.sign_in("Olena")
    await db.execute(text("UPDATE login_sessions SET provider = :name"), {"name": broken})
    await db.commit()
    assert (await browser.http.post("/api/auth/logout")).json() == {"redirect_to": None}
    assert await db.scalar(select(func.count()).select_from(LoginSession)) == 0


async def test_language_and_emails(browser: Browser, db: AsyncSession) -> None:
    await browser.sign_in("Olena", email="olena@example.org", email_verified=True)
    user = await browser.user()
    assert user and user["emails"] == "work" and user["email_loans"] and user["email_requests"]

    page = (await browser.http.get("/api/auth/login/keycloak?lang=uk")).headers["location"]
    details = {"sub": "id-of-Olena", "name": "Olena"}
    await browser.http.get(browser.provider.approve(page, details))
    assert await db.scalar(select(User.language)) == "uk"
    await browser.http.patch("/api/me", json={"language": "en"})
    assert (await browser.http.patch("/api/me", json={"language": "xx"})).status_code == 422
    db.expire_all()
    assert await db.scalar(select(User.language)) == "en"


async def test_preferences_need_a_session(browser: Browser) -> None:
    assert (await browser.http.patch("/api/me", json={"language": "uk"})).status_code == 401


async def test_old_session_stops_working(browser: Browser, db: AsyncSession) -> None:
    await browser.sign_in("Olena")
    await db.execute(text("UPDATE login_sessions SET expires_at = now()"))
    await db.commit()
    assert await browser.user() is None
    assert (await browser.http.get("/api/communities")).json() == {"code": "signed_out"}
