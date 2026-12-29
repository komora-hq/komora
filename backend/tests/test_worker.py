import asyncio
import logging
import smtplib
import time
from email.message import EmailMessage
from typing import Any

import pytest
from ai_service import FakeAI
from conftest import Browser
from conftest import Join
from conftest import NewBrowser
from conftest import in_days
from fastapi import FastAPI
from mail_server import FakeMailServer
from provider import FakeProvider
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora import worker as worker_module
from komora.main import create_app
from komora.models import Item
from komora.notifications import mail
from komora.settings import Settings
from komora.worker import Worker

REQUESTS = "/communities/building-12/requests"

type Outbox = list[EmailMessage]


async def some_time_passes(db: AsyncSession, minutes: int = 5) -> None:
    await db.execute(
        text(
            "UPDATE notifications SET created_at = created_at - make_interval(mins => :minutes),"
            " emailed_at = emailed_at - make_interval(mins => :minutes)"
        ),
        {"minutes": minutes},
    )
    await db.commit()


# The AI service


async def test_other_names_are_written_for_new_items(
    olena: Browser, worker: Worker, ai: FakeAI, db: AsyncSession
) -> None:
    item = await olena.add_item("Драбина")
    await worker.read_items()
    path = f"/items/{item['id']}"
    assert (await olena.get(path))["other_names"] == "стрем'янка, ladder"
    assert await olena.titles("ladders") == ["Драбина"]
    assert ai.read[-1] == "Драбина. стрем'янка, ladder. reach the ceiling"
    asked, read = len(ai.asked), len(ai.read)
    await worker.read_items()
    assert (len(ai.asked), len(ai.read)) == (asked, read)  # Nothing is left to do.

    # They are only written into an empty field, so nothing the owner typed is lost.
    for typed, kept in (("big one", "big one"), ("", "намет")):
        fields = {"title": "Tent", "category_id": "tools", "communities": [], "other_names": typed}
        await olena.http.put(f"/api{path}", json=fields)
        await worker.read_items()
        assert (await olena.get(path))["other_names"] == kept


async def test_other_names_are_not_shown_to_others(
    olena: Browser, neighbour: Browser, worker: Worker, ai: FakeAI
) -> None:
    item = await olena.add_item("Драбина")
    await worker.read_items()
    assert (await neighbour.get(f"/items/{item['id']}"))["other_names"] == ""


async def test_an_answer_that_makes_no_sense_is_not_asked_for_again(
    olena: Browser, worker: Worker, ai: FakeAI
) -> None:
    ai.nonsense = True
    await olena.add_item("Драбина")
    await worker.read_items()
    asked = len(ai.asked)
    await worker.read_items()
    assert len(ai.asked) == asked == 1
    assert await olena.titles("драбину") == ["Драбина"]


@pytest.mark.parametrize(
    ("change", "title", "other_names"),
    [({"title": "Tent"}, "Tent", "намет"), ({"other_names": "big one"}, "Драбина", "big one")],
)
async def test_changes_made_while_the_ai_service_thinks_are_kept(
    olena: Browser,
    worker: Worker,
    ai: FakeAI,
    monkeypatch: pytest.MonkeyPatch,
    change: dict[str, str],
    title: str,
    other_names: str,
) -> None:
    item = await olena.add_item("Драбина")
    describe = worker._ai.describe

    async def slowly(title: str, description: str) -> Any:
        answer = await describe(title, description)
        fields = {"title": "Драбина", "category_id": "outdoors", "communities": []} | change
        await olena.http.put(f"/api/items/{item['id']}", json=fields)
        return answer

    monkeypatch.setattr(worker._ai, "describe", slowly)
    await worker.read_items()
    seen = await olena.get(f"/items/{item['id']}")
    assert (seen["title"], seen["other_names"]) == (title, other_names)


async def test_another_search_model_reads_everything_again(
    olena: Browser, worker: Worker, ai: FakeAI, db: AsyncSession
) -> None:
    await olena.add_item("Драбина")
    await worker.read_items()
    await db.execute(text("UPDATE items SET meaning_model = 'old', meaning = '[1,2]'"))
    await db.commit()
    similar = "/communities/building-12/items/similar"
    assert await olena.get(similar, q="reach the ceiling") == []  # Not comparable.
    await worker.read_items()
    assert len(await olena.get(similar, q="reach the ceiling")) == 1
    assert await db.scalar(select(Item.meaning_model)) == "search-model"


# Emails


async def test_an_email_about_something_unread(
    olena: Browser, neighbour: Browser, worker: Worker, db: AsyncSession, outbox: Outbox
) -> None:
    item = await olena.add_item("Ladder <5 m>")
    loan = await neighbour.ask(item, 1, 1)
    await worker.send_emails()
    assert outbox == []  # Olena may be looking at Komora right now.
    await some_time_passes(db)
    await worker.send_emails()
    await worker.send_emails()
    [email] = outbox
    assert email["To"] == "olena@example.org" and email["From"] == "Komora <komora@localhost>"
    assert email["Subject"].startswith("Ladder <5 m>: Taras wants to borrow it, ")
    plain, html = [part.get_content() for part in email.iter_parts()]
    assert f"http://komora.test/loans/{loan['id']}" in plain and "Hello Olena," in plain
    assert "Ladder &lt;5 m&gt;" in html and "<5 m>" not in html


async def test_no_email_about_something_already_read(
    olena: Browser, neighbour: Browser, worker: Worker, db: AsyncSession, outbox: Outbox
) -> None:
    await neighbour.ask(await olena.add_item("Ladder"), 1, 1)
    await olena.post("/notifications/read", status=204)
    await some_time_passes(db)
    await worker.send_emails()
    assert outbox == []


async def test_only_emails_that_people_want(
    olena: Browser, neighbour: Browser, worker: Worker, db: AsyncSession, outbox: Outbox
) -> None:
    changed = await olena.http.patch("/api/me", json={"email_loans": False, "language": "uk"})
    assert changed.json()["email_loans"] is False and changed.json()["email_requests"] is True
    await neighbour.ask(await olena.add_item("Ladder"), 1, 1)
    await neighbour.post(REQUESTS, title="Tent")
    await some_time_passes(db)
    await worker.send_emails()
    [email] = outbox
    assert email["Subject"] == "Tent: Taras шукає цю річ. Може, маєте? (Building 12)"
    # Turning them on later does not bring back old ones.
    await olena.http.patch("/api/me", json={"email_loans": True})
    await worker.send_emails()
    assert len(outbox) == 1


@pytest.mark.parametrize("verified", [False, None])
async def test_no_email_to_an_address_that_may_be_someone_elses(
    olena: Browser,
    new_browser: Any,
    join: Join,
    worker: Worker,
    db: AsyncSession,
    outbox: Outbox,
    verified: bool | None,
) -> None:
    claims: dict[str, Any] = {} if verified is None else {"email_verified": verified}
    browser: Browser = new_browser()
    await browser.sign_in("Iryna", provider="untrusted", email="iryna@example.org", **claims)
    user = await browser.user()
    assert user and user["emails"] == "address_unconfirmed"
    await join("Iryna", browser)
    await olena.post(REQUESTS, title="Tent")
    await some_time_passes(db)
    await worker.send_emails()
    assert outbox == []


async def test_requests_come_together_and_once_a_day(
    olena: Browser, neighbour: Browser, worker: Worker, db: AsyncSession, outbox: Outbox
) -> None:
    for title in ("Tent", "Drill", "Bread maker"):
        await neighbour.post(REQUESTS, title=title)
    closed = await neighbour.post(REQUESTS, title="Found already")
    await neighbour.post(f"/requests/{closed['id']}/close", status=200)
    await some_time_passes(db)
    await worker.send_emails()
    [email] = outbox
    assert email["Subject"] == "People are looking for: Tent, Drill, Bread maker"

    await neighbour.post(REQUESTS, title="Projector")
    await some_time_passes(db)
    await worker.send_emails()
    assert len(outbox) == 1
    await some_time_passes(db, minutes=24 * 60)
    await worker.send_emails()
    assert [email["Subject"] for email in outbox[1:]] == [
        "Projector: Taras is looking for this. Do you have one? (Building 12)"
    ]


async def test_old_news_is_not_emailed(
    olena: Browser, neighbour: Browser, worker: Worker, db: AsyncSession, outbox: Outbox
) -> None:
    """The mail server may have been set up wrongly for weeks."""
    await neighbour.ask(await olena.add_item("Ladder"), 1, 1)
    await some_time_passes(db, minutes=3 * 24 * 60)
    await worker.send_emails()
    assert outbox == []


async def test_trouble_with_the_mail_server(
    olena: Browser,
    neighbour: Browser,
    join: Join,
    worker: Worker,
    db: AsyncSession,
    mail_server: FakeMailServer,
) -> None:
    """Two emails are refused, then the connection breaks. Nobody gets the same email twice."""
    mail_server.refuse, mail_server.spam = "taras@example.org", "Casino"
    mail_server.break_after = 1
    await neighbour.ask(await olena.add_item("Casino"), 1, 1)
    item = await olena.add_item("Ladder")
    for name in ("Iryna", "Marko"):
        await (await join(name)).ask(item, 1, 1)
    loan = await neighbour.ask(item, 1, 1)
    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    await some_time_passes(db)
    await worker.send_emails()
    assert len(mail_server.delivered) == 1
    with pytest.raises(smtplib.SMTPServerDisconnected):
        await worker.send_emails()  # Still broken, and so nothing is marked as sent.
    mail_server.break_after = None
    await worker.send_emails()
    await worker.send_emails()
    addresses = sorted(email["To"] for email in mail_server.delivered)
    assert addresses == ["iryna@example.org", "marko@example.org"] + 3 * ["olena@example.org"]


async def test_an_address_the_mail_server_does_not_support(
    olena: Browser, neighbour: Browser, worker: Worker, db: AsyncSession, outbox: Outbox
) -> None:
    """It must not hold up the emails for everyone else."""
    await olena.sign_in("Olena", email="олена@приклад.укр", email_verified=True)
    loan = await neighbour.ask(await olena.add_item("Ladder"), 1, 1)
    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    await some_time_passes(db)
    for _ in range(2):
        await worker.send_emails()
    assert [email["To"] for email in outbox] == ["taras@example.org"]


async def test_passwords_are_only_sent_with_encryption(
    settings: Settings, mail_server: FakeMailServer
) -> None:
    secret = {"smtp_user": "komora", "smtp_password": SecretStr("secret")}
    email = EmailMessage()
    email["From"], email["To"] = "komora@example.org", "olena@example.org"
    with pytest.raises(smtplib.SMTPNotSupportedError):
        await asyncio.to_thread(mail.send, [email], settings.model_copy(update=secret))
    assert mail_server.delivered == []
    assert not any(line.startswith("AUTH") for line in mail_server.heard)
    assert await asyncio.to_thread(mail.send, [email], settings) == 1


async def test_long_and_odd_subjects(
    olena: Browser, neighbour: Browser, worker: Worker, db: AsyncSession, outbox: Outbox
) -> None:
    for number in range(9):
        await neighbour.post(REQUESTS, title=f"{number} Дуже довга назва\r\nBcc: x@example.org")
    await some_time_passes(db)
    await worker.send_emails()
    [email] = outbox
    assert len(email["Subject"]) == 150 and email["Bcc"] is None
    assert email.as_bytes()


# Reminders


async def test_reminders(
    olena: Browser,
    neighbour: Browser,
    worker: Worker,
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    item = await olena.add_item("Ladder")
    loan = await neighbour.ask(item, 0, 1)
    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    for person in (olena, neighbour):
        await person.post("/notifications/read", status=204)

    monkeypatch.setattr(worker_module, "MORNING", 24)
    await worker.remind()
    assert await neighbour.told() == []  # It is still night.
    monkeypatch.setattr(worker_module, "MORNING", 0)
    for _ in range(2):
        await worker.remind()
    assert await neighbour.told() == ["Ladder: Please give it back to Olena tomorrow"]
    assert await olena.told() == []

    await db.execute(
        text("UPDATE loans SET starts_on = :first, ends_on = :last"),
        {"first": in_days(-3), "last": in_days(-1)},
    )
    await db.commit()
    for _ in range(2):
        await worker.remind()
    assert (await neighbour.told())[0].endswith("Please give it back to Olena")
    [told] = await olena.told()
    assert told.startswith("Ladder: It was due back from Taras on ")


async def test_no_reminder_after_the_return(
    olena: Browser, neighbour: Browser, worker: Worker, monkeypatch: pytest.MonkeyPatch
) -> None:
    loan = await neighbour.ask(await olena.add_item("Ladder"), 0, 1)
    await olena.post(f"/loans/{loan['id']}/accept", status=200)
    await olena.post(f"/loans/{loan['id']}/return", status=200)
    await neighbour.post("/notifications/read", status=204)
    monkeypatch.setattr(worker_module, "MORNING", 0)
    await worker.remind()
    assert await neighbour.told() == []


async def test_old_notifications_are_removed(
    olena: Browser, neighbour: Browser, worker: Worker, db: AsyncSession
) -> None:
    await neighbour.ask(await olena.add_item("Ladder"), 1, 1)
    await some_time_passes(db, minutes=91 * 24 * 60)
    await worker.clean_up()
    assert (await olena.get("/notifications"))["latest"] == []


async def test_the_worker_runs_inside_the_server(
    settings: Settings, provider: FakeProvider, ai: FakeAI
) -> None:
    app = create_app(settings)
    async with asyncio.timeout(10), app.router.lifespan_context(app):
        olena = Browser(app, provider)
        await olena.sign_in("Olena")
        item = await olena.add_item("Драбина", communities=[])
        while not (await olena.get(f"/items/{item['id']}"))["other_names"]:  # noqa: ASYNC110
            await asyncio.sleep(0.05)


# Whether the worker works, which /api/health tells a monitor


async def test_health_says_when_the_worker_stopped(
    new_browser: NewBrowser, worker: Worker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker, "_stopped", True)
    response = await new_browser().http.get("/api/health")
    assert response.status_code == 503
    assert response.json() == {"status": "the worker stopped"}


async def test_health_says_which_part_of_the_worker_hangs(
    new_browser: NewBrowser, worker: Worker, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = time.monotonic()
    progress = {"tell_people": now - worker_module.STUCK - 1, "clean_up": now}
    monkeypatch.setattr(worker, "_progress", progress)
    response = await new_browser().http.get("/api/health")
    assert response.status_code == 503
    assert response.json() == {"status": "no progress for an hour: tell_people"}


async def test_a_running_worker_keeps_track_of_its_progress(app: FastAPI) -> None:
    worker = Worker(app.state.db, app.state.live, app.state.photos)
    assert worker.trouble() is None
    started = time.monotonic()
    work = asyncio.create_task(worker.run())
    await asyncio.sleep(0.5)
    assert worker.trouble() is None
    assert set(worker._progress) == {"read_items", "tell_people", "clean_up", "listen_to_telegram"}
    assert all(at >= started for at in worker._progress.values())
    work.cancel()
    with pytest.raises(asyncio.CancelledError):
        await work
    assert worker.trouble() == "the worker stopped"


async def test_a_worker_that_stops_says_so(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    worker = Worker(app.state.db, app.state.live, app.state.photos)

    async def broken() -> None:
        raise RuntimeError("broken")

    monkeypatch.setattr(worker, "listen_to_telegram", broken)
    with caplog.at_level(logging.ERROR), pytest.raises(ExceptionGroup):
        await worker.run()
    assert worker.trouble() == "the worker stopped"
    assert "The worker stopped" in caplog.text
