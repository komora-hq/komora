"""The limits of each plan, and what people see when they reach one."""

from dataclasses import replace
from email.message import EmailMessage
from typing import Any

import pytest
from ai_service import FakeAI
from conftest import Browser
from conftest import Join
from conftest import picture
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora.limits import PLANS
from komora.models import Plan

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
    used = await db.scalar(text("SELECT count(*) FROM uses"))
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
