from typing import Any

from conftest import Browser
from conftest import Join
from conftest import NewBrowser
from conftest import picture
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def upload(browser: Browser) -> Any:
    response = await browser.http.post("/api/photos", files={"file": ("photo.jpg", picture())})
    assert response.status_code == 201, response.text
    return response.json()


async def delete_account(browser: Browser, status: int = 200) -> Any:
    response = await browser.http.delete("/api/me")
    assert response.status_code == status, response.text
    return response.json()


async def count(db: AsyncSession, table: str) -> int:
    found: int = await db.scalar(text(f"SELECT count(*) FROM {table}"))
    return found


async def test_the_site_says_who_runs_it(browser: Browser) -> None:
    session = await browser.get("/session")
    assert session["site"] == {
        "operator": "Building 12 Association",
        "contact_email": "privacy@komora.test",
        "operator_address": None,
        "hosting": None,
        "privacy_url": None,
        "terms_url": None,
        "session_days": 30,
        "emails": True,
        "telegram": True,
        "ai_search": True,
        "ai_text": True,
    }
    keycloak = session["providers"][0]
    assert keycloak["account_url"] == f"{browser.provider.url}/keycloak/account"
    assert session["signed_in_with"] is None
    await browser.sign_in("Olena")
    assert (await browser.get("/session"))["signed_in_with"] == "keycloak"


async def test_deleting_an_account_takes_everything_with_it(
    olena: Browser, new_browser: NewBrowser, app: FastAPI, db: AsyncSession
) -> None:
    photo = await upload(olena)
    await olena.add_item("Ladder", photos=[photo["id"]])
    unsaved = await upload(olena)
    await olena.post("/communities/building-12/requests", title="Tent")
    files = [f"{photo['id']}-large.webp", f"unsaved/{unsaved['id']}-large.webp"]
    assert all(app.state.photos.read(file) for file in files)

    signed_out = await delete_account(olena)
    assert signed_out["redirect_to"].startswith(f"{olena.provider.url}/keycloak/logout?")
    assert await olena.user() is None
    assert not any(app.state.photos.read(file) for file in files)
    for table in ("users", "communities", "items", "photos", "requests", "login_sessions"):
        assert await count(db, table) == 0, table

    # Signing in again starts afresh.
    await olena.sign_in("Olena", email="olena@example.org", email_verified=True)
    assert await olena.get("/communities") == []


async def test_owners_hand_their_communities_over_first(olena: Browser, join: Join) -> None:
    taras = await join("Taras")
    assert (await delete_account(olena, 409))["code"] == "owner_must_hand_over"
    them = await taras.user()
    assert them
    handed = await olena.http.patch(
        f"/api/communities/building-12/members/{them['id']}", json={"role": "owner"}
    )
    assert handed.is_success
    await delete_account(olena)
    assert [member["name"] for member in await taras.get("/communities/building-12/members")] == [
        "Taras"
    ]


async def test_lent_things_come_back_first(olena: Browser, neighbour: Browser) -> None:
    ladder = await olena.add_item("Ladder")
    loan = await neighbour.ask(ladder, 1, 2)
    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    assert (await delete_account(neighbour, 409))["code"] == "loans_open"
    await olena.post(f"/loans/{loan['id']}/return", status=200)
    await delete_account(neighbour)
    # The loan goes with the borrower, and the thing can be lent again.
    assert (await olena.get(f"/items/{ladder['id']}"))["title"] == "Ladder"


async def test_only_asked_for_loans_go_with_the_account(
    olena: Browser, neighbour: Browser, db: AsyncSession
) -> None:
    ladder = await olena.add_item("Ladder")
    await neighbour.ask(ladder, 1, 2)
    await delete_account(neighbour)
    assert await count(db, "loans") == 0


async def test_signed_out_people_cannot_delete_or_download(browser: Browser) -> None:
    assert (await delete_account(browser, 401))["code"] == "signed_out"
    assert (await browser.http.get("/api/me/data")).status_code == 401


async def test_downloading_everything_about_yourself(olena: Browser, neighbour: Browser) -> None:
    photo = await upload(olena)
    ladder = await olena.add_item("Ladder", description="Three metres", photos=[photo["id"]])
    loan = await neighbour.ask(ladder, 1, 2, note="For the ceiling")
    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    await olena.post("/communities/building-12/requests", title="Tent")

    response = await olena.http.get("/api/me/data")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="komora-data.json"'
    data = response.json()
    assert data["account"]["email"] == "olena@example.org"
    assert data["account"]["contacts"]["telegram"] == "Olena_tg"
    assert [sign_in["subject"] for sign_in in data["sign_ins"]] == ["id-of-Olena"]
    assert [(c["slug"], c["role"]) for c in data["communities"]] == [("building-12", "owner")]
    [thing] = data["things"]
    assert (thing["title"], thing["description"], thing["shared_in"]) == (
        "Ladder",
        "Three metres",
        ["building-12"],
    )
    assert thing["photos"][0]["address"].endswith(f"/api/photos/{photo['id']}/large")
    assert [(lent["thing"], lent["borrower"], lent["note"]) for lent in data["lent"]] == [
        ("Ladder", "Taras", "For the ceiling")
    ]
    assert data["borrowed"] == []
    assert [request["title"] for request in data["requests"]] == ["Tent"]
    assert [n["kind"] for n in data["notifications"]] == ["loan_requested"]

    borrowed = (await neighbour.get("/me/data"))["borrowed"]
    assert [(loan["thing"], loan["owner"], loan["status"]) for loan in borrowed] == [
        ("Ladder", "Olena", "accepted")
    ]
