"""Notifications through Komora's Telegram bot."""

from typing import Any
from urllib.parse import parse_qs
from urllib.parse import urlsplit

import pytest
from conftest import Browser
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from telegram_service import BOT
from telegram_service import FakeTelegram
from test_worker import REQUESTS
from test_worker import some_time_passes

from komora.notifications.telegram import TelegramUnavailable
from komora.notifications.telegram import shorten
from komora.worker import Worker

OLENA_CHAT = 1001
TARAS_CHAT = 1002


async def connect(person: Browser, telegram: FakeTelegram, worker: Worker, chat: int) -> str:
    """Press Connect in Komora, then Start in Telegram. Returns the code in the link."""
    link: str = (await person.post("/me/telegram", 200))["url"]
    address = urlsplit(link)
    assert (address.scheme, address.netloc, address.path) == ("https", "t.me", f"/{BOT}")
    code: str = parse_qs(address.query)["start"][0]
    telegram.write(chat, f"/start {code}")
    await worker.read_telegram()
    return code


async def test_connecting_telegram(olena: Browser, telegram: FakeTelegram, worker: Worker) -> None:
    assert (await olena.user() or {})["telegram"] == "not_connected"
    code = await connect(olena, telegram, worker, OLENA_CHAT)
    me = await olena.user() or {}
    assert (me["telegram"], me["telegram_loans"], me["telegram_requests"]) == (
        "connected",
        True,
        True,
    )
    [hello] = telegram.texts_to(OLENA_CHAT)
    assert hello.startswith("Hello Olena!")

    # The link works once.
    telegram.write(2002, f"/start {code}", language="uk")
    await worker.read_telegram()
    assert telegram.texts_to(2002)[0].startswith("Це посилання вже не діє.")
    assert (await olena.user() or {})["telegram"] == "connected"


async def test_links_work_for_an_hour(
    olena: Browser, telegram: FakeTelegram, worker: Worker, db: AsyncSession
) -> None:
    link = (await olena.post("/me/telegram", 200))["url"]
    await db.execute(text("UPDATE users SET telegram_code_expires_at = now()"))
    await db.commit()
    telegram.write(OLENA_CHAT, f"/start {link.rsplit('=', 1)[1]}")
    await worker.read_telegram()
    assert (await olena.user() or {})["telegram"] == "not_connected"


async def test_the_bot_only_brings_news(
    olena: Browser, telegram: FakeTelegram, worker: Worker
) -> None:
    telegram.write(3003, "Hello?")
    telegram.write(3004, "/start", kind="group")
    await worker.read_telegram()
    assert telegram.texts_to(3003)[0].startswith("I bring news from Komora.")
    assert telegram.texts_to(3004) == []
    await connect(olena, telegram, worker, OLENA_CHAT)
    telegram.write(OLENA_CHAT, "Thanks!")
    await worker.read_telegram()
    assert telegram.texts_to(OLENA_CHAT)[-1].startswith("I only bring news from Komora")


async def test_news_by_telegram(
    olena: Browser,
    neighbour: Browser,
    telegram: FakeTelegram,
    worker: Worker,
    db: AsyncSession,
) -> None:
    await connect(olena, telegram, worker, OLENA_CHAT)
    item = await olena.add_item("Ladder")
    loan = await neighbour.ask(item, 1, 1)
    await worker.send_telegrams()
    assert len(telegram.texts_to(OLENA_CHAT)) == 1  # Only the hello: she may be looking.
    await some_time_passes(db)
    await worker.send_telegrams()
    await worker.send_telegrams()
    news = telegram.texts_to(OLENA_CHAT)[1:]
    assert len(news) == 1
    assert news[0].startswith("Ladder: Taras wants to borrow it, ")
    assert news[0].endswith(f"\nhttp://komora.test/loans/{loan['id']}")


async def test_only_what_people_want(
    olena: Browser,
    neighbour: Browser,
    telegram: FakeTelegram,
    worker: Worker,
    db: AsyncSession,
) -> None:
    await connect(olena, telegram, worker, OLENA_CHAT)
    changed = await olena.http.patch("/api/me", json={"telegram_loans": False})
    assert changed.json()["telegram_loans"] is False
    await neighbour.ask(await olena.add_item("Ladder"), 1, 1)
    for title in ("Tent", "Drill"):
        await neighbour.post(REQUESTS, title=title)
    await some_time_passes(db)
    await worker.send_telegrams()
    [news] = telegram.texts_to(OLENA_CHAT)[1:]
    assert news.startswith("Tent: Taras is looking for this.")
    assert "\n\nDrill: Taras is looking for this." in news


@pytest.mark.parametrize("how", ["stop", "settings", "blocked"])
async def test_stopping(
    olena: Browser,
    neighbour: Browser,
    telegram: FakeTelegram,
    worker: Worker,
    db: AsyncSession,
    how: str,
) -> None:
    await connect(olena, telegram, worker, OLENA_CHAT)
    if how == "stop":
        telegram.write(OLENA_CHAT, "/stop")
        await worker.read_telegram()
        assert telegram.texts_to(OLENA_CHAT)[-1].startswith("Komora won't write to you here")
    elif how == "settings":
        stopped: Any = await olena.http.delete("/api/me/telegram")
        assert stopped.json()["telegram"] == "not_connected"
    else:
        telegram.blocked.add(OLENA_CHAT)
    sent = len(telegram.sent)
    await neighbour.ask(await olena.add_item("Ladder"), 1, 1)
    await some_time_passes(db)
    await worker.send_telegrams()
    assert len(telegram.sent) == sent
    assert (await olena.user() or {})["telegram"] == "not_connected"


async def test_one_chat_belongs_to_one_person(
    olena: Browser, taras: Browser, telegram: FakeTelegram, worker: Worker
) -> None:
    await connect(olena, telegram, worker, OLENA_CHAT)
    await connect(taras, telegram, worker, OLENA_CHAT)  # The same phone.
    assert (await olena.user() or {})["telegram"] == "not_connected"
    assert (await taras.user() or {})["telegram"] == "connected"


async def test_trouble_with_telegram(
    olena: Browser,
    neighbour: Browser,
    telegram: FakeTelegram,
    worker: Worker,
    db: AsyncSession,
) -> None:
    await connect(olena, telegram, worker, OLENA_CHAT)
    telegram.down = True
    assert await olena.refused("/me/telegram", 503) == "telegram_unavailable"
    await neighbour.ask(await olena.add_item("Ladder"), 1, 1)
    await some_time_passes(db)
    with pytest.raises(TelegramUnavailable):
        await worker.send_telegrams()
    telegram.down = False
    await worker.send_telegrams()
    assert len(telegram.texts_to(OLENA_CHAT)) == 2


async def test_admins_set_up_the_bot(
    admin: Browser, olena: Browser, telegram: FakeTelegram
) -> None:
    shown = await admin.get("/admin/settings")
    assert shown["telegram"] == {"token_set": True, "changed": None}
    found = await admin.post("/admin/settings/telegram/check", 200)
    assert found == {"problem": None, "bot": BOT}
    wrong = await admin.post("/admin/settings/telegram/check", 200, token="1:wrong")
    assert wrong == {"problem": "401: Unauthorized", "bot": None}
    assert "wrong" not in str(wrong)

    removed = await admin.http.put("/api/admin/settings/telegram", json={"token": ""})
    assert removed.json()["telegram"]["token_set"] is False
    assert (await olena.user() or {})["telegram"] == "not_set_up"
    assert (await olena.http.post("/api/me/telegram")).status_code == 404


async def test_a_refused_message_holds_up_nobody(
    olena: Browser,
    neighbour: Browser,
    telegram: FakeTelegram,
    worker: Worker,
    db: AsyncSession,
) -> None:
    await connect(olena, telegram, worker, OLENA_CHAT)
    await connect(neighbour, telegram, worker, TARAS_CHAT)
    telegram.refusing.add(OLENA_CHAT)
    await neighbour.ask(await olena.add_item("Ladder"), 1, 1)
    await olena.ask(await neighbour.add_item("Drill"), 1, 1)
    await some_time_passes(db)
    await worker.send_telegrams()
    await worker.send_telegrams()
    assert telegram.texts_to(TARAS_CHAT)[-1].startswith("Drill: Olena wants to borrow it")
    assert telegram.tries.count(OLENA_CHAT) == 2  # The hello, and the news once.


@pytest.mark.parametrize("letter", ["a", "ї", "😀"])
def test_long_messages_are_cut_to_what_telegram_takes(letter: str) -> None:
    text = letter * 5000
    short = shorten(text)
    units = len(short.encode("utf-16-le")) // 2
    assert 4000 < units <= 4096 and short.endswith("…")
    short.encode("utf-8")  # No half of an emoji is left.
    assert shorten("😀" * 2048) == "😀" * 2048
