"""Texts that people type, and small things that several parts of the API share."""

import re
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, Request
from pydantic import AfterValidator, BaseModel, StringConstraints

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
