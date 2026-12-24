"""Signing in and out."""

import logging
from typing import Annotated, Any
from urllib.parse import urlencode
from uuid import UUID

import httpx2
from authlib.integrations.starlette_client import OAuthError
from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from komora.auth.accounts import Profile, account_for
from komora.auth.providers import Providers
from komora.auth.sessions import COOKIE, MaybeSession, open_session
from komora.db import Db
from komora.settings import Settings

log = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])


class SignInOption(BaseModel):
    id: str
    name: str


class Person(BaseModel):
    id: UUID
    name: str
    email: str | None


class SessionInfo(BaseModel):
    user: Person | None
    """Empty when nobody is signed in."""
    providers: list[SignInOption]


class SignedOut(BaseModel):
    redirect_to: str | None
    """Where to send the browser so the identity provider signs the person out too."""


@router.get("/session")
async def get_session(request: Request, session: MaybeSession) -> SessionInfo:
    """Who is signed in, and how they could sign in."""
    user = session.user if session else None
    return SessionInfo(
        user=Person(id=user.id, name=user.name, email=user.email) if user else None,
        providers=[SignInOption(id=p.id, name=p.name) for p in request.app.state.providers],
    )


@router.get("/auth/login/{provider_id}", include_in_schema=False)
async def login(
    request: Request,
    provider_id: str,
    return_to: str = "/",
    lang: Annotated[str | None, Query(pattern="^(en|uk)$")] = None,
) -> Response:
    settings: Settings = request.app.state.settings
    providers: Providers = request.app.state.providers
    _, client = providers.get(provider_id)
    # Always a page of this site: the address is put after public_url when we come back.
    return_to = return_to if return_to.startswith("/") else "/"
    request.session["return_to"] = return_to
    extra: dict[str, Any] = {"ui_locales": lang} if lang else {}
    try:
        return await client.authorize_redirect(
            request, f"{settings.public_url}/api/auth/callback/{provider_id}", **extra
        )
    except OAuthError, httpx2.HTTPError:
        log.exception("Identity provider %r is unreachable or set up wrongly", provider_id)
        return _sign_in_failed(settings, return_to)


@router.get("/auth/callback/{provider_id}", include_in_schema=False)
async def callback(request: Request, provider_id: str, db: Db, session: MaybeSession) -> Response:
    settings: Settings = request.app.state.settings
    providers: Providers = request.app.state.providers
    provider, client = providers.get(provider_id)
    return_to = request.session.get("return_to", "/")
    try:
        # Checks state, nonce, PKCE and the ID token's signature, issuer, audience and age.
        token = await client.authorize_access_token(request)
        profile = Profile.from_claims(token["userinfo"], provider)
    except (OAuthError, httpx2.HTTPError, KeyError) as error:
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

    response = RedirectResponse(settings.public_url + return_to, 303)
    if session:
        await db.delete(session)
    await open_session(db, response, settings, user, provider_id, token["id_token"])
    await db.commit()
    return response


def _sign_in_failed(settings: Settings, return_to: str) -> Response:
    """Send people back to where they started, so they can try again."""
    separator = "&" if "?" in return_to else "?"
    return RedirectResponse(f"{settings.public_url}{return_to}{separator}signin=failed", 303)


@router.post("/auth/logout")
async def logout(request: Request, response: Response, db: Db, session: MaybeSession) -> SignedOut:
    settings: Settings = request.app.state.settings
    response.delete_cookie(COOKIE, httponly=True, secure=settings.https, samesite="lax")
    if session is None:
        return SignedOut(redirect_to=None)
    redirect_to = await _provider_logout_url(request, session.provider, session.id_token)
    await db.delete(session)
    await db.commit()
    return SignedOut(redirect_to=redirect_to)


async def _provider_logout_url(request: Request, provider_id: str, id_token: str) -> str | None:
    settings: Settings = request.app.state.settings
    providers: Providers = request.app.state.providers
    if provider_id not in {provider.id for provider in providers}:
        return None  # The provider was removed from the settings since this person signed in.
    provider, client = providers.get(provider_id)
    try:
        metadata = await client.load_server_metadata()
    except OAuthError, httpx2.HTTPError:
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
