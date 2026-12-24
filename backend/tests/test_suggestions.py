"""Reports of what the AI service got wrong. How it describes photos is tested in test_photos."""

from typing import Any

import pytest
from ai_service import PHOTO_MODEL, FakeAI
from conftest import Browser, picture
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora import reports, unsaved_photos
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


async def test_page_shows_what_the_ai_wrote(
    olena: Browser, settings: Settings, db: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    written, photo = await fill_in(olena)
    await olena.add_item(
        "Стрем'янка", photos=[photo], suggestion_id=written["id"]
    )  # No description.
    await olena.post(
        f"/suggestions/{written['id']}/report",
        204,
        wrong=["title"],
        comment="Не те.\n<b>Зовсім.</b>",
    )
    await fill_in(olena)

    await reports.main(settings)
    head, never_saved, reported = capsys.readouterr().out.split("<article>")
    assert "Descriptions: 2. With a reported mistake: 1. Never saved with a thing: 1." in head
    for part in (never_saved, reported):
        assert PHOTO_MODEL in part and part.count('src="data:image/webp;base64,') == 1
        assert "<dd>Драбина</dd>" in part and "<dd>Складана, з алюмінію.</dd>" in part
    assert "never saved with a thing" in never_saved and "<mark>" not in never_saved
    assert "never saved" not in reported and "<mark>reported</mark>" in reported
    assert "Name <mark>wrong</mark>" in reported and "Now: Стрем&#x27;янка" in reported
    assert "<dd>Now: <em>empty</em></dd>" in reported and reported.count("Now: ") == 2
    assert "Не те.\n&lt;b&gt;Зовсім.&lt;/b&gt;" in reported

    await db.execute(text("UPDATE photos SET created_at = now() - interval '2 days'"))
    await db.commit()
    await unsaved_photos.main(settings, delete_them=True)
    await reports.main(settings)
    never_saved = capsys.readouterr().out.split("<article>")[1]
    assert "Photos removed since: 1" in never_saved and "<img" not in never_saved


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
