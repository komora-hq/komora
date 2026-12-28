from typing import Any

from conftest import Browser
from conftest import Join
from conftest import NewBrowser

BOARD = "/communities/building-12/leaderboard"


async def lend(owner: Browser, borrower: Browser, title: str, times: int = 1) -> None:
    item = await owner.add_item(title)
    for time in range(times):
        loan = await borrower.ask(item, time * 2, time * 2)
        await owner.post(f"/loans/{loan['id']}/accept", 200)
        await owner.post(f"/loans/{loan['id']}/return", 200)


def places(board: Any) -> list[tuple[str, int]]:
    return [(place["name"], place["lent"]) for place in board["places"]]


async def test_who_lends_the_most(olena: Browser, join: Join) -> None:
    taras, iryna = await join("Taras"), await join("Iryna")
    await lend(olena, taras, "Ladder", times=2)
    await lend(taras, iryna, "Drill")
    # Only returned loans count.
    tent = await olena.add_item("Tent")
    loan = await taras.ask(tent, 5, 6)
    await olena.post(f"/loans/{loan['id']}/accept", 200)

    board = await iryna.get(BOARD)
    assert places(board) == [("Olena", 2), ("Taras", 1)]
    assert (board["mine"], board["shown"]) == (0, True)


async def test_people_can_opt_out(olena: Browser, neighbour: Browser) -> None:
    await lend(olena, neighbour, "Ladder")
    changed = await olena.http.patch("/api/me", json={"on_leaderboard": False})
    assert changed.json()["on_leaderboard"] is False
    assert places(await neighbour.get(BOARD)) == []
    mine = await olena.get(BOARD)
    assert (places(mine), mine["mine"], mine["shown"]) == ([], 1, False)


async def test_only_loans_within_the_community(
    olena: Browser, neighbour: Browser, new_browser: NewBrowser
) -> None:
    await neighbour.post("/communities", name="Club")
    invite = await neighbour.post("/communities/club/invites")
    iryna = new_browser()
    await iryna.sign_in("Iryna")
    await iryna.post(f"/invites/{invite['url'].rsplit('/', 1)[1]}/accept", status=200)
    drill = await neighbour.add_item("Drill", communities=["club"])
    loan = await iryna.ask(drill, 1, 1)
    await neighbour.post(f"/loans/{loan['id']}/accept", 200)
    await neighbour.post(f"/loans/{loan['id']}/return", 200)
    assert places(await olena.get(BOARD)) == []
    assert places(await iryna.get("/communities/club/leaderboard")) == [("Taras", 1)]


async def test_outsiders_see_nothing(olena: Browser, taras: Browser) -> None:
    assert (await taras.http.get(f"/api{BOARD}")).status_code == 404
