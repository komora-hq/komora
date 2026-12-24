import pytest
from ai_service import FakeAI
from conftest import Browser

from komora.worker import Worker


@pytest.fixture
async def shelf(olena: Browser) -> Browser:
    """Olena, with a few things to lend."""
    for title, category, other_names in (
        ("Драбина алюмінієва 5 м", "tools", ""),
        ("М'ясорубка Bosch", "kitchen", ""),
        ("Дриль Bosch", "tools", ""),
        ("Folding chairs", "home", ""),
        ("Намет тримісний", "outdoors", "tent, палатка"),
    ):
        await olena.add_item(title, category_id=category, other_names=other_names)
    return olena


@pytest.mark.parametrize(
    ("q", "found"),
    [
        ("драбину", "Драбина алюмінієва 5 м"),
        ("драбиною", "Драбина алюмінієва 5 м"),
        ("ДРАБИНА", "Драбина алюмінієва 5 м"),
        ("драб", "Драбина алюмінієва 5 м"),
        ("алюмінієву драбину", "Драбина алюмінієва 5 м"),
        ("драбина 5", "Драбина алюмінієва 5 м"),
        ("м'ясорубку", "М'ясорубка Bosch"),
        ("м’ясорубкою", "М'ясорубка Bosch"),
        ("м`ясо", "М'ясорубка Bosch"),
        ("chair", "Folding chairs"),
        ("fold", "Folding chairs"),
        ("tent", "Намет тримісний"),
        ("tents", "Намет тримісний"),
    ],
)
async def test_words_are_found_in_any_form(shelf: Browser, q: str, found: str) -> None:
    result = await shelf.get("/communities/building-12/items", q=q)
    assert [item["title"] for item in result["items"]] == [found]
    assert result["total"] == 1 and not result["misspelt"]


@pytest.mark.parametrize(
    "q", ["дрбина", "драбына", "мясорубка", "палатку", "foldng chairs", "алюмінева драбина"]
)
async def test_misspelt_words_are_found(shelf: Browser, q: str) -> None:
    result = await shelf.get("/communities/building-12/items", q=q)
    assert len(result["items"]) == 1 and result["misspelt"]


@pytest.mark.parametrize("q", ["космічний корабель", "spaceship", "' & | ! :* )", "a:b"])
async def test_nothing_fits(shelf: Browser, q: str) -> None:
    result = await shelf.get("/communities/building-12/items", q=q)
    assert result == {"total": 0, "categories": [], "items": [], "misspelt": False}


async def test_counts_in_selected_categories(shelf: Browser) -> None:
    path = "/communities/building-12/items"
    everything = await shelf.get(path)
    counts = {category["id"]: category["count"] for category in everything["categories"]}
    assert counts == {"tools": 2, "kitchen": 1, "home": 1, "outdoors": 1}
    assert everything["total"] == 5

    some = await shelf.get(path, category=["tools", "kitchen"])
    assert some["total"] == 3 and len(some["items"]) == 3
    # The other counts stay, so that people can add another category.
    assert some["categories"] == everything["categories"]

    bosch = await shelf.get(path, q="bosch", category="kitchen")
    assert bosch["total"] == 1 and bosch["items"][0]["title"] == "М'ясорубка Bosch"
    assert {c["id"]: c["count"] for c in bosch["categories"]} == {"tools": 1, "kitchen": 1}


async def test_titles_come_before_descriptions(olena: Browser) -> None:
    await olena.add_item("Drill bits", description="They fit any drill. A drill is not included.")
    await olena.add_item("Wall plugs", description="For the drill")
    await olena.add_item("Drill")
    assert await olena.titles("drill") == ["Drill bits", "Drill", "Wall plugs"]
    assert await olena.titles() == ["Drill", "Wall plugs", "Drill bits"]  # The newest first.


async def test_more_than_one_page(olena: Browser) -> None:
    for number in range(30):
        await olena.add_item(f"Chair {number}")
    first, second = await olena.titles("chair"), await olena.titles("chair", offset=24)
    assert (len(first), len(second), len({*first, *second})) == (24, 6, 30)
    assert (await olena.get("/communities/building-12/items", offset=24))["total"] == 30


async def test_other_communities_are_not_counted(shelf: Browser) -> None:
    await shelf.post("/communities", name="Office")
    await shelf.add_item("Драбина офісна", communities=["office"])
    assert (await shelf.get("/communities/building-12/items", q="драбина"))["total"] == 1
    assert (await shelf.get("/communities/office/items"))["total"] == 1


async def test_search_by_meaning(shelf: Browser, worker: Worker, ai: FakeAI) -> None:
    await worker.read_items()
    path = "/communities/building-12/items/similar"
    similar = await shelf.get(path, q="something to reach the ceiling")
    assert [item["title"] for item in similar] == ["Драбина алюмінієва 5 м"]
    assert ai.read[-1].startswith("Instruct: ") and ai.read[-1].endswith("reach the ceiling")
    assert await shelf.get(path, q="something to reach the ceiling", category="kitchen") == []
    assert await shelf.get(path, q="spaceship") == []


async def test_similar_items_leave_out_what_words_found(shelf: Browser, worker: Worker) -> None:
    await shelf.add_item("Стрем'янка", other_names="висока")
    await worker.read_items()
    assert await shelf.titles("драбина") == ["Драбина алюмінієва 5 м"]
    similar = await shelf.get("/communities/building-12/items/similar", q="драбина")
    assert [item["title"] for item in similar] == ["Стрем'янка"]


async def test_search_works_while_the_ai_service_does_not(shelf: Browser, ai: FakeAI) -> None:
    ai.down = True
    assert await shelf.titles("драбину") == ["Драбина алюмінієва 5 м"]
    assert await shelf.get("/communities/building-12/items/similar", q="драбину") == []
