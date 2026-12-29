"""Filling in the form for an item from its photos, and reports of what the AI got wrong."""

import asyncio
import logging
from typing import Annotated
from typing import Literal
from uuid import UUID
from uuid import uuid7

from fastapi import APIRouter
from fastapi import Request
from pydantic import BaseModel
from pydantic import Field
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy import update

from komora.ai import AI
from komora.ai import AIAnswerUnusable
from komora.ai import AIUnavailable
from komora.auth.sessions import CurrentUser
from komora.db import Db
from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.errors import Problem
from komora.fields import Language
from komora.fields import Paragraphs
from komora.fields import Title
from komora.items.photos import AI_PHOTOS
from komora.items.photos import MAX_PHOTOS
from komora.items.photos import copy_for_ai
from komora.items.photos import read_file
from komora.models import Category
from komora.models import Photo
from komora.models import Suggestion

log = logging.getLogger(__name__)
router = APIRouter(tags=["items"], responses={status: {"model": Problem} for status in (401, 404)})


class PhotosQuestion(BaseModel):
    photos: Annotated[list[UUID], Field(min_length=1, max_length=MAX_PHOTOS)]
    """The AI service only gets the first three."""
    title: Title | None = None
    """What the owner calls it, if they have typed that already."""
    language: Language


class ItemSuggestion(BaseModel):
    id: UUID
    title: str
    description: str
    category_id: str
    reported: bool
    """Its owner has said that something in it is wrong."""


class MistakeReport(BaseModel):
    wrong: set[Literal["title", "description", "category_id"]]
    comment: Paragraphs = ""


@router.post("/items/suggestion")
async def suggest_item(
    request: Request, body: PhotosQuestion, user: CurrentUser, db: Db
) -> ItemSuggestion:
    """What the form for an item could say, judging by photos this person uploaded for it."""
    ai: AI = request.app.state.live.ai
    own = await db.scalars(
        select(Photo.id).where(Photo.id.in_(body.photos), Photo.owner_id == user.id)
    )
    if not ai.photo_model or set(own) != set(body.photos):
        raise ApiError(404, ErrorCode.NOT_FOUND)
    shown = body.photos[:AI_PHOTOS]
    # Asking about the same photos again would cost as much, and say the same.
    earlier = await db.scalar(
        select(Suggestion)
        .where(Suggestion.owner_id == user.id, Suggestion.photos == shown)
        .order_by(Suggestion.id.desc())
        .limit(1)
    )
    if earlier:
        return suggestion_info(earlier)
    categories = (await db.scalars(select(Category).order_by(Category.position))).all()
    await db.commit()  # The answer takes a while, so let others use this connection.
    photos = []
    for photo_id in shown:
        file = await read_file(request.app.state.photos, photo_id, "large")
        if file is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        photos.append(await asyncio.to_thread(copy_for_ai, file))
    try:
        seen = await ai.look(photos, body.title, body.language, categories)
    except (AIUnavailable, AIAnswerUnusable) as error:
        log.warning("No suggestion from photos: %s", error)
        raise ApiError(422, ErrorCode.PHOTOS_UNCLEAR) from error
    suggestion = Suggestion(
        id=uuid7(),
        owner_id=user.id,
        model=ai.photo_model,
        photos=shown,
        title=seen.name,
        description=seen.description,
        category_id=seen.category,
    )
    db.add(suggestion)
    await db.commit()
    return suggestion_info(suggestion)


@router.post("/suggestions/{suggestion_id}/report", status_code=204)
async def report_mistakes(
    suggestion_id: UUID, body: MistakeReport, user: CurrentUser, db: Db
) -> None:
    """Tell the people who run this Komora what is wrong. They read it with komora.reports."""
    reported = await db.scalar(
        update(Suggestion)
        .where(Suggestion.id == suggestion_id, Suggestion.owner_id == user.id)
        .values(reported_at=func.now(), wrong=sorted(body.wrong), comment=body.comment)
        .returning(Suggestion.id)
    )
    if not reported:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    await db.commit()


def suggestion_info(suggestion: Suggestion) -> ItemSuggestion:
    return ItemSuggestion(
        id=suggestion.id,
        title=suggestion.title,
        description=suggestion.description,
        category_id=suggestion.category_id,
        reported=suggestion.reported_at is not None,
    )
