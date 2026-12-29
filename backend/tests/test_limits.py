"""The limits of each plan, and what people see when they reach one."""

from dataclasses import replace
from email.message import EmailMessage
from typing import Any

import pytest
from ai_service import FakeAI
from conftest import Browser
from conftest import Join
from conftest import NewBrowser
from conftest import picture
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora.limits import PLANS
from komora.models import Plan
from komora.worker import Worker

pytestmark = pytest.mark.usefixtures("ai")


async def set_plan(db: AsyncSession, plan: str, slug: str = "building-12") -> None:
    await db.execute(text("UPDATE communities SET plan = :plan WHERE slug = :slug"), locals())
    await db.commit()


async def uses_go_back(db: AsyncSession, days: int) -> None:
    """Also the photos, which are limited too."""
    for table in ("uses", "photos"):
        earlier = f"UPDATE {table} SET created_at = created_at - make_interval(days => :days)"
        await db.execute(text(earlier), {"days": days})
    await db.commit()


async def fill_in(browser: Browser, status: int = 200) -> Any:
    """Ask the AI about a new photo, so that it is never an answer it gave before."""
    uploaded = await browser.http.post("/api/photos", files={"file": ("photo.jpg", picture())})
    question = {"photos": [uploaded.json()["id"]], "language": "en"}
    return await browser.post("/items/suggestion", status, **question)


async def test_ai_is_limited_per_day(olena: Browser, db: AsyncSession, ai: FakeAI) -> None:
    await set_plan(db, "free")
    for _ in range(5):
        await fill_in(olena)
    assert await fill_in(olena, 429) == {"code": "ai_limit_day", "limit": 5}
    assert len(ai.shown) == 5

    await set_plan(db, "plus")
    await fill_in(olena)


async def test_ai_is_limited_per_month(
    olena: Browser, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await set_plan(db, "free")
    monkeypatch.setitem(PLANS, Plan.FREE, replace(PLANS[Plan.FREE], ai_per_day=None))
    used = (
        "INSERT INTO uses (id, user_id, kind) SELECT gen_random_uuid(), id, 'photo_ai' FROM users"
    )
    for _ in range(20):
        await db.execute(text(used))
    await db.commit()
    assert await fill_in(olena, 429) == {"code": "ai_limit_month", "limit": 20}
    # Last month's do not count.
    await uses_go_back(db, 32)
    await fill_in(olena)


async def test_the_largest_plan_counts(olena: Browser, join: Join, db: AsyncSession) -> None:
    await set_plan(db, "free")
    taras = await join("Taras")
    await taras.post("/communities", name="Unlimited club")
    for _ in range(6):
        await fill_in(taras)


async def test_unanswered_questions_do_not_count(
    olena: Browser, db: AsyncSession, ai: FakeAI
) -> None:
    await set_plan(db, "free")
    ai.down = True
    for _ in range(6):
        await fill_in(olena, 422)
    ai.down = False
    await fill_in(olena)
    used = await db.scalar(text("SELECT count(*) FROM uses WHERE kind = 'photo_ai'"))
    assert used == 1


async def test_new_communities_get_the_server_plan(
    olena: Browser, app: FastAPI, monkeypatch: pytest.MonkeyPatch, db: AsyncSession
) -> None:
    live = app.state.live
    monkeypatch.setattr(live, "settings", live.settings.model_copy(update={"plan": "free"}))
    await olena.post("/communities", name="Free club")
    plans = await db.execute(text("SELECT slug, plan FROM communities ORDER BY slug"))
    assert dict(plans.all()) == {"building-12": "unlimited", "free-club": "free"}


async def test_a_daily_budget_for_all_of_komora(
    olena: Browser, admin: Browser, ai: FakeAI, outbox: list[EmailMessage], db: AsyncSession
) -> None:
    form = (await admin.get("/admin/settings"))["ai"]
    del form["key_set"], form["changed"], form["photos_today"]
    await admin.http.put("/api/admin/settings/ai", json=form | {"daily_budget": 0.002})
    await fill_in(olena)
    assert (await olena.get("/session"))["photo_suggestions"]
    assert not outbox
    await fill_in(olena)  # This one spends the rest.

    assert not (await olena.get("/session"))["photo_suggestions"]
    assert await fill_in(olena, 503) == {"code": "ai_budget_used"}
    assert len(ai.shown) == 2
    [email] = outbox
    assert email["To"] == "boss@example.org"
    assert email["Subject"] == "Komora's AI has stopped for today"
    assert "about 0.002 today" in email.get_content()
    assert (await admin.get("/admin/settings"))["ai"]["photos_today"] == 2

    # It starts again the next day.
    await uses_go_back(db, 1)
    assert (await olena.get("/session"))["photo_suggestions"]
    await fill_in(olena)


def lower(monkeypatch: pytest.MonkeyPatch, **limits: int) -> None:
    """Make the free plan smaller, so that a test needs to add fewer things."""
    monkeypatch.setitem(PLANS, Plan.FREE, replace(PLANS[Plan.FREE], **limits))


async def upload(browser: Browser, count: int) -> list[str]:
    files = {"file": ("photo.jpg", picture())}
    return [
        (await browser.http.post("/api/photos", files=files)).json()["id"] for _ in range(count)
    ]


async def test_things_per_person(
    olena: Browser, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await set_plan(db, "free")
    lower(monkeypatch, items=2)
    first = await olena.add_item("Драбина")
    await olena.add_item("Дриль")
    refused = await olena.http.post("/api/items", json=NEW_ITEM)
    assert (refused.status_code, refused.json()) == (409, {"code": "item_limit", "limit": 2})
    await olena.http.delete(f"/api/items/{first['id']}")
    await olena.add_item("Намет")


NEW_ITEM = {"title": "Намет", "category_id": "tools", "communities": []}


async def test_photos_per_thing(olena: Browser, db: AsyncSession) -> None:
    before = await olena.add_item("Драбина", photos=await upload(olena, 4))
    await set_plan(db, "free")
    assert (await olena.get("/session"))["photos_per_item"] == 3
    refused = await olena.http.post(
        "/api/items", json=NEW_ITEM | {"photos": await upload(olena, 4)}
    )
    assert (refused.status_code, refused.json()) == (409, {"code": "photo_limit", "limit": 3})

    # What it had before the plan was smaller stays, but it cannot get more.
    path = f"/api/items/{before['id']}"
    kept = [photo["id"] for photo in before["photos"]]
    assert (await olena.http.put(path, json=NEW_ITEM | {"photos": kept})).status_code == 200
    more = NEW_ITEM | {"photos": [*kept, *await upload(olena, 1)]}
    assert (await olena.http.put(path, json=more)).status_code == 409


async def test_people_per_community(
    olena: Browser,
    join: Join,
    new_browser: NewBrowser,
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await set_plan(db, "free")
    lower(monkeypatch, members=2)
    taras = await join("Taras")
    invite = await olena.post("/communities/building-12/invites")
    accept = f"/invites/{invite['url'].rsplit('/', 1)[1]}/accept"
    iryna = new_browser()
    await iryna.sign_in("Iryna")
    refused = await iryna.http.post(f"/api{accept}")
    assert (refused.status_code, refused.json()) == (409, {"code": "community_full", "limit": 2})
    await taras.post(accept, 200)  # Already in it, so nothing changes.

    await taras.post("/communities/building-12/leave", 204)
    await iryna.post(accept, 200)


async def test_communities_one_person_starts(
    olena: Browser, db: AsyncSession, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    await set_plan(db, "free")
    live = app.state.live
    monkeypatch.setattr(live, "settings", live.settings.model_copy(update={"plan": Plan.FREE}))
    await olena.post("/communities", name="Garden club")
    refused = await olena.http.post("/api/communities", json={"name": "Chess club"})
    assert (refused.status_code, refused.json()) == (409, {"code": "community_limit", "limit": 2})


async def test_open_requests_per_person(
    olena: Browser, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await set_plan(db, "free")
    lower(monkeypatch, open_requests=2)
    path = "/communities/building-12/requests"
    first = await olena.post(path, title="Драбина")
    await olena.post(path, title="Намет")
    refused = await olena.http.post(f"/api{path}", json={"title": "Дриль"})
    assert (refused.status_code, refused.json()) == (409, {"code": "request_limit", "limit": 2})
    await olena.post(f"/requests/{first['id']}/close", 200)
    await olena.post(path, title="Дриль")


async def test_photo_uploads_per_day(
    olena: Browser, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await set_plan(db, "free")
    lower(monkeypatch, uploads_per_day=2)
    [first, _] = await upload(olena, 2)
    # Removing a photo does not give the upload back.
    await olena.http.delete(f"/api/photos/{first}")
    refused = await olena.http.post("/api/photos", files={"file": ("photo.jpg", picture())})
    assert (refused.status_code, refused.json()) == (429, {"code": "upload_limit", "limit": 2})
    await uses_go_back(db, 1)
    await upload(olena, 1)


async def test_admins_see_usage_and_change_plans(
    olena: Browser, join: Join, admin: Browser, db: AsyncSession
) -> None:
    taras = await join("Taras")
    await olena.add_item("Драбина")
    await fill_in(olena)
    await fill_in(olena)
    await fill_in(taras)
    await uses_go_back(db, 40)
    await fill_in(olena)

    assert (await olena.http.get("/api/admin/usage")).status_code == 403
    usage = await admin.get("/admin/usage")
    assert (usage["ai_today"], usage["ai_month"]) == (1, 1)
    [person] = usage["people"]
    assert (person["name"], person["ai_today"], person["ai_month"]) == ("Olena", 1, 1)
    assert usage["communities"] == [
        {
            "slug": "building-12",
            "name": "Building 12",
            "plan": "unlimited",
            "members": 2,
            "items": 1,
            "ai_month": 1,
        }
    ]

    await admin.http.put("/api/admin/communities/building-12/plan", json={"plan": "free"})
    assert (await admin.get("/admin/usage"))["communities"][0]["plan"] == "free"
    assert (await olena.get("/session"))["photos_per_item"] == 3
    missing = await admin.http.put("/api/admin/communities/nowhere/plan", json={"plan": "free"})
    assert missing.status_code == 404


async def test_admins_block_someone_from_the_ai(olena: Browser, admin: Browser, ai: FakeAI) -> None:
    olena_id = (await olena.user() or {})["id"]
    path = f"/api/admin/people/{olena_id}/ai"
    assert (await olena.http.put(path, json={"blocked": True})).status_code == 403
    assert (await admin.http.put(path, json={"blocked": True})).status_code == 204
    assert await fill_in(olena, 403) == {"code": "ai_blocked"}
    # Someone who is blocked is listed, even without using the AI.
    [person] = (await admin.get("/admin/usage"))["people"]
    assert (person["id"], person["ai_blocked"], person["ai_month"]) == (olena_id, True, 0)

    await admin.http.put(path, json={"blocked": False})
    await fill_in(olena)
    assert len(ai.shown) == 1


async def test_old_uses_are_deleted(olena: Browser, db: AsyncSession, worker: Worker) -> None:
    await fill_in(olena)
    await uses_go_back(db, 61)
    await fill_in(olena)
    await uses_go_back(db, 2)
    await worker.clean_up()
    assert await db.scalar(text("SELECT count(*) FROM uses WHERE kind = 'photo_ai'")) == 1
