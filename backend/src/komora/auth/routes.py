"""Signing in and out."""

import logging
import secrets
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Any
from typing import Literal
from urllib.parse import urlencode
from uuid import UUID

import httpx2
from authlib.integrations.starlette_client import OAuthError
from fastapi import APIRouter
from fastapi import Request
from fastapi import Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from komora.auth.accounts import Profile
from komora.auth.accounts import account_for
from komora.auth.providers import Providers
from komora.auth.sessions import COOKIE
from komora.auth.sessions import CurrentUser
from komora.auth.sessions import MaybeSession
from komora.auth.sessions import is_admin
from komora.auth.sessions import open_session
from komora.contacts import contacts_of
from komora.db import Db
from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.errors import Problem
from komora.fields import Contacts
from komora.fields import Language
from komora.limits import MAX_PHOTOS
from komora.limits import ai_budget_left
from komora.limits import limits_of
from komora.models import User
from komora.notifications.telegram import Telegram
from komora.notifications.telegram import TelegramUnavailable
from komora.settings import Settings

log = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])

_PROVIDER_FAULTS = (OAuthError, httpx2.HTTPError, ValueError)
"""What we can get from a provider that is down, set up wrongly, or answers with an error page."""


class SignInOption(BaseModel):
    id: str
    name: str
    registration: bool
    """Whether new people can create an account there."""


class Person(BaseModel):
    id: UUID
    name: str
    email: str | None
    emails: Literal["work", "address_unconfirmed", "not_set_up"]
    """Whether Komora can write to this person."""
    email_loans: bool
    email_requests: bool
    telegram: Literal["connected", "not_connected", "not_set_up"]
    """Whether Komora writes to this person through its Telegram bot, or has no bot."""
    telegram_loans: bool
    telegram_requests: bool
    on_leaderboard: bool
    contacts: Contacts
    """How others reach them. Needed before they lend or borrow."""
    admin: bool
    """Runs this Komora, and so can change its settings."""


class TelegramLink(BaseModel):
    url: str
    """Opens the bot in Telegram, which connects this person's chat. Works once, for an hour."""


class Preferences(BaseModel):
    """What to change. Everything left out stays as it is."""

    language: Language | None = None
    """For emails."""
    email_loans: bool | None = None
    email_requests: bool | None = None
    telegram_loans: bool | None = None
    telegram_requests: bool | None = None
    on_leaderboard: bool | None = None
    contacts: Contacts | None = None
    """All three at once: an empty one is removed."""


class SessionInfo(BaseModel):
    user: Person | None
    """Empty when nobody is signed in."""
    providers: list[SignInOption]
    photo_suggestions: bool
    """Whether there is an AI service that can fill in an item from its photos today."""
    plans_url: str | None
    """A page that says how to get a larger plan, to show next to each limit."""
    photos_per_item: int
    """How many photos each of this person's things can have."""


class SignedOut(BaseModel):
    redirect_to: str | None
    """Where to send the browser so the identity provider signs the person out too."""


@router.get("/session")
async def get_session(request: Request, session: MaybeSession, db: Db) -> SessionInfo:
    """Who is signed in, and how they could sign in."""
    settings = request.app.state.live.settings
    return SessionInfo(
        user=_person(session.user, request.app.state.live.settings) if session else None,
        providers=[
            SignInOption(
                id=p.id,
                name=p.name,
                registration=p.registration and request.app.state.live.settings.registration,
            )
            for p in request.app.state.live.providers
        ],
        photo_suggestions=bool(request.app.state.live.ai.photo_model)
        and await ai_budget_left(db, settings),
        plans_url=settings.plans_url,
        photos_per_item=(await limits_of(db, session.user_id, settings)).photos_per_item
        if session
        else MAX_PHOTOS,
    )


@router.patch("/me", responses={401: {"model": Problem}})
async def change_preferences(
    request: Request, body: Preferences, user: CurrentUser, db: Db
) -> Person:
    for name, value in body.model_dump(exclude_none=True, exclude={"contacts"}).items():
        setattr(user, name, value)
    if body.contacts is not None:
        user.phone, user.telegram, user.whatsapp = (
            body.contacts.phone,
            body.contacts.telegram,
            body.contacts.whatsapp,
        )
    await db.commit()
    return _person(user, request.app.state.live.settings)


def _person(user: User, settings: Settings) -> Person:
    return Person(
        id=user.id,
        name=user.name,
        email=user.email,
        emails="not_set_up"
        if not settings.smtp_host
        else ("work" if user.can_email else "address_unconfirmed"),
        email_loans=user.email_loans,
        email_requests=user.email_requests,
        telegram="not_set_up"
        if not settings.telegram_token
        else ("connected" if user.telegram_chat else "not_connected"),
        telegram_loans=user.telegram_loans,
        telegram_requests=user.telegram_requests,
        on_leaderboard=user.on_leaderboard,
        contacts=contacts_of(user),
        admin=is_admin(user, settings),
    )


@router.post("/me/telegram", responses={401: {"model": Problem}, 503: {"model": Problem}})
async def connect_telegram(request: Request, user: CurrentUser, db: Db) -> TelegramLink:
    """A link to the bot. When the person presses Start there, Komora can write to them."""
    settings: Settings = request.app.state.live.settings
    if not settings.telegram_token:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    bot = Telegram(settings.telegram_token.get_secret_value(), settings.telegram_api)
    try:
        name = await bot.name()
    except TelegramUnavailable as error:
        log.warning("Telegram does not work: %s", error)
        raise ApiError(503, ErrorCode.TELEGRAM_UNAVAILABLE) from error
    finally:
        await bot.close()
    user.telegram_code = secrets.token_urlsafe(24)  # Telegram allows up to 64 letters.
    user.telegram_code_expires_at = datetime.now(UTC) + timedelta(hours=1)
    await db.commit()
    return TelegramLink(url=f"https://t.me/{name}?start={user.telegram_code}")


@router.delete("/me/telegram", responses={401: {"model": Problem}})
async def disconnect_telegram(request: Request, user: CurrentUser, db: Db) -> Person:
    user.telegram_chat = user.telegram_code = user.telegram_code_expires_at = None
    await db.commit()
    return _person(user, request.app.state.live.settings)


@router.get("/auth/login/{provider_id}", include_in_schema=False)
async def login(
    request: Request,
    provider_id: str,
    return_to: str = "/",
    lang: Language | None = None,
    new: bool = False,
) -> Response:
    """Send someone to the identity provider, or to its registration page if they are new."""
    settings: Settings = request.app.state.live.settings
    providers: Providers = request.app.state.live.providers
    _, client = providers.get(provider_id)
    # Always a page of this site: the address is put after public_url when we come back.
    return_to = return_to if return_to.startswith("/") else "/"
    request.session["return_to"] = return_to
    request.session["lang"] = lang
    extra: dict[str, Any] = {"ui_locales": lang} if lang else {}
    if new and settings.registration:
        extra["prompt"] = "create"
    try:
        return await client.authorize_redirect(
            request, f"{settings.public_url}/api/auth/callback/{provider_id}", **extra
        )
    except _PROVIDER_FAULTS:
        log.exception("Identity provider %r is unreachable or set up wrongly", provider_id)
        return _sign_in_failed(settings, return_to)


@router.get("/auth/callback/{provider_id}", include_in_schema=False)
async def callback(request: Request, provider_id: str, db: Db, session: MaybeSession) -> Response:
    settings: Settings = request.app.state.live.settings
    providers: Providers = request.app.state.live.providers
    provider, client = providers.get(provider_id)
    return_to = request.session.get("return_to", "/")
    lang = request.session.get("lang")
    try:
        # Checks state, nonce, PKCE and the ID token's signature, issuer, audience and age.
        token = await client.authorize_access_token(request)
        profile = Profile.from_claims(token["userinfo"], provider)
    except (*_PROVIDER_FAULTS, KeyError) as error:
        log.warning("Sign-in with %r failed: %r", provider_id, error)
        request.session.clear()
        return _sign_in_failed(settings, return_to)
    request.session.clear()

    try:
        user = await account_for(db, profile)
    except IntegrityError:
        # The same person finished signing in twice at once; the account exists now.
        await db.rollback()
        session = None
        user = await account_for(db, profile)

    user.language = lang or user.language
    response = RedirectResponse(settings.public_url + return_to, 303)
    if session:
        await db.delete(session)
    sid = token["userinfo"].get("sid")
    await open_session(
        db, response, settings, user, provider_id, token["id_token"], str(sid) if sid else None
    )
    await db.commit()
    return response


def _sign_in_failed(settings: Settings, return_to: str) -> Response:
    """Send people back to where they started, so they can try again."""
    separator = "&" if "?" in return_to else "?"
    return RedirectResponse(f"{settings.public_url}{return_to}{separator}signin=failed", 303)


@router.post("/auth/logout")
async def logout(request: Request, response: Response, db: Db, session: MaybeSession) -> SignedOut:
    settings: Settings = request.app.state.live.settings
    response.delete_cookie(COOKIE, httponly=True, secure=settings.https, samesite="lax")
    if session is None:
        return SignedOut(redirect_to=None)
    await db.delete(session)
    await db.commit()  # First, so that a fault at the provider cannot keep someone signed in.
    redirect_to = await _provider_logout_url(request, session.provider, session.id_token)
    return SignedOut(redirect_to=redirect_to)


async def _provider_logout_url(request: Request, provider_id: str, id_token: str) -> str | None:
    settings: Settings = request.app.state.live.settings
    providers: Providers = request.app.state.live.providers
    if provider_id not in {provider.id for provider in providers}:
        return None  # The provider was removed from the settings since this person signed in.
    provider, client = providers.get(provider_id)
    try:
        metadata = await client.load_server_metadata()
    except _PROVIDER_FAULTS:
        log.exception("Identity provider %r is unreachable or set up wrongly", provider_id)
        return None
    endpoint = metadata.get("end_session_endpoint")
    if not endpoint:
        return None
    query = {
        "client_id": provider.client_id,
        "id_token_hint": id_token,
        "post_logout_redirect_uri": f"{settings.public_url}/",
    }
    return f"{endpoint}?{urlencode(query)}"
