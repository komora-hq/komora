"""Staying signed in: a random token in a cookie, matched to a row in the database."""

import hashlib
import secrets
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Annotated

from fastapi import Depends
from fastapi import Request
from fastapi import Response
from sqlalchemy import delete
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from komora.db import Db
from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.models import LoginSession
from komora.models import User
from komora.settings import Settings

COOKIE = "komora_session"


def _hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


async def open_session(
    db: AsyncSession,
    response: Response,
    settings: Settings,
    user: User,
    provider: str,
    id_token: str,
    provider_session: str | None = None,
) -> None:
    token = secrets.token_urlsafe(32)
    lifetime = timedelta(days=settings.session_days)
    db.add(
        LoginSession(
            token_hash=_hash(token),
            user=user,
            provider=provider,
            id_token=id_token,
            provider_session=provider_session,
            expires_at=datetime.now(UTC) + lifetime,
        )
    )
    await db.execute(delete(LoginSession).where(LoginSession.expires_at < func.now()))
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=settings.https,
        samesite="lax",
    )


async def _find_session(request: Request, db: Db) -> LoginSession | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    found: LoginSession | None = await db.scalar(
        select(LoginSession)
        .options(joinedload(LoginSession.user))
        .where(LoginSession.token_hash == _hash(token), LoginSession.expires_at > func.now())
    )
    return found


MaybeSession = Annotated[LoginSession | None, Depends(_find_session)]


async def _require_user(session: MaybeSession) -> User:
    if session is None:
        raise ApiError(401, ErrorCode.SIGNED_OUT)
    return session.user


CurrentUser = Annotated[User, Depends(_require_user)]


def is_admin(user: User, settings: Settings) -> bool:
    """Whether this person runs the server. The provider must have confirmed their address."""
    return bool(user.email and user.can_email and user.email in settings.admins)


async def _require_admin(request: Request, user: CurrentUser) -> User:
    if not is_admin(user, request.app.state.live.settings):
        raise ApiError(403, ErrorCode.FORBIDDEN)
    return user


AdminUser = Annotated[User, Depends(_require_admin)]
"""Someone who runs this Komora, as KOMORA_ADMINS says."""
