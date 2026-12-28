"""A small stand-in for Telegram's Bot API: it keeps what the bot sends, and what people write."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import FastAPI
from fastapi import Request
from fastapi.responses import JSONResponse
from server import running

TOKEN = "123456:test-token"
BOT = "komora_test_bot"


class FakeTelegram:
    def __init__(self) -> None:
        self.url = ""
        self._next = 1
        """Telegram numbers updates in one sequence, which Komora remembers between tests."""
        self.reset()

    def reset(self) -> None:
        self.down = False
        self.sent: list[tuple[int, str]] = []
        """Every message the bot sent: the chat and the text."""
        self.blocked: set[int] = set()
        """Chats of people who stopped the bot."""
        self.refusing: set[int] = set()
        """Chats that every message to is refused for, as if it were malformed."""
        self.tries: list[int] = []
        """The chat of every message the bot tried to send, sent or not."""
        self._waiting: list[dict[str, Any]] = []

    def write(self, chat: int, text: str, language: str = "en", kind: str = "private") -> None:
        """Someone writes to the bot."""
        sender = {"id": chat, "is_bot": False, "first_name": "Someone", "language_code": language}
        message = {"message_id": self._next, "from": sender, "chat": {"id": chat, "type": kind}}
        self._waiting.append({"update_id": self._next, "message": message | {"text": text}})
        self._next += 1

    def texts_to(self, chat: int) -> list[str]:
        return [text for to, text in self.sent if to == chat]

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.post("/bot{token}/{method}")
        async def call(token: str, method: str, request: Request) -> JSONResponse:
            if self.down:
                return JSONResponse({"ok": False, "description": "Bad Gateway"}, 502)
            if token != TOKEN:
                return JSONResponse({"ok": False, "description": "Unauthorized"}, 401)
            body = await request.json() if await request.body() else {}
            if method == "getMe":
                return _ok({"id": 123456, "is_bot": True, "username": BOT})
            if method == "getUpdates":
                offset = body.get("offset", 0)
                # As Telegram does, an offset confirms everything before it.
                self._waiting = [u for u in self._waiting if u["update_id"] >= offset]
                if not self._waiting:  # Telegram waits for news, a little of it is enough here.
                    await asyncio.sleep(min(body.get("timeout", 0), 0.2))
                return _ok(list(self._waiting))
            if method == "sendMessage":
                self.tries.append(body["chat_id"])
                too_long = len(body["text"].encode("utf-16-le")) > 4096 * 2
                if too_long or body["chat_id"] in self.refusing:
                    description = "Bad Request: message is too long"
                    return JSONResponse({"ok": False, "description": description}, 400)
                if body["chat_id"] in self.blocked:
                    description = "Forbidden: bot was blocked by the user"
                    return JSONResponse({"ok": False, "description": description}, 403)
                self.sent.append((body["chat_id"], body["text"]))
                return _ok({"message_id": len(self.sent)})
            return JSONResponse({"ok": False, "description": "Not Found"}, 404)

        return app


def _ok(result: Any) -> JSONResponse:
    return JSONResponse({"ok": True, "result": result})


@contextmanager
def running_telegram() -> Iterator[FakeTelegram]:
    telegram = FakeTelegram()
    with running(telegram.app()) as url:
        telegram.url = url
        yield telegram
