"""Ending Komora sessions when the identity provider says so.

Keycloak and other providers can tell an app that someone signed out there, or was switched off,
with OpenID Connect Back-Channel Logout. That way someone who leaves a company is signed out of
Komora at once, and not when their session would end by itself.
https://openid.net/specs/openid-connect-backchannel-1_0.html
"""

import logging
import time
from typing import Annotated
from typing import Any

import httpx2
from authlib.integrations.starlette_client import OAuthError
from fastapi import APIRouter
from fastapi import Form
from fastapi import Request
from fastapi import Response
from fastapi.responses import JSONResponse
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet
from sqlalchemy import delete
from sqlalchemy import select

from komora.db import Db
from komora.errors import ApiError
from komora.live import Live
from komora.models import Identity
from komora.models import LoginSession

log = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])

EVENT = "http://schemas.openid.net/event/backchannel-logout"
_LATEST = 10 * 60
"""Seconds that a logout token may be old, or come from a clock that is ahead."""


class _Refused(Exception):
    pass


@router.post("/auth/backchannel-logout/{provider_id}", include_in_schema=False)
async def backchannel_logout(
    request: Request, provider_id: str, logout_token: Annotated[str, Form()], db: Db
) -> Response:
    live: Live = request.app.state.live
    try:
        provider, client = live.providers.get(provider_id)
    except ApiError:
        return _refused("unknown provider")
    try:
        metadata = await client.load_server_metadata()
        try:
            claims = _claims(logout_token, await client.fetch_jwk_set(), metadata["issuer"])
        except JoseError:
            # The provider may have started signing with a new key since we last fetched them.
            claims = _claims(
                logout_token, await client.fetch_jwk_set(force=True), metadata["issuer"]
            )
        audience = claims["aud"]
        # One app's name, or a list of them. A name inside a longer one is another app.
        if provider.client_id not in ([audience] if isinstance(audience, str) else audience):
            raise _Refused("it is for another app")
    except (_Refused, JoseError, ValueError, KeyError, TypeError) as error:
        log.warning("Refused a logout from %r: %s", provider_id, error)
        return _refused(str(error))
    except (OAuthError, httpx2.HTTPError, RuntimeError) as error:
        log.warning("Could not check a logout from %r: %s", provider_id, error)
        return Response(status_code=503, headers={"Cache-Control": "no-store"})

    ended = delete(LoginSession).where(LoginSession.provider == provider_id)
    if sid := claims.get("sid"):
        ended = ended.where(LoginSession.provider_session == str(sid))
    else:
        person = select(Identity.user_id).where(
            Identity.issuer == claims["iss"], Identity.subject == str(claims["sub"])
        )
        ended = ended.where(LoginSession.user_id.in_(person.scalar_subquery()))
    await db.execute(ended)
    await db.commit()
    return Response(status_code=200, headers={"Cache-Control": "no-store"})


def _claims(token: str, keys: Any, issuer: str) -> dict[str, Any]:
    """The logout token's claims, once its signature and contents are checked."""
    decoded = jwt.decode(token, KeySet.import_key_set(keys))
    claims: dict[str, Any] = decoded.claims
    jwt.JWTClaimsRegistry(
        iss={"essential": True, "value": issuer},
        aud={"essential": True},
        iat={"essential": True},
        leeway=_LATEST,
    ).validate(claims)
    if abs(time.time() - float(claims["iat"])) > _LATEST:
        raise _Refused("it is too old")
    if not isinstance(claims.get("events"), dict) or EVENT not in claims["events"]:
        raise _Refused("it is not a logout token")
    if "nonce" in claims:
        raise _Refused("it is an ID token")
    if not claims.get("sid") and not claims.get("sub"):
        raise _Refused("it says nobody")
    return claims


def _refused(why: str) -> Response:
    return JSONResponse(
        {"error": "invalid_request", "error_description": why[:200]},
        status_code=400,
        headers={"Cache-Control": "no-store"},
    )
