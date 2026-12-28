import pytest
from ai_service import FakeAI
from conftest import Browser, Join

LADDER = "Драбина 5 м"


async def test_neighbours_see_what_someone_shares(olena: Browser, neighbour: Browser) -> None:
    item = await olena.add_item(LADDER, description="Важка, беріть удвох")
    seen = await neighbour.get(f"/items/{item['id']}")
    assert (seen["title"], seen["description"], seen["owner"]["name"], seen["mine"]) == (
        LADDER,
        "Важка, беріть удвох",
        "Olena",
        False,
    )
    assert seen["communities"] == [{"slug": "building-12", "name": "Building 12"}]
    assert await neighbour.titles() == [LADDER]


async def test_people_outside_do_not_see_it(olena: Browser, taras: Browser) -> None:
    item = await olena.add_item(LADDER)
    path = f"/api/items/{item['id']}"
    dates = {"starts_on": "2030-01-01", "ends_on": "2030-01-02"}
    for response in (
        await taras.http.get(path),
        await taras.http.put(path, json={"title": "x", "category_id": "tools", "communities": []}),
        await taras.http.delete(path),
        await taras.http.post(f"{path}/loans", json=dates),
        await taras.http.get("/api/communities/building-12/items"),
        await taras.http.get("/api/communities/building-12/items/similar?q=ladder"),
    ):
        assert response.status_code == 404 and response.json() == {"code": "not_found"}


async def test_neighbours_cannot_change_it(olena: Browser, neighbour: Browser) -> None:
    item = await olena.add_item(LADDER)
    path = f"/api/items/{item['id']}"
    changed = {"title": "Mine now", "category_id": "tools", "communities": []}
    assert (await neighbour.http.put(path, json=changed)).status_code == 404
    assert (await neighbour.http.delete(path)).status_code == 404
    assert (await olena.get(f"/items/{item['id']}"))["title"] == LADDER


async def test_one_item_in_two_communities(olena: Browser, taras: Browser, join: Join) -> None:
    """Olena is Taras's neighbour and colleague. Iryna only knows him from the office."""
    await join("Taras", taras)
    await taras.post("/communities", name="Office")
    invite = await taras.post("/communities/office/invites")
    token = invite["url"].rsplit("/", 1)[1]
    iryna = await join("Iryna")
    await iryna.post(f"/invites/{token}/accept", status=200)

    item = await taras.add_item(LADDER, communities=["building-12", "office"])
    path = f"/items/{item['id']}"
    assert [c["slug"] for c in (await taras.get(path))["communities"]] == ["building-12", "office"]
    # Olena is not in the office, so she does not learn that it exists.
    assert [c["slug"] for c in (await olena.get(path))["communities"]] == ["building-12"]

    fields = {"title": LADDER, "category_id": "tools", "communities": ["office"]}
    assert (await taras.http.put(f"/api{path}", json=fields)).status_code == 200
    assert await olena.titles() == []
    assert (await olena.http.get(f"/api{path}")).status_code == 404
    assert (await iryna.get(path))["title"] == LADDER


async def test_sharing_needs_membership(taras: Browser, olena: Browser) -> None:
    fields = {"title": LADDER, "category_id": "tools", "communities": ["building-12"]}
    assert (await taras.http.post("/api/items", json=fields)).status_code == 404
    assert await taras.get("/items") == []


async def test_something_not_shared_yet_is_private(olena: Browser, neighbour: Browser) -> None:
    item = await olena.add_item(LADDER, communities=[])
    [mine] = await olena.get("/items")
    assert mine["title"] == LADDER and mine["communities"] == []
    assert (await neighbour.http.get(f"/api/items/{item['id']}")).status_code == 404


async def test_deleting(olena: Browser, neighbour: Browser) -> None:
    item = await olena.add_item(LADDER)
    assert (await olena.http.delete(f"/api/items/{item['id']}")).status_code == 204
    assert await neighbour.titles() == [] and await olena.get("/items") == []
    assert (await olena.http.get(f"/api/items/{item['id']}")).status_code == 404


@pytest.mark.parametrize(
    "wrong",
    [
        {"title": " \n "},
        {"title": "x" * 101},
        {"description": "x" * 2001},
        {"photos": ["not-an-id"]},
    ],
)
async def test_fields_are_checked(olena: Browser, wrong: dict[str, object]) -> None:
    fields = {"title": LADDER, "category_id": "tools", "communities": []} | wrong
    assert (await olena.http.post("/api/items", json=fields)).status_code == 422


async def test_unknown_category(olena: Browser) -> None:
    fields = {"title": LADDER, "category_id": "spaceships", "communities": []}
    assert (await olena.http.post("/api/items", json=fields)).status_code == 404


async def test_titles_are_one_clean_line(olena: Browser) -> None:
    item = await olena.add_item("  Drill\r\nBcc: everyone\x00  ", description="One\n\nTwo\x00")
    assert (item["title"], item["description"]) == ("Drill Bcc: everyone", "One\n\nTwo")


async def test_category_suggestion(olena: Browser, ai: FakeAI) -> None:
    categories = await olena.get("/categories")
    assert categories[0] == {
        "id": "tools",
        "names": {"en": "Tools", "uk": "Інструменти"},
        "kind": "thing",
    }
    path = "/categories/suggestion"
    assert await olena.post(path, status=200, title=LADDER) == {"category_id": "tools"}
    assert ai.asked[0]["reasoning_effort"] == "none"
    ai.nonsense = True
    assert await olena.post(path, status=200, title=LADDER) == {"category_id": None}
    ai.nonsense, ai.down = False, True
    assert await olena.post(path, status=200, title=LADDER) == {"category_id": None}
