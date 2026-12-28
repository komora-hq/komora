from typing import Any

import pytest
from conftest import Browser
from conftest import Join
from conftest import NewBrowser


async def roles(person: Browser) -> list[tuple[str, str]]:
    members = await person.get("/communities/building-12/members")
    return [(member["name"], member["role"]) for member in members]


async def change(person: Browser, who: Browser, role: str) -> int:
    them = await who.user()
    assert them
    response = await person.http.patch(
        f"/api/communities/building-12/members/{them['id']}", json={"role": role}
    )
    return response.status_code


async def remove(person: Browser, who: Browser) -> int:
    them = await who.user()
    assert them
    response = await person.http.delete(f"/api/communities/building-12/members/{them['id']}")
    return response.status_code


async def test_owner_and_admins_can_rename(olena: Browser, join: Join) -> None:
    taras = await join("Taras")
    renamed = await olena.http.patch("/api/communities/building-12", json={"name": " Home "})
    assert renamed.json() == {
        "slug": "building-12",
        "name": "Home",
        "role": "owner",
        "member_count": 2,
    }
    refused = await taras.http.patch("/api/communities/building-12", json={"name": "Mine"})
    assert refused.json() == {"code": "forbidden"}
    assert await change(olena, taras, "admin") == 200
    renamed = await taras.http.patch("/api/communities/building-12", json={"name": "Ours"})
    assert renamed.is_success
    assert (await olena.get("/communities/building-12"))["name"] == "Ours"


async def test_who_can_change_whom(olena: Browser, join: Join) -> None:
    taras, iryna, emma = await join("Taras"), await join("Iryna"), await join("Emma")
    assert await change(taras, iryna, "admin") == 403  # Members change nobody.
    assert await change(olena, taras, "admin") == 200
    assert await change(taras, iryna, "admin") == 200  # Admins can make more admins,
    assert await change(taras, iryna, "member") == 403  # but cannot undo another admin,
    assert await remove(taras, iryna) == 403
    assert await change(taras, olena, "member") == 403  # nor touch the owner,
    assert await change(taras, emma, "owner") == 403  # nor hand the community over.
    assert await change(taras, taras, "member") == 403  # Nobody changes themselves.
    assert await change(olena, olena, "admin") == 403
    assert await remove(taras, emma) == 204
    assert await change(olena, iryna, "member") == 200
    assert await roles(olena) == [("Iryna", "member"), ("Olena", "owner"), ("Taras", "admin")]


async def test_handing_the_community_over(olena: Browser, join: Join) -> None:
    taras = await join("Taras")
    assert await change(olena, taras, "owner") == 200
    assert await roles(olena) == [("Olena", "admin"), ("Taras", "owner")]
    assert (await olena.get("/communities/building-12"))["role"] == "admin"
    assert await remove(taras, olena) == 204


async def test_owner_hands_over_before_leaving(olena: Browser, join: Join) -> None:
    taras = await join("Taras")
    left = await olena.http.post("/api/communities/building-12/leave")
    assert left.json() == {"code": "owner_must_hand_over"}
    assert (await taras.http.post("/api/communities/building-12/leave")).status_code == 204
    assert await taras.get("/communities") == []
    assert await roles(olena) == [("Olena", "owner")]


async def test_the_last_person_leaving_ends_the_community(
    olena: Browser, new_browser: NewBrowser
) -> None:
    await olena.add_item("Ladder")
    assert (await olena.http.post("/api/communities/building-12/leave")).status_code == 204
    assert await olena.get("/communities") == []
    assert [item["title"] for item in await olena.get("/items")] == ["Ladder"]
    again = await olena.post("/communities", name="Building 12")
    assert again["slug"] == "building-12"


@pytest.mark.parametrize("how", ["leave", "removed"])
async def test_after_leaving(olena: Browser, join: Join, new_browser: NewBrowser, how: str) -> None:
    taras = await join("Taras")
    iryna = await join("Iryna")
    drill = await taras.add_item("Drill")
    ladder = await olena.add_item("Ladder")
    lent = await olena.add_item("Tent")
    asked = await olena.ask(drill, 1, 2)  # Only asked: cancelled.
    agreed = await taras.ask(lent, 1, 2)  # Agreed: goes on.
    await olena.post(f"/loans/{agreed['id']}/accept", status=200)
    await taras.ask(ladder, 3, 4)  # Only asked by him: cancelled too.
    request = await taras.post("/communities/building-12/requests", title="Saw")
    await iryna.post("/communities/building-12/requests", title="Hammer")

    if how == "leave":
        assert (await taras.http.post("/api/communities/building-12/leave")).status_code == 204
    else:
        assert await remove(olena, taras) == 204

    assert sorted(await olena.titles()) == ["Ladder", "Tent"]
    assert (await taras.http.get("/api/communities/building-12/items")).status_code == 404
    assert (await olena.get(f"/loans/{asked['id']}"))["status"] == "cancelled"
    assert (await taras.get(f"/loans/{agreed['id']}"))["status"] == "accepted"
    assert (await taras.get(f"/items/{lent['id']}"))["title"] == "Tent"
    statuses = {loan["item"]["title"]: loan["status"] for loan in await taras.get("/loans")}
    assert statuses == {"Drill": "cancelled", "Ladder": "cancelled", "Tent": "accepted"}
    assert [r["title"] for r in await olena.get("/communities/building-12/requests")] == ["Hammer"]
    assert not (await olena.get(f"/requests/{request['id']}"))["open"]
    told = await olena.told()
    assert (
        sum("Taras is no longer in Building 12, so the loan was cancelled" in line for line in told)
        == 2
    )
    assert not [line for line in await taras.told() if "Hammer" in line]


async def test_things_shared_elsewhere_stay_there(
    olena: Browser, join: Join, neighbour: Browser
) -> None:
    await neighbour.post("/communities", name="Club")
    invite = await neighbour.post("/communities/club/invites")
    await olena.post(f"/invites/{invite['url'].rsplit('/', 1)[1]}/accept", status=200)
    drill = await neighbour.add_item("Drill", communities=["building-12", "club"])
    asked = await olena.ask(drill, 1, 2)
    assert (await neighbour.http.post("/api/communities/building-12/leave")).status_code == 204
    assert (await olena.get(f"/loans/{asked['id']}"))["status"] == "requested"
    shared: Any = await neighbour.get(f"/items/{drill['id']}")
    assert [c["slug"] for c in shared["communities"]] == ["club"]


async def test_strangers_cannot_remove_or_rename(olena: Browser, taras: Browser) -> None:
    assert await remove(taras, olena) == 404
    renamed = await taras.http.patch("/api/communities/building-12", json={"name": "Mine"})
    assert renamed.status_code == 404
    assert (await taras.http.post("/api/communities/building-12/leave")).status_code == 404
