"""An outside AI service. It finds things by meaning, suggests categories and writes other names.

Komora works without one. Any service with an OpenAI-style API will do, such as Ollama.
"""

from collections.abc import Sequence
from typing import Annotated, Any

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from komora.models import Category
from komora.settings import Settings

_CHOOSE_CATEGORY = """People lend things to each other. Choose the category that fits the item best.
{categories}"""

_DESCRIBE = """People lend things to each other. Help others find this item when they search, \
in Ukrainian (uk) and in English (en).
names: what else people call this same thing, the most common name first. Never a different \
thing, a part of it or an accessory.
uses: what people need it for, two to four words each."""


class AIUnavailable(Exception):
    """The service is down, too slow or set up wrongly. Trying again later may help."""


class AIAnswerUnusable(Exception):
    """The service answered with something else than it was asked for."""


class _Words(BaseModel):
    model_config = ConfigDict(extra="forbid")

    names: Annotated[list[str], Field(max_length=4)]
    uses: Annotated[list[str], Field(max_length=4)]


class Description(BaseModel):
    """What people may type when they look for an item, in each language."""

    model_config = ConfigDict(extra="forbid")

    uk: _Words
    en: _Words

    @property
    def names(self) -> list[str]:
        return self.uk.names + self.en.names

    @property
    def uses(self) -> list[str]:
        return self.uk.uses + self.en.uses


class AI:
    def __init__(self, settings: Settings) -> None:
        self.text_model = settings.ai_text_model if settings.ai_url else None
        self.search_model = settings.ai_search_model if settings.ai_url else None
        self._text_options = settings.ai_text_options
        self._search_prefix = settings.ai_search_prefix
        key = settings.ai_key
        self._http = httpx2.AsyncClient(
            base_url=f"{(settings.ai_url or '').rstrip('/')}/",
            headers={"Authorization": f"Bearer {key.get_secret_value()}"} if key else {},
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def vectors(self, texts: Sequence[str]) -> list[list[float]]:
        """The meaning of each item's text, as numbers that can be compared."""
        body = {"model": self.search_model, "input": list(texts)}
        answer = await self._post("embeddings", body, seconds=60)
        try:
            return [entry["embedding"] for entry in answer["data"]]
        except (KeyError, TypeError) as error:
            raise AIUnavailable("the search model's answer has no vectors") from error

    async def question_vectors(self, questions: Sequence[str]) -> list[list[float]]:
        """The meaning of what people are looking for, to compare with items."""
        return await self.vectors([self._search_prefix + question for question in questions])

    async def choose_category(
        self, title: str, description: str, categories: Sequence[Category]
    ) -> str:
        choices = "\n".join(f"{c.id}: {c.names['en']} ({c.examples})" for c in categories)
        schema = {
            "type": "object",
            "properties": {"category": {"type": "string", "enum": [c.id for c in categories]}},
            "required": ["category"],
            "additionalProperties": False,
        }
        answer = await self._ask(
            _CHOOSE_CATEGORY.format(categories=choices), title, description, schema, seconds=30
        )
        for category in categories:
            if f'"{category.id}"' in answer:
                return category.id
        raise AIAnswerUnusable(answer)

    async def describe(self, title: str, description: str) -> Description:
        schema = Description.model_json_schema()
        answer = await self._ask(_DESCRIBE, title, description, schema, seconds=180)
        try:
            return Description.model_validate_json(answer)
        except ValidationError as error:
            raise AIAnswerUnusable(answer) from error

    async def _ask(
        self, task: str, title: str, description: str, schema: dict[str, Any], seconds: float
    ) -> str:
        body = {
            "model": self.text_model,
            "temperature": 0,
            "max_tokens": 1000,
            "messages": [
                {"role": "system", "content": task},
                {"role": "user", "content": f"{title}\n{description}".strip()},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
            **self._text_options,
        }
        answer = await self._post("chat/completions", body, seconds)
        try:
            return str(answer["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as error:
            raise AIUnavailable("the text model's answer has no text") from error

    async def _post(self, path: str, body: dict[str, Any], seconds: float) -> Any:
        try:
            response = await self._http.post(path, json=body, timeout=seconds)
            response.raise_for_status()
            return response.json()
        except (httpx2.HTTPError, httpx2.InvalidURL, ValueError) as error:
            raise AIUnavailable(f"{type(error).__name__}: {error}") from error
