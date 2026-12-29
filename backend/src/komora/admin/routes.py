"""For the people who run this Komora: its settings, and what the AI service wrote about photos."""

import asyncio
import logging
import smtplib
from datetime import datetime
from typing import Annotated
from typing import Any
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from fastapi import Request
from pydantic import AfterValidator
from pydantic import BaseModel
from pydantic import Field
from pydantic import SecretStr
from pydantic import StringConstraints
from sqlalchemy import func
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from komora.ai import AI
from komora.ai import AIUnavailable
from komora.auth.sessions import AdminUser
from komora.db import Db
from komora.errors import Problem
from komora.items.photos import KEEP_UNSAVED
from komora.limits import count_uses
from komora.limits import day_start
from komora.live import Live
from komora.models import Item
from komora.models import Photo
from komora.models import Suggestion
from komora.models import UseKind
from komora.notifications import mail
from komora.notifications.telegram import Telegram
from komora.notifications.telegram import TelegramUnavailable
from komora.settings import sendable_key

log = logging.getLogger(__name__)
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    responses={status: {"model": Problem} for status in (401, 403)},
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class Change(BaseModel):
    at: datetime
    by: str | None
    """The name of the admin who made it, unless they have deleted their account since."""


class AISettings(BaseModel):
    url: Name | None
    """An address with an OpenAI-style API, such as http://localhost:11434/v1 for Ollama."""
    text_model: Name | None
    photo_model: Name | None
    search_model: Name | None
    daily_budget: Annotated[float | None, Field(gt=0)] = None
    """At most this much a day for filling in things from photos. Empty for no budget."""
    photo_price: Annotated[float, Field(ge=0)] = 0.0015
    """About what filling in one thing from photos costs."""


class AISettingsInfo(AISettings):
    key_set: bool
    changed: Change | None
    photos_today: int
    """How often the AI filled in a thing from photos today."""
    """When it was last changed on screen. Empty while the environment's settings are used."""


def _key(key: str) -> str:
    return sendable_key(key) if key else key  # An empty one removes it.


class AISettingsChange(AISettings):
    key: Annotated[str, AfterValidator(_key)] | None = None
    """Leave it out to keep the one there is. An empty one removes it."""


class EmailSettings(BaseModel):
    host: Name | None
    """Leave it empty to only notify people inside Komora."""
    port: Annotated[int, Field(ge=1, le=65535)] = 587
    tls: bool = False
    """Encrypted from the start, as on port 465. Otherwise encryption starts with STARTTLS."""
    user: Name | None
    from_address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3)]


class EmailSettingsInfo(EmailSettings):
    password_set: bool
    changed: Change | None


class EmailSettingsChange(EmailSettings):
    password: str | None = None
    """Leave it out to keep the one there is. An empty one removes it."""


class TelegramSettingsInfo(BaseModel):
    token_set: bool
    changed: Change | None


class TelegramSettingsChange(BaseModel):
    token: str | None = None
    """From @BotFather. Leave it out to keep the one there is. An empty one removes it."""


class ServerSettings(BaseModel):
    ai: AISettingsInfo
    email: EmailSettingsInfo
    telegram: TelegramSettingsInfo
    admins: list[str]
    """From KOMORA_ADMINS. It can only be changed there."""


class AICheck(BaseModel):
    problem: str | None
    """What went wrong, in the words of the program that failed."""
    models: list[str]
    """The models that the AI service has."""


class EmailCheck(BaseModel):
    problem: str | None
    sent_to: str | None


class TelegramCheck(BaseModel):
    problem: str | None
    bot: str | None
    """The bot's user name."""


Group = Literal["ai", "email", "telegram"]

_AI = {
    "url": "ai_url",
    "text_model": "ai_text_model",
    "photo_model": "ai_photo_model",
    "search_model": "ai_search_model",
    "daily_budget": "ai_daily_budget",
    "photo_price": "ai_photo_price",
    "key": "ai_key",
}
_EMAIL = {
    "host": "smtp_host",
    "port": "smtp_port",
    "tls": "smtp_tls",
    "user": "smtp_user",
    "from_address": "smtp_from",
    "password": "smtp_password",
}


def _live(request: Request) -> Live:
    live: Live = request.app.state.live
    return live


def _change(live: Live, group: str) -> Change | None:
    row = live.saved.get(group)
    if row is None:
        return None
    return Change(at=row.changed_at, by=row.changed_by.name if row.changed_by else None)


async def _server_settings(live: Live, db: AsyncSession) -> ServerSettings:
    s = live.settings
    photos_today = await count_uses(db, UseKind.PHOTO_AI, day_start(s))
    return ServerSettings(
        ai=AISettingsInfo(
            url=s.ai_url,
            text_model=s.ai_text_model,
            photo_model=s.ai_photo_model,
            search_model=s.ai_search_model,
            daily_budget=s.ai_daily_budget,
            photo_price=s.ai_photo_price,
            photos_today=photos_today,
            key_set=s.ai_key is not None,
            changed=_change(live, "ai"),
        ),
        email=EmailSettingsInfo(
            host=s.smtp_host,
            port=s.smtp_port,
            tls=s.smtp_tls,
            user=s.smtp_user,
            from_address=s.smtp_from,
            password_set=s.smtp_password is not None,
            changed=_change(live, "email"),
        ),
        telegram=TelegramSettingsInfo(
            token_set=s.telegram_token is not None, changed=_change(live, "telegram")
        ),
        admins=s.admins,
    )


_TELEGRAM = {"token": "telegram_token"}


def _values(live: Live, body: BaseModel, names: dict[str, str], secret: str) -> dict[str, Any]:
    """The settings a form asks for, in the names Settings uses, empty texts as nothing."""
    values = {
        names[field]: value if value != "" else None
        for field, value in body.model_dump().items()
        if field != secret
    }
    hidden = getattr(body, secret)
    current = getattr(live.settings, names[secret])
    values[names[secret]] = current if hidden is None else (SecretStr(hidden) if hidden else None)
    return values


@router.get("/settings")
async def get_settings(request: Request, _: AdminUser, db: Db) -> ServerSettings:
    return await _server_settings(_live(request), db)


@router.put("/settings/ai")
async def change_ai_settings(
    request: Request, body: AISettingsChange, user: AdminUser, db: Db
) -> ServerSettings:
    live = _live(request)
    await live.save(db, "ai", _values(live, body, _AI, "key"), by=user.id)
    request.app.state.worker.wake()  # A new search model means reading every item again.
    return await _server_settings(live, db)


@router.put("/settings/email")
async def change_email_settings(
    request: Request, body: EmailSettingsChange, user: AdminUser, db: Db
) -> ServerSettings:
    live = _live(request)
    await live.save(db, "email", _values(live, body, _EMAIL, "password"), by=user.id)
    return await _server_settings(live, db)


@router.put("/settings/telegram")
async def change_telegram_settings(
    request: Request, body: TelegramSettingsChange, user: AdminUser, db: Db
) -> ServerSettings:
    live = _live(request)
    await live.save(db, "telegram", _values(live, body, _TELEGRAM, "token"), by=user.id)
    return await _server_settings(live, db)


@router.delete("/settings/{group}")
async def use_environment(request: Request, group: Group, _: AdminUser, db: Db) -> ServerSettings:
    """Forget what was changed on screen, and use the environment's settings again."""
    live = _live(request)
    await live.forget(db, group)
    return await _server_settings(live, db)


@router.post("/settings/ai/check")
async def check_ai_settings(request: Request, body: AISettingsChange, _: AdminUser) -> AICheck:
    """Ask the AI service in the form which models it has, without saving anything."""
    live = _live(request)
    trial = live.trial(_values(live, body, _AI, "key"))
    if not trial.ai_url:
        return AICheck(problem=None, models=[])
    ai = AI(trial)
    try:
        return AICheck(problem=None, models=sorted(await ai.models()))
    except AIUnavailable as error:
        return AICheck(problem=str(error), models=[])
    finally:
        await ai.close()


@router.post("/settings/email/check")
async def check_email_settings(
    request: Request, body: EmailSettingsChange, user: AdminUser
) -> EmailCheck:
    """Send an email to the admin with the settings in the form, without saving them."""
    live = _live(request)
    trial = live.trial(_values(live, body, _EMAIL, "password"))
    if not trial.smtp_host or not user.email:
        return EmailCheck(problem=None, sent_to=None)
    try:
        await asyncio.to_thread(mail.send, [mail.write_test(user, trial)], trial, strict=True)
    except (OSError, smtplib.SMTPException) as error:
        return EmailCheck(problem=f"{type(error).__name__}: {error}", sent_to=None)
    return EmailCheck(problem=None, sent_to=user.email)


@router.post("/settings/telegram/check")
async def check_telegram_settings(
    request: Request, body: TelegramSettingsChange, admin: AdminUser
) -> TelegramCheck:
    """Ask Telegram for the bot's name with the token in the form, without saving it."""
    live = _live(request)
    trial = live.trial(_values(live, body, _TELEGRAM, "token"))
    if not trial.telegram_token:
        return TelegramCheck(problem=None, bot=None)
    bot = Telegram(trial.telegram_token.get_secret_value(), trial.telegram_api)
    try:
        return TelegramCheck(problem=None, bot=await bot.name())
    except TelegramUnavailable as error:
        return TelegramCheck(problem=str(error), bot=None)
    finally:
        await bot.close()


# What the AI service wrote about photos


class Written(BaseModel):
    title: str
    description: str
    category_id: str


class AIAnswer(BaseModel):
    id: UUID
    created_at: datetime
    model: str
    photos: list[UUID]
    """Those that are still there. Their files are at /api/photos/<id>/small."""
    photos_removed: int
    written: Written
    now: Written | None
    """What the thing says now. Empty if it was never saved, or has been deleted."""
    reported_at: datetime | None
    wrong: list[str]
    """Which of title, description and category_id are wrong, says its owner."""
    comment: str


class AIAnswers(BaseModel):
    answers: list[AIAnswer]
    reported: int
    never_saved: int


@router.get("/ai-answers")
async def list_ai_answers(_: AdminUser, db: Db) -> AIAnswers:
    """Everything from the last 30 days, and every mistake that people reported, newest first."""
    rows = (
        await db.execute(
            select(Suggestion, Item)
            .outerjoin(Item, (Item.id == Suggestion.item_id) & Item.deleted_at.is_(None))
            .where(
                or_(
                    Suggestion.reported_at.is_not(None),
                    Suggestion.created_at > func.now() - KEEP_UNSAVED,
                )
            )
            .order_by(Suggestion.created_at.desc())
            .limit(500)
        )
    ).all()
    wanted = {photo for suggestion, _ in rows for photo in suggestion.photos}
    there = set(await db.scalars(select(Photo.id).where(Photo.id.in_(wanted))))
    answers = []
    for suggestion, item in rows:
        photos = [photo for photo in suggestion.photos if photo in there]
        answers.append(
            AIAnswer(
                id=suggestion.id,
                created_at=suggestion.created_at,
                model=suggestion.model,
                photos=photos,
                photos_removed=len(suggestion.photos) - len(photos),
                written=Written.model_validate(suggestion, from_attributes=True),
                now=Written.model_validate(item, from_attributes=True) if item else None,
                reported_at=suggestion.reported_at,
                wrong=suggestion.wrong,
                comment=suggestion.comment,
            )
        )
    return AIAnswers(
        answers=answers,
        reported=sum(answer.reported_at is not None for answer in answers),
        never_saved=sum(suggestion.item_id is None for suggestion, _ in rows),
    )
