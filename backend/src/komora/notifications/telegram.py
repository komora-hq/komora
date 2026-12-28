"""Talking to people through a Telegram bot, with the Bot API.

Komora asks Telegram for new messages itself (long polling), and Telegram never calls Komora. So it
works on a server that the internet cannot reach, and needs no HTTPS.
https://core.telegram.org/bots/api
"""

from collections.abc import Sequence
from typing import Any

import httpx2

from komora.models import Notification
from komora.notifications import texts


class TelegramUnavailable(Exception):
    """Telegram does not answer, refuses the token, or asks us to slow down."""


class MessageRefused(TelegramUnavailable):
    """Telegram works, but refuses this one message. The others can still be sent."""


class Blocked(Exception):
    """The person stopped the bot or deleted the chat, so they cannot be written to."""


LONGEST = 4096
"""Telegram's limit for a message, counted in UTF-16 units: most emoji count twice."""


def shorten(text: str) -> str:
    if len(text.encode("utf-16-le")) <= LONGEST * 2:
        return text
    # Cutting inside an emoji leaves half of it, which is dropped.
    return text.encode("utf-16-le")[: (LONGEST - 1) * 2].decode("utf-16-le", "ignore") + "…"


class Telegram:
    def __init__(self, token: str, api: str) -> None:
        self._token = token
        self._http = httpx2.AsyncClient(base_url=f"{api.rstrip('/')}/bot{token}/")

    async def close(self) -> None:
        await self._http.aclose()

    async def name(self) -> str:
        """The bot's user name, for links such as https://t.me/<name>."""
        me = await self._call("getMe", {}, seconds=15)
        return str(me["username"])

    async def updates(self, offset: int | None, wait: int) -> list[dict[str, Any]]:
        """New messages to the bot. Waits up to `wait` seconds for one to arrive."""
        body: dict[str, Any] = {"timeout": wait, "allowed_updates": ["message"]}
        if offset is not None:
            body["offset"] = offset
        found: list[dict[str, Any]] = await self._call("getUpdates", body, seconds=wait + 15)
        return found

    async def send(self, chat_id: int, text: str) -> None:
        await self._call("sendMessage", {"chat_id": chat_id, "text": shorten(text)}, seconds=30)

    async def _call(self, method: str, body: dict[str, Any], seconds: float) -> Any:
        try:
            response = await self._http.post(method, json=body, timeout=seconds)
            answer = response.json()
        except (httpx2.HTTPError, httpx2.InvalidURL, ValueError) as error:
            # Addresses have the token in them, which must not end up in a log or on screen.
            said = str(error).replace(self._token, "<token>")
            raise TelegramUnavailable(f"{type(error).__name__}: {said}") from None
        if not isinstance(answer, dict):
            raise TelegramUnavailable("its answer is not in the usual form")
        if answer.get("ok"):
            return answer.get("result")
        description = str(answer.get("description", ""))
        if response.status_code == 403 or "chat not found" in description:
            raise Blocked(description)
        if response.status_code == 400:
            raise MessageRefused(f"{response.status_code}: {description}")
        # Such as a wrong token, too many messages, or trouble at Telegram.
        raise TelegramUnavailable(f"{response.status_code}: {description}")


def message(notifications: Sequence[Notification], public_url: str) -> str:
    """One message about one or more notifications for the same person."""
    language = notifications[0].user.language
    parts = [
        f"{texts.title(n)}: {texts.text(n, language)}\n{public_url}{texts.link(n)}"
        for n in notifications
    ]
    return "\n\n".join(parts)
