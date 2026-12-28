from typing import Any

import pytest
from ai_service import FakeAI
from conftest import Browser
from conftest import Join
from conftest import in_days
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora.ai import AIUnavailable
from komora.worker import Worker

REQUESTS = "/communities/building-12/requests"


@pytest.fixture
async def request_(neighbour: Browser) -> Any:
    """Taras needs a ladder, and nobody shares one."""
    return await neighbour.post(REQUESTS, title="Драбина", details="Повісити люстру")


async def test_everyone_else_is_asked(
    olena: Browser, neighbour: Browser, join: Join, taras: Browser
) -> None:
    iryna = await join("Iryna")
    made = await neighbour.post(REQUESTS, title="Драбина", needed_until=in_days(3))
    for person in (olena, iryna):
        assert await person.told(lang="uk") == [
            "Драбина: Taras шукає цю річ. Може, маєте? (Building 12)"
        ]
        [listed] = await person.get(REQUESTS)
        assert listed["title"] == "Драбина" and not listed["mine"] and listed["open"]
        assert not (await person.get(f"/requests/{made['id']}"))["mine"]
    assert await neighbour.told() == []


async def test_other_communities_do_not_see_it(new_browser: Any, request_: Any) -> None:
    outsider: Browser = new_browser()
    await outsider.sign_in("Outsider")
    path = f"/requests/{request_['id']}"
    assert (await outsider.http.get(f"/api{path}")).status_code == 404
    assert (await outsider.http.get(f"/api{REQUESTS}")).status_code == 404
    assert await outsider.refused(REQUESTS, 404, title="Drill") == "not_found"
    assert await outsider.refused(f"{path}/close", 404) == "not_found"
    item = await outsider.add_item("Ladder", communities=[])
    assert await outsider.refused(f"{path}/offers", 404, item_id=item["id"]) == "not_found"
    fields = {"title": "Ladder", "category_id": "tools", "communities": []}
    answer = await outsider.http.post("/api/items", json=fields | {"answers_request": path[10:]})
    assert answer.status_code == 404
    assert len(await outsider.get("/items")) == 1  # The second one was not saved.


async def test_adding_what_someone_needs(
    olena: Browser, neighbour: Browser, join: Join, request_: Any
) -> None:
    iryna = await join("Iryna")
    item = await olena.add_item("Драбина 3 м", communities=[], answers_request=request_["id"])
    assert item["communities"] == [{"slug": "building-12", "name": "Building 12"}]
    assert await neighbour.told() == [
        "Драбина: Olena has this: Драбина 3 м. It's kept for you for two days"
    ]
    seen = await neighbour.get(f"/requests/{request_['id']}")
    assert seen["offers"] == 1 and seen["open"]
    [offer] = seen["items"]
    assert offer["by_owner"] and offer["kept_until"] == in_days(2)
    assert offer["item"]["title"] == "Драбина 3 м"

    # Whoever asked first gets to borrow it first.
    dates: dict[str, Any] = {"starts_on": in_days(1), "ends_on": in_days(1)}
    kept = {"until": in_days(2), "for_me": False}
    assert (await iryna.get(f"/items/{item['id']}"))["kept"] == kept
    assert await iryna.refused(f"/items/{item['id']}/loans", **dates) == "kept"
    assert (await neighbour.get(f"/items/{item['id']}"))["kept"] == kept | {"for_me": True}
    loan = await neighbour.ask(item, 1, 1)
    assert (await iryna.get(f"/items/{item['id']}"))["kept"] is None
    await iryna.ask(item, 5, 6)

    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    assert not (await neighbour.get(f"/requests/{request_['id']}"))["open"]
    assert await olena.get(REQUESTS) == []


async def test_first_go_ends(olena: Browser, join: Join, request_: Any, db: AsyncSession) -> None:
    item = await olena.add_item("Драбина", answers_request=request_["id"])
    await db.execute(text("UPDATE offers SET kept_until = :day"), {"day": in_days(-1)})
    await db.commit()
    iryna = await join("Iryna")
    assert (await iryna.get(f"/items/{item['id']}"))["kept"] is None
    await iryna.ask(item, 1, 1)


async def test_first_go_ends_with_the_request(
    olena: Browser, neighbour: Browser, join: Join, request_: Any
) -> None:
    item = await olena.add_item("Драбина", answers_request=request_["id"])
    await neighbour.post(f"/requests/{request_['id']}/close", status=200)
    await (await join("Iryna")).ask(item, 1, 1)


async def test_first_go_ends_when_it_is_no_longer_shared(olena: Browser, request_: Any) -> None:
    item = await olena.add_item("Драбина", answers_request=request_["id"])
    assert item["kept"]
    hidden = {"title": "Драбина", "category_id": "tools", "communities": []}
    changed = await olena.http.put(f"/api/items/{item['id']}", json=hidden)
    assert changed.json()["kept"] is None


async def test_nobody_answers_themselves(neighbour: Browser, request_: Any) -> None:
    item = await neighbour.add_item("Драбина")
    path = f"/requests/{request_['id']}/offers"
    assert await neighbour.refused(path, 403, item_id=item["id"]) == "forbidden"


async def test_offering_something_already_added(
    olena: Browser, neighbour: Browser, request_: Any
) -> None:
    item = await olena.add_item("Драбина", communities=[])
    path = f"/requests/{request_['id']}/offers"
    assert await neighbour.refused(path, 404, item_id=item["id"]) == "not_found"  # Not theirs.
    for _ in range(2):
        await olena.post(path, item_id=item["id"])
    assert len(await neighbour.told()) == 1
    assert await neighbour.titles() == ["Драбина"]


async def test_new_items_are_compared_with_requests(
    olena: Browser, neighbour: Browser, worker: Worker, ai: FakeAI, request_: Any
) -> None:
    await olena.add_item("Ladder")  # The same thing in another language.
    await olena.add_item("Чайник")
    await neighbour.add_item("Драбина")  # Their own.
    assert await neighbour.told() == []
    await worker.read_items()
    await worker.read_items()
    assert await neighbour.told() == ["Драбина: Someone added Ladder. Could it be what you need?"]
    [offer] = (await neighbour.get(f"/requests/{request_['id']}"))["items"]
    assert not offer["by_owner"] and offer["kept_until"] is None


async def test_only_the_same_community_is_compared(
    neighbour: Browser, new_browser: Any, worker: Worker, ai: FakeAI, request_: Any
) -> None:
    stranger: Browser = new_browser()
    await stranger.sign_in("Stranger")
    await stranger.post("/communities", name="Elsewhere")
    await stranger.add_item("Драбина", communities=["elsewhere"])
    await worker.read_items()
    assert await neighbour.told() == []


async def test_no_news_about_something_that_is_gone(
    olena: Browser,
    neighbour: Browser,
    worker: Worker,
    ai: FakeAI,
    request_: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    item = await olena.add_item("Драбина")
    question_vectors = worker._ai.question_vectors

    async def slowly(questions: list[str]) -> Any:
        await olena.http.delete(f"/api/items/{item['id']}")
        return await question_vectors(questions)

    monkeypatch.setattr(worker._ai, "question_vectors", slowly)
    await worker.read_items()
    assert await neighbour.told() == []


async def test_what_komora_noticed_can_still_be_offered(
    olena: Browser, neighbour: Browser, worker: Worker, ai: FakeAI, request_: Any
) -> None:
    item = await olena.add_item("Драбина")
    await worker.read_items()
    await olena.post(f"/requests/{request_['id']}/offers", item_id=item["id"])
    [offer] = (await neighbour.get(f"/requests/{request_['id']}"))["items"]
    assert offer["by_owner"] and offer["kept_until"] == in_days(2)
    assert len(await neighbour.told()) == 2


async def test_requests_are_compared_by_words_while_the_ai_service_is_down(
    olena: Browser,
    neighbour: Browser,
    worker: Worker,
    ai: FakeAI,
    db: AsyncSession,
    request_: Any,
) -> None:
    ai.down = True
    await olena.add_item("Драбину віддам")
    with pytest.raises(AIUnavailable):
        await worker.read_items()
    assert await neighbour.told() == []  # The service may be back in a moment.
    await db.execute(text("UPDATE shares SET shared_at = now() - interval '11 minutes'"))
    await db.commit()
    with pytest.raises(AIUnavailable):
        await worker.read_items()
    assert len(await neighbour.told()) == 1


async def test_closing(olena: Browser, neighbour: Browser, join: Join, request_: Any) -> None:
    iryna = await join("Iryna")
    path = f"/requests/{request_['id']}"
    assert not (await iryna.get(path))["can_close"]
    assert await iryna.refused(f"{path}/close", 403) == "forbidden"
    assert (await neighbour.get(path))["can_close"]
    assert (await olena.get(path))["can_close"]  # She looks after the community.
    closed = await olena.post(f"{path}/close", status=200)
    assert not closed["open"] and not closed["can_close"]
    assert await neighbour.get(REQUESTS) == []


async def test_a_request_ends_after_its_last_day(
    olena: Browser, neighbour: Browser, worker: Worker, ai: FakeAI
) -> None:
    today = await neighbour.post(REQUESTS, title="Drill", needed_until=in_days(0))
    over = await neighbour.post(REQUESTS, title="Tent", needed_until=in_days(-1))
    assert today["open"] and not over["open"]
    assert [r["title"] for r in await olena.get(REQUESTS)] == ["Drill"]
    await olena.add_item("Tent")
    await worker.read_items()
    assert await neighbour.told() == []
