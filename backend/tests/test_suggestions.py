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


async def test_reports_can_be_read(
    olena: Browser, settings: Settings, db: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await reports.main(settings)
    assert capsys.readouterr().out == "Nobody has reported a mistake yet.\n"

    written, photo = await fill_in(olena)
    await olena.add_item("Стрем'янка", photos=[photo], suggestion_id=written["id"])
    never_saved, other_photo = await fill_in(olena)
    for each in (written, never_saved):
        await olena.post(
            f"/suggestions/{each['id']}/report", 204, wrong=["title"], comment="Не те.\nЗовсім."
        )
    await reports.main(settings)
    first, second = capsys.readouterr().out.strip().split("\n\n")
    assert first.split(", ", 1)[1] == (
        f"{PHOTO_MODEL}\n"
        "  name: Драбина\n"
        "    is wrong, and now says: Стрем'янка\n"
        "  description: Складана, з алюмінію.\n"
        "  category: tools\n"
        "  They say: Не те.\n"
        "    Зовсім.\n"
        f"  Photos: {photo}-large.webp"
    )
    assert "    is wrong\n" in second
    assert second.endswith(f"  Photos: unsaved/{other_photo}-large.webp")

    await db.execute(text("UPDATE photos SET created_at = now() - interval '2 days'"))
    await db.commit()
    await unsaved_photos.main(settings, delete_them=True)
    await reports.main(settings)
    assert capsys.readouterr().out.strip().endswith("  Photos: removed since")


async def test_what_nobody_saved_or_reported_is_cleaned_up(
    olena: Browser, worker: Worker, ai: FakeAI, db: AsyncSession
) -> None:
    saved, photo = await fill_in(olena)
    await olena.add_item("Драбина", photos=[photo], suggestion_id=saved["id"])
    (reported, _), (forgotten, _) = await fill_in(olena), await fill_in(olena)
    await olena.post(f"/suggestions/{reported['id']}/report", 204, wrong=["title"])
    await db.execute(text("UPDATE suggestions SET created_at = now() - interval '2 days'"))
    await db.commit()
    new, _ = await fill_in(olena)
    await worker.clean_up()
    left = {str(id) for id in await db.scalars(text("SELECT id FROM suggestions"))}
    assert left == {saved["id"], reported["id"], new["id"]} and forgotten["id"] not in left
