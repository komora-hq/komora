"""Reports of what the AI service got wrong. How it describes photos is tested in test_photos."""

from typing import Any

import pytest
from ai_service import PHOTO_MODEL
from ai_service import FakeAI
from conftest import Browser
from conftest import picture
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora import unsaved_photos
from komora.settings import Settings
from komora.worker import Worker

pytestmark = pytest.mark.usefixtures("ai")


async def fill_in(browser: Browser) -> tuple[Any, str]:
    """Let the AI service describe a photo. Returns what it wrote, and the photo's id."""
    uploaded = await browser.http.post("/api/photos", files={"file": ("photo.jpg", picture())})
    photo: str = uploaded.json()["id"]
    written = await browser.post("/items/suggestion", 200, photos=[photo], language="uk")
    return written, photo


async def test_owner_reports_a_mistake(olena: Browser, neighbour: Browser) -> None:
    written, photo = await fill_in(olena)
    item = await olena.add_item("Стрем'янка", photos=[photo], suggestion_id=written["id"])
    assert item["suggestion"] == written

    path = f"/suggestions/{written['id']}/report"
    # The others see the item, but not who or what wrote about it.
    assert (await neighbour.get(f"/items/{item['id']}"))["suggestion"] is None
    assert await neighbour.refused(path, 404, wrong=["title"]) == "not_found"
    assert not (await olena.get(f"/items/{item['id']}"))["suggestion"]["reported"]

    await olena.post(path, 204, wrong=["title"], comment="Це стрем'янка")
    assert (await olena.get(f"/items/{item['id']}"))["suggestion"]["reported"]
    # Changing the item later does not lose it.
    fields = {"title": "Стрем'янка", "category_id": "tools", "communities": []}
    await olena.http.put(f"/api/items/{item['id']}", json=fields)
    assert (await olena.get(f"/items/{item['id']}"))["suggestion"]["reported"]


async def test_only_your_own_suggestion_is_linked(olena: Browser, neighbour: Browser) -> None:
    written, photo = await fill_in(olena)
    theirs = await neighbour.add_item("Драбина", suggestion_id=written["id"])
    assert theirs["suggestion"] is None
    mine = await olena.add_item("Драбина", photos=[photo], suggestion_id=written["id"])
    assert mine["suggestion"]["id"] == written["id"]


async def test_admins_see_what_the_ai_wrote(
    olena: Browser, admin: Browser, settings: Settings, db: AsyncSession
) -> None:
    written, photo = await fill_in(olena)
    await olena.add_item("Стрем'янка", photos=[photo], suggestion_id=written["id"])
    await olena.post(f"/suggestions/{written['id']}/report", 204, wrong=["title"], comment="Не те.")
    _, unsaved = await fill_in(olena)

    assert (await olena.http.get("/api/admin/ai-answers")).status_code == 403
    found = await admin.get("/admin/ai-answers")
    assert (found["reported"], found["never_saved"]) == (1, 1)
    never_saved, reported = found["answers"]
    assert never_saved["now"] is None and never_saved["reported_at"] is None
    assert reported["written"] == {
        "title": "Драбина",
        "description": "Складана, з алюмінію.",
        "category_id": "tools",
    }
    assert reported["now"] == {"title": "Стрем'янка", "description": "", "category_id": "tools"}
    assert (reported["wrong"], reported["comment"], reported["model"]) == (
        ["title"],
        "Не те.",
        PHOTO_MODEL,
    )
    for answer, shown in ((never_saved, unsaved), (reported, photo)):
        assert answer["photos"] == [shown]
        assert (await admin.http.get(f"/api/photos/{shown}/small")).status_code == 200

    await db.execute(text("UPDATE photos SET created_at = now() - interval '2 days'"))
    await db.commit()
    await unsaved_photos.main(settings, delete_them=True)
    never_saved = (await admin.get("/admin/ai-answers"))["answers"][0]
    assert (never_saved["photos"], never_saved["photos_removed"]) == ([], 1)


async def test_admins_only_see_photos_the_ai_saw(
    olena: Browser, admin: Browser, db: AsyncSession
) -> None:
    uploaded = await olena.http.post("/api/photos", files={"file": ("a.jpg", picture())})
    photo = uploaded.json()["id"]
    assert (await admin.http.get(f"/api/photos/{photo}/small")).status_code == 404
    _, seen = await fill_in(olena)
    await db.execute(text("UPDATE suggestions SET created_at = now() - interval '31 days'"))
    await db.commit()
    assert (await admin.http.get(f"/api/photos/{seen}/small")).status_code == 404


async def test_what_nobody_saved_or_reported_is_cleaned_up(
    olena: Browser, worker: Worker, ai: FakeAI, db: AsyncSession
) -> None:
    saved, photo = await fill_in(olena)
    await olena.add_item("Драбина", photos=[photo], suggestion_id=saved["id"])
    (reported, _), (forgotten, _) = await fill_in(olena), await fill_in(olena)
    await olena.post(f"/suggestions/{reported['id']}/report", 204, wrong=["title"])
    left = []
    for days in (29, 31):
        earlier = "UPDATE suggestions SET created_at = now() - make_interval(days => :days)"
        await db.execute(text(earlier), {"days": days})
        await db.commit()
        await worker.clean_up()
        left.append({str(id) for id in await db.scalars(text("SELECT id FROM suggestions"))})
    kept = {saved["id"], reported["id"]}
    assert left == [kept | {forgotten["id"]}, kept]
