"""The settings that the people who run Komora can change on screen."""

from typing import Any

import pytest
from ai_service import PHOTO_MODEL
from ai_service import SEARCH_MODEL
from ai_service import TEXT_MODEL
from ai_service import FakeAI
from conftest import Browser
from conftest import NewBrowser
from fastapi import FastAPI
from mail_server import FakeMailServer
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora.live import Live
from komora.settings import Settings

pytestmark = pytest.mark.usefixtures("ai")


async def put(person: Browser, group: str, status: int = 200, **body: Any) -> Any:
    response = await person.http.put(f"/api/admin/settings/{group}", json=body)
    assert response.status_code == status, response.text
    return response.json()


def ai_form(ai: FakeAI, **changes: Any) -> dict[str, Any]:
    return {
        "url": ai.url,
        "text_model": TEXT_MODEL,
        "photo_model": PHOTO_MODEL,
        "search_model": SEARCH_MODEL,
        "daily_budget": None,
        "photo_price": 0.0015,
    } | changes


async def test_only_admins_with_a_confirmed_address(
    admin: Browser, olena: Browser, new_browser: NewBrowser
) -> None:
    assert (await admin.user() or {})["admin"]
    assert not (await olena.user() or {})["admin"]
    assert await olena.refused("/admin/settings/ai/check", 403, **ai_form(FakeAI())) == "forbidden"
    assert (await olena.http.get("/api/admin/settings")).status_code == 403
    unconfirmed = new_browser()
    await unconfirmed.sign_in("Other", provider="untrusted", email="other@example.org")
    assert not (await unconfirmed.user() or {})["admin"]
    assert (await unconfirmed.http.get("/api/admin/settings")).status_code == 403


async def test_settings_start_from_the_environment(admin: Browser, ai: FakeAI) -> None:
    shown = await admin.get("/admin/settings")
    assert shown["ai"] == ai_form(ai) | {"key_set": True, "changed": None, "photos_today": 0}
    assert shown["email"]["host"] == "127.0.0.1"
    assert shown["email"]["password_set"] is False
    assert shown["admins"] == ["boss@example.org", "other@example.org"]
    assert "ai-key" not in str(shown)


async def test_a_change_works_at_once_and_wins_until_undone(
    admin: Browser, olena: Browser, app: FastAPI, ai: FakeAI
) -> None:
    assert (await olena.get("/session"))["photo_suggestions"]
    changed = await put(admin, "ai", **ai_form(ai, photo_model=""))
    assert changed["ai"]["photo_model"] is None
    assert changed["ai"]["key_set"]  # Left out, so kept.
    assert changed["ai"]["changed"]["by"] == "Boss"
    assert not (await olena.get("/session"))["photo_suggestions"]
    assert app.state.live.ai.photo_model is None

    back = await admin.http.delete("/api/admin/settings/ai")
    assert back.json()["ai"]["photo_model"] == PHOTO_MODEL
    assert back.json()["ai"]["changed"] is None
    assert (await olena.get("/session"))["photo_suggestions"]


async def test_keys_are_kept_secret(
    admin: Browser, app: FastAPI, settings: Settings, db: AsyncSession, ai: FakeAI
) -> None:
    await put(admin, "ai", **ai_form(ai, key="a-new-key"))
    await put(
        admin,
        "email",
        host="mail.example.org",
        port=465,
        tls=True,
        user="komora",
        from_address="komora@example.org",
        password="mail-password",
    )
    stored = str((await db.execute(text("SELECT * FROM saved_settings"))).all())
    assert "a-new-key" not in stored and "mail-password" not in stored
    assert "mail.example.org" in stored

    # After a restart they are read again, but not with another secret key.
    for key, expected in (("test" * 8, "a-new-key"), ("other" * 8, None)):
        live = Live(settings.model_copy(update={"secret_key": SecretStr(key)}))
        await live.load(db)
        found = live.settings.ai_key
        assert (found.get_secret_value() if found else None) == expected
        assert live.settings.smtp_port == 465
        await live.close()

    removed = await put(admin, "ai", **ai_form(ai, key=""))
    assert not removed["ai"]["key_set"]


async def test_checking_the_ai_service(admin: Browser, ai: FakeAI) -> None:
    found = await admin.post("/admin/settings/ai/check", 200, **ai_form(ai))
    assert found == {"problem": None, "models": sorted([SEARCH_MODEL, TEXT_MODEL, PHOTO_MODEL])}
    wrong_key = await admin.post("/admin/settings/ai/check", 200, **ai_form(ai, key="wrong"))
    assert "401" in wrong_key["problem"] and wrong_key["models"] == []
    nowhere = await admin.post(
        "/admin/settings/ai/check", 200, **ai_form(ai, url="http://127.0.0.1:1/v1")
    )
    assert nowhere["problem"].startswith("ConnectError")
    # Nothing was saved.
    assert (await admin.get("/admin/settings"))["ai"]["changed"] is None


async def test_checking_the_mail_server(
    admin: Browser, outbox: list[Any], mail_server: FakeMailServer
) -> None:
    form = (await admin.get("/admin/settings"))["email"]
    del form["password_set"], form["changed"]
    sent = await admin.post("/admin/settings/email/check", 200, **form)
    assert sent == {"problem": None, "sent_to": "boss@example.org"}
    assert [message["Subject"] for message in outbox] == ["Komora can send emails"]
    nowhere = await admin.post("/admin/settings/email/check", 200, **form | {"port": 1})
    assert nowhere["problem"].startswith("ConnectionRefusedError")


async def test_settings_are_checked(admin: Browser, ai: FakeAI) -> None:
    await put(
        admin, "email", 422, host="mail", port=0, from_address="komora@example.org", user=None
    )
    assert (await admin.http.delete("/api/admin/settings/database")).status_code == 422


@pytest.mark.parametrize("key", ["sk-ключ", "sk-key\n"])
async def test_a_key_that_cannot_be_sent_is_refused(
    admin: Browser, ai: FakeAI, settings: Settings, key: str
) -> None:
    """Such as one typed with the wrong keyboard layout. Saved, it would stop Komora starting."""
    await put(admin, "ai", 422, **ai_form(ai, key=key))
    checked = await admin.http.post("/api/admin/settings/ai/check", json=ai_form(ai, key=key))
    assert checked.status_code == 422
    assert (await admin.get("/admin/settings"))["ai"]["changed"] is None
    with pytest.raises(ValueError, match="Latin letters"):
        Settings.model_validate(settings.model_dump() | {"ai_key": key})


def test_komora_starts_without_ai_it_cannot_use(settings: Settings) -> None:
    unusable = settings.model_copy(update={"ai_key": SecretStr("sk-ключ")})
    live = Live(settings)
    live.env = unusable
    live._use({})
    assert live.settings.ai_key is not None and live.ai.text_model is None


async def test_settings_saved_before_a_new_one_keep_its_default(
    admin: Browser, app: FastAPI, db: AsyncSession, ai: FakeAI
) -> None:
    await put(admin, "ai", **ai_form(ai, daily_budget=5))
    old = "UPDATE saved_settings SET values = values - 'ai_daily_budget' - 'ai_photo_price'"
    await db.execute(text(old))
    await db.commit()
    await app.state.live.load(db)
    assert app.state.live.settings.ai_photo_price == 0.0015
    assert app.state.live.settings.ai_daily_budget is None
