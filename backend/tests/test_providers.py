"""Identity providers that admins add on screen, and signing out when a provider says so."""

from typing import Any

import pytest
from conftest import Browser
from conftest import NewBrowser
from joserfc.jwk import RSAKey
from provider import CLIENT_ID
from provider import CLIENT_SECRET
from provider import FakeProvider
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora.admin import providers
from komora.live import Live
from komora.settings import Settings


def other(provider: FakeProvider, name: str = "Club", **changes: Any) -> dict[str, Any]:
    return {
        "kind": "other",
        "name": name,
        "issuer": f"{provider.url}/club",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
    } | changes


async def sign_in_options(browser: Browser) -> list[str]:
    return [option["id"] for option in (await browser.get("/session"))["providers"]]


async def test_admins_add_and_remove_providers(
    admin: Browser, browser: Browser, provider: FakeProvider
) -> None:
    listed = await admin.get("/admin/providers")
    assert all(p["from_environment"] for p in listed["providers"])
    assert listed["callback_base"] == "http://komora.test/api/auth/callback/"

    added = await admin.post("/admin/providers", **other(provider, trust_email=True))
    club = added["providers"][-1]
    assert club == {
        "id": "club",
        "name": "Club",
        "issuer": f"{provider.url}/club",
        "client_id": CLIENT_ID,
        "trust_email": True,
        "registration": False,
        "from_environment": False,
        "callback_url": "http://komora.test/api/auth/callback/club",
    }
    assert "club" in await sign_in_options(browser)
    await browser.sign_in("Iryna", provider="club", email="iryna@example.org")
    assert (await browser.user() or {})["name"] == "Iryna"

    assert await admin.refused("/admin/providers", **other(provider)) == "provider_exists"
    assert (await admin.http.delete("/api/admin/providers/keycloak")).status_code == 404
    removed = await admin.http.delete("/api/admin/providers/club")
    assert "club" not in [p["id"] for p in removed.json()["providers"]]
    assert "club" not in await sign_in_options(browser)


async def test_added_providers_survive_a_restart(
    admin: Browser, provider: FakeProvider, settings: Settings, db: AsyncSession
) -> None:
    await admin.post("/admin/providers", **other(provider))
    stored = str((await db.execute(text("SELECT values FROM saved_settings"))).all())
    assert CLIENT_SECRET not in stored
    live = Live(settings)
    await live.load(db)
    club = live.settings.oidc_providers[-1]
    assert (club.id, club.client_secret.get_secret_value()) == ("club", CLIENT_SECRET)
    await live.close()


async def test_google_and_microsoft(
    admin: Browser, provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(providers, "GOOGLE", f"{provider.url}/google")
    monkeypatch.setattr(providers, "MICROSOFT", f"{provider.url}/{{tenant}}")
    secret: dict[str, Any] = {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET}
    assert await admin.refused("/admin/providers", 422, kind="microsoft", **secret) == (
        "provider_incomplete"
    )
    await admin.post("/admin/providers", kind="google", **secret)
    added = await admin.post("/admin/providers", kind="microsoft", tenant="our-company", **secret)
    google, microsoft = added["providers"][-2:]
    assert (google["name"], google["trust_email"]) == ("Google", True)
    assert (microsoft["id"], microsoft["issuer"]) == ("microsoft", f"{provider.url}/our-company")
    assert not microsoft["trust_email"]  # Only if the admin says so.


async def test_checking_a_provider(admin: Browser, provider: FakeProvider) -> None:
    found = await admin.post("/admin/providers/check", 200, **other(provider))
    assert found == {
        "problem": None,
        "issuer": f"{provider.url}/club",
        "callback_url": "http://komora.test/api/auth/callback/club",
    }
    broken = await admin.post(
        "/admin/providers/check", 200, **other(provider, issuer=f"{provider.url}/broken")
    )
    assert broken["problem"] and broken["issuer"] is None
    unreachable = await admin.refused(
        "/admin/providers", 422, **other(provider, issuer="http://127.0.0.1:1")
    )
    assert unreachable == "provider_unreachable"


async def test_only_admins(olena: Browser, provider: FakeProvider) -> None:
    assert (await olena.http.get("/api/admin/providers")).status_code == 403
    assert await olena.refused("/admin/providers", 403, **other(provider)) == "forbidden"


# Signing out when the provider says so


async def logout(browser: Browser, provider_id: str, token: str) -> int:
    response = await browser.http.post(
        f"/api/auth/backchannel-logout/{provider_id}", data={"logout_token": token}
    )
    assert response.headers["cache-control"] == "no-store"
    return response.status_code


async def test_provider_ends_one_session(
    new_browser: NewBrowser, browser: Browser, provider: FakeProvider
) -> None:
    phone, laptop = new_browser(), new_browser()
    await phone.sign_in("Olena", sid="on-phone")
    await laptop.sign_in("Olena", sid="on-laptop")
    token = provider.logout_token("keycloak", sid="on-phone")
    assert await logout(browser, "keycloak", token) == 200
    assert await phone.user() is None
    assert await laptop.user() is not None


async def test_provider_ends_all_of_someones_sessions(
    new_browser: NewBrowser, browser: Browser, provider: FakeProvider
) -> None:
    phone, laptop, other_person = new_browser(), new_browser(), new_browser()
    await phone.sign_in("Olena", sid="on-phone")
    await laptop.sign_in("Olena")
    await other_person.sign_in("Taras")
    assert (
        await logout(browser, "keycloak", provider.logout_token("keycloak", sub="id-of-Olena"))
        == 200
    )
    assert await phone.user() is None and await laptop.user() is None
    assert await other_person.user() is not None


@pytest.mark.parametrize(
    "claims",
    [
        {"aud": "another-app"},
        {"aud": "komora-staging"},  # Another app whose name has Komora's in it.
        {"aud": ["komora-staging", "another-app"]},
        {"iss": "http://elsewhere"},
        {"events": {}},
        {"nonce": "an-id-token"},
        {"iat": 1},
        {"sub": None},
        {"key": RSAKey.generate_key(2048, {"kid": "test"})},
    ],
)
async def test_provider_must_prove_it(
    browser: Browser, new_browser: NewBrowser, provider: FakeProvider, claims: dict[str, Any]
) -> None:
    olena = new_browser()
    await olena.sign_in("Olena")
    changes: dict[str, Any] = {"sub": "id-of-Olena"} | claims
    token = provider.logout_token("keycloak", **changes)
    assert await logout(browser, "keycloak", token) == 400
    assert await olena.user() is not None


async def test_another_provider_cannot_end_sessions(
    browser: Browser, new_browser: NewBrowser, provider: FakeProvider
) -> None:
    olena = new_browser()
    await olena.sign_in("Olena", sid="shared")
    token = provider.logout_token("company", sid="shared", sub="id-of-Olena")
    assert await logout(browser, "company", token) == 200
    assert await olena.user() is not None
    assert await logout(browser, "nothing", token) == 400
