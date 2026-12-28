"""Identity providers that admins add on screen, such as Google or a company's Microsoft account."""

from typing import Annotated
from typing import Literal
from urllib.parse import urlsplit

import httpx2
from fastapi import APIRouter
from fastapi import Request
from pydantic import BaseModel
from pydantic import Field
from pydantic import SecretStr
from pydantic import StringConstraints

from komora.auth.sessions import AdminUser
from komora.communities.slugs import slugify
from komora.db import Db
from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.errors import Problem
from komora.live import PROVIDERS
from komora.live import Live
from komora.settings import OIDCProvider

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    responses={status: {"model": Problem} for status in (401, 403, 404, 409, 422)},
)

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]

GOOGLE = "https://accounts.google.com"
MICROSOFT = "https://login.microsoftonline.com/{tenant}/v2.0"


class ProviderInfo(BaseModel):
    id: str
    name: str
    issuer: str
    client_id: str
    trust_email: bool
    registration: bool
    from_environment: bool
    """Set in KOMORA_OIDC_PROVIDERS, and so only changed there."""
    callback_url: str
    """The redirect address to give the provider."""


class NewProvider(BaseModel):
    kind: Literal["google", "microsoft", "other"]
    tenant: Text | None = None
    """For Microsoft: the directory (tenant) ID, or a domain of the organization."""
    name: Text | None = None
    """For other providers: the name on the sign-in button."""
    issuer: Text | None = None
    """For other providers: their address, such as https://id.example.org/realms/home."""
    client_id: Text
    client_secret: Annotated[str, StringConstraints(min_length=1, max_length=2000)]
    trust_email: bool = False
    """It checks that email addresses belong to the people who use them. Always so for Google."""
    registration: bool = False
    """People can create an account there by themselves."""


class ProviderCheck(BaseModel):
    problem: str | None
    issuer: str | None
    """The address the provider gives for itself."""
    callback_url: str
    """The redirect address to give the provider."""


class Providers(BaseModel):
    providers: list[ProviderInfo]
    callback_base: str
    """Add the provider's id to it to get its redirect address."""
    registration: bool
    """Whether KOMORA_REGISTRATION lets people create accounts at all."""


def _live(request: Request) -> Live:
    live: Live = request.app.state.live
    return live


def _list(live: Live) -> Providers:
    fixed = {provider.id for provider in live.env.oidc_providers}
    base = f"{live.settings.public_url}/api/auth/callback/"
    return Providers(
        providers=[
            ProviderInfo(
                id=p.id,
                name=p.name,
                issuer=p.issuer,
                client_id=p.client_id,
                trust_email=p.trust_email,
                registration=p.registration,
                from_environment=p.id in fixed,
                callback_url=base + p.id,
            )
            for p in live.settings.oidc_providers
        ],
        callback_base=base,
        registration=live.settings.registration,
    )


def _where(body: NewProvider) -> tuple[str, str, str, bool, bool]:
    """Its id, name, address, whether it checks email addresses, and whether people can sign up."""
    if body.kind == "google":
        return "google", "Google", GOOGLE, True, False
    if body.kind == "microsoft":
        if not body.tenant:
            raise ApiError(422, ErrorCode.PROVIDER_INCOMPLETE)
        # Each organization has its own address. The one for everyone cannot be checked.
        issuer = MICROSOFT.format(tenant=body.tenant.strip("/"))
        return "microsoft", "Microsoft", issuer, body.trust_email, False
    if not body.name or not body.issuer:
        raise ApiError(422, ErrorCode.PROVIDER_INCOMPLETE)
    address = urlsplit(body.issuer)
    if address.scheme not in ("http", "https") or not address.netloc:
        raise ApiError(422, ErrorCode.PROVIDER_INCOMPLETE)
    return slugify(body.name), body.name, body.issuer, body.trust_email, body.registration


def _discovery(address: str) -> str:
    return f"{address.rstrip('/')}/.well-known/openid-configuration"


async def _issuer(address: str) -> str:
    """Read the provider's details, and return the address it gives for itself."""
    url = _discovery(address)
    async with httpx2.AsyncClient(timeout=15) as http:
        response = await http.get(url)
        response.raise_for_status()
        details = response.json()
    issuer = details.get("issuer") if isinstance(details, dict) else None
    if not isinstance(issuer, str) or not details.get("authorization_endpoint"):
        raise ValueError("this address has no OpenID Connect provider")
    return issuer


@router.get("/providers")
async def list_providers(request: Request, _: AdminUser) -> Providers:
    return _list(_live(request))


@router.post("/providers/check")
async def check_provider(request: Request, body: NewProvider, admin: AdminUser) -> ProviderCheck:
    """Whether the provider can be reached, without adding it."""
    provider_id, _, address, _, _ = _where(body)
    callback_url = _list(_live(request)).callback_base + provider_id
    try:
        issuer = await _issuer(address)
    except (httpx2.HTTPError, httpx2.InvalidURL, ValueError) as error:
        problem = f"{type(error).__name__}: {error}"
        return ProviderCheck(problem=problem, issuer=None, callback_url=callback_url)
    return ProviderCheck(problem=None, issuer=issuer, callback_url=callback_url)


@router.post("/providers", status_code=201)
async def add_provider(request: Request, body: NewProvider, user: AdminUser, db: Db) -> Providers:
    live = _live(request)
    provider_id, name, address, trust_email, registration = _where(body)
    if any(p.id == provider_id for p in live.settings.oidc_providers):
        raise ApiError(409, ErrorCode.PROVIDER_EXISTS)
    try:
        # Microsoft names an organization's address by its id, also when given its domain.
        issuer = await _issuer(address)
    except (httpx2.HTTPError, httpx2.InvalidURL, ValueError) as error:
        raise ApiError(422, ErrorCode.PROVIDER_UNREACHABLE) from error
    provider = OIDCProvider(
        id=provider_id or "provider",
        name=name,
        issuer=issuer,
        # Such as a Keycloak in Docker, which this server reaches at another address than people.
        discovery_url=None if issuer.rstrip("/") == address.rstrip("/") else _discovery(address),
        client_id=body.client_id,
        client_secret=SecretStr(body.client_secret),
        trust_email=trust_email,
        registration=registration,
    )
    added = [*live.added_providers(), provider]
    await live.save(db, PROVIDERS, {PROVIDERS: added}, by=user.id)
    return _list(live)


@router.delete("/providers/{provider_id}")
async def remove_provider(
    request: Request,
    provider_id: Annotated[str, Field(pattern=r"^[a-z0-9-]+$")],
    user: AdminUser,
    db: Db,
) -> Providers:
    """People who only signed in with it can no longer sign in, until it is added again."""
    live = _live(request)
    added = live.added_providers()
    if provider_id not in {p.id for p in added}:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    await live.save(db, PROVIDERS, {PROVIDERS: [p for p in added if p.id != provider_id]}, user.id)
    return _list(live)
