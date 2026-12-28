"""Texts that people type, and small things that several parts of the API share."""

import re
from datetime import date
from datetime import datetime
from typing import Annotated
from typing import Literal
from uuid import UUID

from fastapi import Depends
from fastapi import Request
from pydantic import AfterValidator
from pydantic import BaseModel
from pydantic import StringConstraints

Language = Literal["en", "uk"]


def _one_line(value: str) -> str:
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", value).split())


def _paragraphs(value: str) -> str:
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", value).strip()


Title = Annotated[
    str,
    StringConstraints(max_length=100),
    AfterValidator(_one_line),
    StringConstraints(min_length=1),
]
Line = Annotated[str, StringConstraints(max_length=300), AfterValidator(_one_line)]
Paragraphs = Annotated[str, StringConstraints(max_length=2000), AfterValidator(_paragraphs)]


def _phone(value: str) -> str:
    """As typed, with single spaces. Empty, or 7 to 15 digits, as international numbers have."""
    value = " ".join(value.split())
    if value and (
        re.fullmatch(r"\+?[\d\s().-]+", value) is None
        or not 7 <= len(re.sub(r"\D", "", value)) <= 15
    ):
        raise ValueError("not a phone number")
    return value


def _telegram(value: str) -> str:
    """The username alone, whether they typed @name, name or a t.me link."""
    value = re.sub(r"^(https?://)?(www\.)?(t|telegram)\.me/|^@", "", value.strip())
    if value and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", value) is None:
        raise ValueError("not a Telegram username")
    return value


Phone = Annotated[str, StringConstraints(max_length=30), AfterValidator(_phone)]
TelegramName = Annotated[str, StringConstraints(max_length=60), AfterValidator(_telegram)]


class Contacts(BaseModel):
    """How to reach someone. Komora has no chat, so people get in touch this way."""

    phone: Phone = ""
    telegram: TelegramName = ""
    """A username, without the @."""
    whatsapp: Phone = ""
    """The phone number they use WhatsApp with."""

    def __bool__(self) -> bool:
        return bool(self.phone or self.telegram or self.whatsapp)


class PersonRef(BaseModel):
    id: UUID
    name: str


class CommunityRef(BaseModel):
    slug: str
    name: str


class PhotoInfo(BaseModel):
    """Its files are at /api/photos/<id>/small and /api/photos/<id>/large."""

    id: UUID
    width: int
    height: int


def _today(request: Request) -> date:
    return datetime.now(request.app.state.live.settings.time_zone).date()


Today = Annotated[date, Depends(_today)]
