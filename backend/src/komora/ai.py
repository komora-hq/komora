"""An outside AI service. It finds things by meaning, and fills in what people leave out.

Komora works without one. Any service with an OpenAI-style API will do, such as Ollama.
"""

from base64 import b64encode
from collections.abc import Sequence
from textwrap import shorten
from typing import Annotated
from typing import Any

import httpx2
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import ValidationError

from komora.fields import Language
from komora.models import Category
from komora.settings import Settings

_CHOOSE_CATEGORY = """People lend things to each other, and offer help such as advice or lessons. \
Choose the category that fits the item best.
{categories}"""

_DESCRIBE = """People lend things to each other, and offer help such as advice or lessons. Help \
others find this item when they search, in Ukrainian (uk) and in English (en).
names: what else people call this same thing, the most common name first. Never a different \
thing, a part of it or an accessory.
uses: what people need it for, two to four words each."""

_LOOK = """People lend things to each other. Fill in the form for the item in these photos.
name: what it is, in two to five words, starting with a capital letter. Add the brand or model \
only if you can read it.
description: two or three short sentences for someone who may borrow it. Say what sets it apart \
from others of its kind, such as its type, shape, colour and material, and which loose parts lie \
next to it. Everyone knows what such a thing is for, so leave that out. Mention damage if you see \
any, and otherwise say nothing about its condition. Write only what you can clearly see: do not \
guess its size, age or features, and say nothing about the photos, the background or people.
category: the one that fits the item best.
If the photos show nothing that people could lend, leave the name and description empty.

Categories:
{categories}"""

_LANGUAGES: dict[Language, str] = {"en": "English", "uk": "Ukrainian"}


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


class ItemInPhotos(BaseModel):
    """What the form for an item could say, judging by its photos."""

    name: str
    description: str
    category: str


class AI:
    def __init__(self, settings: Settings) -> None:
        self.text_model = settings.ai_text_model if settings.ai_url else None
        self.photo_model = settings.ai_photo_model if settings.ai_url else None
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
        answer = await self._ask(
            self.text_model,
            _CHOOSE_CATEGORY.format(categories=_listed(categories)),
            _text(title, description),
            _form(category=_one_of(categories)),
            seconds=30,
        )
        for category in categories:
            if f'"{category.id}"' in answer:
                return category.id
        raise AIAnswerUnusable(answer)

    async def describe(self, title: str, description: str) -> Description:
        answer = await self._ask(
            self.text_model,
            _DESCRIBE,
            _text(title, description),
            Description.model_json_schema(),
            seconds=180,
        )
        try:
            return Description.model_validate_json(answer)
        except ValidationError as error:
            raise AIAnswerUnusable(answer) from error

    async def look(
        self,
        photos: Sequence[bytes],
        title: str | None,
        language: Language,
        categories: Sequence[Category],
    ) -> ItemInPhotos:
        """Describe the item in these JPEGs. Its owner may have said already what it is."""
        wish = f"Write in {_LANGUAGES[language]}."
        if title:
            wish += f" The owner calls it: {title}"
        pictures = [f"data:image/jpeg;base64,{b64encode(photo).decode()}" for photo in photos]
        text = {"type": "string"}
        answer = await self._ask(
            self.photo_model,
            _LOOK.format(categories=_listed(categories)),
            [
                {"type": "text", "text": wish},
                *({"type": "image_url", "image_url": {"url": picture}} for picture in pictures),
            ],
            _form(name=text, description=text, category=_one_of(categories)),
            seconds=120,
        )
        try:
            seen = ItemInPhotos.model_validate_json(answer)
        except ValidationError as error:
            raise AIAnswerUnusable(answer) from error
        seen.name = shorten(seen.name, 100, placeholder="")
        seen.description = shorten(seen.description, 2000, placeholder="")
        if not seen.name or seen.category not in {category.id for category in categories}:
            raise AIAnswerUnusable(answer)
        return seen

    async def _ask(
        self,
        model: str | None,
        task: str,
        question: str | list[dict[str, Any]],
        schema: dict[str, Any],
        seconds: float,
    ) -> str:
        body = {
            "model": model,
            "temperature": 0,
            "max_tokens": 1000,
            "messages": [
                {"role": "system", "content": task},
                {"role": "user", "content": question},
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
            raise AIUnavailable("the model's answer has no text") from error

    async def models(self) -> list[str]:
        """The names of the models the service has."""
        try:
            response = await self._http.get("models", timeout=15)
            response.raise_for_status()
            return [str(model["id"]) for model in response.json()["data"]]
        except (httpx2.HTTPError, httpx2.InvalidURL, ValueError) as error:
            raise AIUnavailable(f"{type(error).__name__}: {error}") from error
        except (KeyError, TypeError) as error:
            raise AIUnavailable("its list of models is not in the usual form") from error

    async def _post(self, path: str, body: dict[str, Any], seconds: float) -> Any:
        try:
            response = await self._http.post(path, json=body, timeout=seconds)
            response.raise_for_status()
            return response.json()
        except (httpx2.HTTPError, httpx2.InvalidURL, ValueError) as error:
            raise AIUnavailable(f"{type(error).__name__}: {error}") from error


def _text(title: str, description: str) -> str:
    return f"{title}\n{description}".strip()


def _listed(categories: Sequence[Category]) -> str:
    return "\n".join(f"{c.id}: {c.names['en']} ({c.examples})" for c in categories)


def _one_of(categories: Sequence[Category]) -> dict[str, Any]:
    return {"type": "string", "enum": [category.id for category in categories]}


def _form(**fields: dict[str, Any]) -> dict[str, Any]:
    """What an answer must look like, as a JSON Schema."""
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }
