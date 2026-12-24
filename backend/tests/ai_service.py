"""A small AI service with the same API as the real ones. It understands a handful of words."""

import json
import random
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from server import running

SEARCH_MODEL = "search-model"
TEXT_MODEL = "text-model"

# Words with something in common point the same way.
_MEANINGS = [
    ("ladder", "драбин", "ceiling", "стел", "high", "висок"),
    ("tent", "намет", "camping", "похід", "sleep outside"),
    ("drill", "дрил", "hole", "отвір", "wall"),
    ("projector", "проєктор", "film", "кіно"),
]
_NOTHING: dict[str, list[str]] = {"names": [], "uses": []}
_DESCRIPTIONS = {
    "драбина": {
        "uk": {"names": ["драбина", "стрем'янка"], "uses": []},
        "en": {"names": ["ladder", "ladder"], "uses": ["reach the ceiling"]},
    },
    "tent": {"uk": {"names": ["намет"], "uses": []}, "en": {"names": [], "uses": ["camping"]}},
}


class FakeAI:
    def __init__(self) -> None:
        self.url = ""
        self.down = False
        self.nonsense = False
        self.asked: list[dict[str, Any]] = []
        """Every request to the text model."""
        self.read: list[str] = []
        """Every text the search model was given."""

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.post("/v1/embeddings")
        async def embeddings(request: Request) -> dict[str, Any]:
            body = await self._body(request)
            assert body["model"] == SEARCH_MODEL
            self.read += body["input"]
            return {"data": [{"embedding": _vector(text)} for text in body["input"]]}

        @app.post("/v1/chat/completions")
        async def chat(request: Request) -> dict[str, Any]:
            body = await self._body(request)
            assert body["model"] == TEXT_MODEL
            self.asked.append(body)
            schema = body["response_format"]["json_schema"]["schema"]
            text = body["messages"][-1]["content"].lower()
            answer: dict[str, Any]
            if "category" in schema["properties"]:
                answer = {"category": "tools" if "драбин" in text or "drill" in text else "other"}
            else:
                known = (_DESCRIPTIONS[word] for word in _DESCRIPTIONS if word in text)
                answer = next(known, {"uk": _NOTHING, "en": _NOTHING})
            content = "I'm not sure!" if self.nonsense else json.dumps(answer)
            return {"choices": [{"message": {"content": content}}]}

        return app

    async def _body(self, request: Request) -> Any:
        assert request.headers["authorization"] == "Bearer ai-key"
        if self.down:
            raise HTTPException(503)
        return await request.json()


def _vector(text: str) -> list[float]:
    text = text.lower().split("query: ")[-1]
    known = [float(any(word in text for word in words)) for words in _MEANINGS]
    # A little that is different for every text, so that unknown ones are not alike.
    chance = random.Random(text)
    return known + [chance.gauss(sigma=0.05) for _ in range(32)]


@contextmanager
def running_ai() -> Iterator[FakeAI]:
    ai = FakeAI()
    with running(ai.app()) as url:
        ai.url = f"{url}/v1"
        yield ai
