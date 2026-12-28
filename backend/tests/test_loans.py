import asyncio
from typing import Any

import pytest
from conftest import Browser, Join, in_days
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora.worker import Worker


@pytest.fixture
async def ladder(olena: Browser) -> Any:
    return await olena.add_item("Ladder")


async def test_borrowing_from_a_neighbour(olena: Browser, neighbour: Browser, ladder: Any) -> None:
    asked = await neighbour.ask(ladder, 0, 2, "To hang a lamp")
    assert (asked["status"], asked["i_lend"], asked["lender"]["name"]) == (
        "requested",
        False,
        "Olena",
    )
    [told] = await olena.told()
    assert told.startswith("Ladder: Taras wants to borrow it, ")

    seen = await olena.get(f"/loans/{asked['id']}")
    assert seen["i_lend"] and seen["borrower"]["name"] == "Taras"
    assert [(m["text"], m["mine"]) for m in seen["messages"]] == [("To hang a lamp", False)]

    accepted = await olena.post(f"/loans/{asked['id']}/accept", status=200)
    assert accepted["status"] == "accepted"
    [told] = await neighbour.told()
    assert told.startswith("Ladder: You can have it, ") and "Agree with Olena" in told
    [card] = (await neighbour.get("/communities/building-12/items"))["items"]
    assert card["taken"] and card["back_on"] == in_days(2)

    returned = await olena.post(f"/loans/{asked['id']}/return", status=200)
    assert returned["status"] == "returned"
    item = await neighbour.get(f"/items/{ladder['id']}")
    assert not item["taken"] and item["booked"] == []


async def test_everyone_sees_when_it_is_booked_but_not_by_whom(
    olena: Browser, neighbour: Browser, join: Join, ladder: Any
) -> None:
    loan = await neighbour.ask(ladder, 3, 5, "It's for a surprise")
    iryna = await join("Iryna")
    assert (await iryna.get(f"/items/{ladder['id']}"))["booked"] == []  # Only asked so far.
    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    response = await iryna.http.get(f"/api/items/{ladder['id']}")
    assert response.json()["booked"] == [{"starts_on": in_days(3), "ends_on": in_days(5)}]
    assert "Taras" not in response.text and "surprise" not in response.text
    assert not response.json()["taken"]


async def test_loans_are_between_two_people(
    olena: Browser, neighbour: Browser, join: Join, ladder: Any
) -> None:
    path = f"/loans/{(await neighbour.ask(ladder, 1, 2))['id']}"
    iryna = await join("Iryna")
    assert (await iryna.http.get(f"/api{path}")).status_code == 404
    for action in ("accept", "decline", "cancel", "return"):
        assert await iryna.refused(f"{path}/{action}", 404) == "not_found"
    assert await iryna.refused(f"{path}/messages", 404, text="Hi") == "not_found"
    assert await iryna.get("/loans") == []
    for action in ("accept", "decline", "return"):  # Only the owner decides.
        assert await neighbour.refused(f"{path}/{action}", 403) == "forbidden"
    assert (await olena.get(path))["status"] == "requested"


async def test_nobody_borrows_from_themselves(olena: Browser, ladder: Any) -> None:
    dates: dict[str, Any] = {"starts_on": in_days(1), "ends_on": in_days(1)}
    assert await olena.refused(f"/items/{ladder['id']}/loans", 403, **dates) == "forbidden"


@pytest.mark.parametrize(("first", "last", "status"), [(-2, 1, 409), (3, 2, 422), (1, 368, 422)])
async def test_impossible_dates(
    neighbour: Browser, ladder: Any, first: int, last: int, status: int
) -> None:
    dates: dict[str, Any] = {"starts_on": in_days(first), "ends_on": in_days(last)}
    await neighbour.post(f"/items/{ladder['id']}/loans", status=status, **dates)


async def test_dates_that_are_taken(
    olena: Browser, neighbour: Browser, join: Join, ladder: Any
) -> None:
    path = f"/items/{ladder['id']}/loans"
    loan = await neighbour.ask(ladder, 3, 5)
    again: dict[str, Any] = {"starts_on": in_days(5), "ends_on": in_days(6)}
    assert await neighbour.refused(path, **again) == "already_asked"
    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    iryna = await join("Iryna")
    assert await iryna.refused(path, **again) == "dates_taken"
    await iryna.ask(ladder, 6, 7)  # The day after is free.


async def test_accepting_one_turns_down_the_others(
    olena: Browser, neighbour: Browser, join: Join, ladder: Any
) -> None:
    iryna = await join("Iryna")
    chosen = await neighbour.ask(ladder, 3, 5)
    same_days, later = await iryna.ask(ladder, 5, 8), await iryna.ask(ladder, 20, 21)
    assert (await olena.get(f"/loans/{chosen['id']}"))["also_asked"] == 1
    assert (await neighbour.get(f"/loans/{chosen['id']}"))["also_asked"] == 0  # Not their matter.
    await olena.post(f"/loans/{chosen['id']}/accept", status=200)
    assert (await iryna.get(f"/loans/{same_days['id']}"))["status"] == "declined"
    assert (await iryna.get(f"/loans/{later['id']}"))["status"] == "requested"
    assert [told.split(", ")[0] for told in await iryna.told()] == [
        "Ladder: Someone else will have it"
    ]


async def test_two_answers_at_the_same_moment(
    olena: Browser, neighbour: Browser, join: Join, ladder: Any
) -> None:
    iryna = await join("Iryna")
    loans = [await neighbour.ask(ladder, 3, 5), await iryna.ask(ladder, 4, 6)]
    answers = await asyncio.gather(
        *(olena.http.post(f"/api/loans/{loan['id']}/accept") for loan in loans)
    )
    assert sorted(answer.status_code for answer in answers) == [200, 409]
    assert len((await olena.get(f"/items/{ladder['id']}"))["booked"]) == 1


async def test_a_cancelled_loan_is_never_accepted(
    olena: Browser, neighbour: Browser, ladder: Any
) -> None:
    for day in range(1, 11):
        loan = await neighbour.ask(ladder, day, day)
        clicks = [(olena, "accept"), (neighbour, "cancel")]
        if day % 2:
            clicks.reverse()  # Whoever is first, the other one waits.
        await asyncio.gather(
            *(person.http.post(f"/api/loans/{loan['id']}/{action}") for person, action in clicks)
        )
        assert (await olena.get(f"/loans/{loan['id']}"))["status"] == "cancelled"


async def test_declining_and_cancelling(olena: Browser, neighbour: Browser, ladder: Any) -> None:
    declined = f"/loans/{(await neighbour.ask(ladder, 1, 2))['id']}"
    assert await olena.refused(f"{declined}/cancel") == "already_decided"  # They can say no.
    await olena.post(f"{declined}/decline", status=200)
    assert await neighbour.refused(f"{declined}/cancel") == "already_decided"
    assert (await neighbour.told())[0].startswith("Ladder: Olena can't lend it, ")

    cancelled = f"/loans/{(await neighbour.ask(ladder, 1, 2))['id']}"
    await olena.post(f"{cancelled}/accept", status=200)
    await olena.post(f"{cancelled}/cancel", status=200)
    assert (await neighbour.told())[0].startswith("Ladder: Olena cancelled the loan, ")
    await neighbour.ask(ladder, 1, 2)  # The days are free again.


async def test_a_question_nobody_answers_in_time(
    olena: Browser, neighbour: Browser, worker: Worker, ladder: Any, db: AsyncSession
) -> None:
    over, today = await neighbour.ask(ladder, 1, 2), await neighbour.ask(ladder, 0, 0)
    await db.execute(
        text("UPDATE loans SET starts_on = :first, ends_on = :last WHERE id = :id"),
        {"first": in_days(-3), "last": in_days(-1), "id": over["id"]},
    )
    await db.commit()
    assert await olena.refused(f"/loans/{over['id']}/accept") == "dates_passed"
    await worker.clean_up()
    assert [(loan["id"], loan["status"]) for loan in await olena.get("/loans")] == [
        (today["id"], "requested"),
        (over["id"], "expired"),
    ]


async def test_messages(olena: Browser, neighbour: Browser, ladder: Any) -> None:
    path = f"/loans/{(await neighbour.ask(ladder, 1, 2))['id']}"
    await neighbour.post(f"{path}/messages", text="Hello!")
    await neighbour.post(f"{path}/messages", text="Is it heavy?")
    assert [told for told in await olena.told() if "message" in told] == [
        "Ladder: New message from Taras"  # Once, however many there are.
    ]
    await olena.post("/notifications/read", status=204, loan_id=path.split("/")[-1])
    assert await olena.told() == []
    answered = await olena.post(f"{path}/messages", text="Take a friend\n\nIt is")
    assert [(m["mine"], m["text"]) for m in answered["messages"]] == [
        (False, "Hello!"),
        (False, "Is it heavy?"),
        (True, "Take a friend\n\nIt is"),
    ]
    await neighbour.post(f"{path}/messages", text="Thanks")
    assert await olena.told() == ["Ladder: New message from Taras"]
    await neighbour.post(f"{path}/messages", status=422, text=" \n ")


async def test_lists(olena: Browser, neighbour: Browser, ladder: Any) -> None:
    late, soon = await neighbour.ask(ladder, 10, 11), await neighbour.ask(ladder, 1, 2)
    over = await neighbour.ask(ladder, 5, 6)
    await neighbour.post(f"/loans/{over['id']}/cancel", status=200)
    for person in (olena, neighbour):
        loans = await person.get("/loans")
        assert [loan["id"] for loan in loans] == [soon["id"], late["id"], over["id"]]


async def test_an_item_that_is_lent_out_stays(
    olena: Browser, neighbour: Browser, join: Join, ladder: Any
) -> None:
    iryna = await join("Iryna")
    lent, asked = await neighbour.ask(ladder, 1, 2), await iryna.ask(ladder, 8, 9)
    await olena.post(f"/loans/{lent['id']}/accept", status=200)
    path = f"/api/items/{ladder['id']}"
    refused = await olena.http.delete(path)
    assert refused.status_code == 409 and refused.json() == {"code": "on_loan"}
    assert (await iryna.get(f"/loans/{asked['id']}"))["status"] == "requested"

    await olena.post(f"/loans/{lent['id']}/return", status=200)
    assert (await olena.http.delete(path)).status_code == 204
    assert (await iryna.get(f"/loans/{asked['id']}"))["status"] == "declined"
    # What they borrowed is still in the list, under its name.
    assert (await neighbour.get("/loans"))[0]["item"]["title"] == "Ladder"


async def test_borrowers_keep_seeing_what_they_have(
    olena: Browser, neighbour: Browser, ladder: Any
) -> None:
    loan = await neighbour.ask(ladder, 0, 2)
    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    hidden = {"title": "Ladder", "category_id": "tools", "communities": []}
    assert (await olena.http.put(f"/api/items/{ladder['id']}", json=hidden)).status_code == 200
    assert (await neighbour.get(f"/items/{ladder['id']}"))["communities"] == []
    await olena.post(f"/loans/{loan['id']}/return", status=200)
    assert (await neighbour.http.get(f"/api/items/{ladder['id']}")).status_code == 404


async def test_something_late_is_still_out(
    olena: Browser, neighbour: Browser, ladder: Any, db: AsyncSession
) -> None:
    loan = await neighbour.ask(ladder, 0, 2)
    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    await db.execute(
        text("UPDATE loans SET starts_on = :first, ends_on = :last"),
        {"first": in_days(-9), "last": in_days(-7)},
    )
    await db.commit()
    item = await neighbour.get(f"/items/{ladder['id']}")
    assert item["taken"] and item["back_on"] is None
    assert item["booked"] == [{"starts_on": in_days(-9), "ends_on": in_days(0)}]


async def test_help_is_not_booked(olena: Browser, neighbour: Browser) -> None:
    kinds = {category["id"]: category["kind"] for category in await neighbour.get("/categories")}
    assert (kinds["tools"], kinds["lessons"], kinds["moving"]) == ("thing", "help", "thing")
    lessons = await olena.add_item("Guitar lessons", category_id="lessons")
    assert (await neighbour.get(f"/items/{lessons['id']}"))["title"] == "Guitar lessons"
    dates = {"starts_on": in_days(1), "ends_on": in_days(1)}
    assert await neighbour.refused(f"/items/{lessons['id']}/loans", 409, **dates) == "not_lent"
