"""The people and things to try Komora out with."""

from datetime import UTC
from datetime import datetime
from email.message import EmailMessage

from ai_service import FakeAI
from conftest import NewBrowser
from fastapi import FastAPI

from komora.sample_data import add_things
from komora.sample_data.things import PEOPLE
from komora.sample_data.things import THINGS
from komora.settings import Settings
from komora.worker import Worker


async def test_there_is_something_to_see_for_everyone(
    app: FastAPI,
    settings: Settings,
    worker: Worker,
    ai: FakeAI,
    outbox: list[EmailMessage],
    new_browser: NewBrowser,
) -> None:
    accounts = {name: f"id-of-{name}" for name in PEOPLE}
    for _ in range(2):  # The second time changes nothing.
        async with app.state.db.begin() as db:
            await add_things(
                db, app.state.photos, settings.oidc_providers[0], accounts, datetime.now(UTC)
            )

    people = {name: new_browser() for name in PEOPLE}
    for username, browser in people.items():
        name = f"{PEOPLE[username].first_name} {PEOPLE[username].last_name}"
        await browser.sign_in(username, name=name, email=f"{username}@example.org")
    olena, taras, iryna, emma = people.values()

    shelves = await taras.get("/communities/sadova-12/items")
    assert [item["title"] for item in shelves["items"]] == [thing.title for thing in THINGS]
    for item in shelves["items"]:
        if item["photo"]:
            photo = await taras.http.get(f"/api/photos/{item['photo']['id']}/small")
            assert photo.headers["content-type"] == "image/webp"
    english = await taras.get("/communities/sadova-12/items", q="ladder")
    assert [item["title"] for item in english["items"]] == ["Драбина, 3 м"]
    assert [c["name"] for c in await olena.get("/communities")] == ["The office", "Садова, 12"]
    assert [c["name"] for c in await taras.get("/communities")] == ["Садова, 12"]
    statuses = {
        name: [loan["status"] for loan in await b.get("/loans")] for name, b in people.items()
    }
    assert statuses == {
        "olena": ["accepted", "accepted", "requested", "returned"],
        "taras": ["accepted", "requested", "requested", "accepted", "declined"],
        "iryna": ["accepted", "returned"],
        "emma": ["requested", "accepted", "declined", "returned", "returned"],
    }
    assert len(await taras.told()) == 3
    assert await iryna.told() == []
    assert await emma.told() == [
        "Sewing machine: Олена Коваль has this: Швейна машинка. It's kept for you for two days",
        "Відпарювач: Ірина Мельник is looking for this. Do you have one? (Садова, 12)",
    ]

    await worker.read_items()
    assert ai.asked == []  # A text model would need minutes to describe everything.
    await worker.send_emails()
    assert outbox == []
