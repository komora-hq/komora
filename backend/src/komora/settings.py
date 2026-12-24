"""Settings, read from KOMORA_* environment variables when the app starts."""

from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def _site_address(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc or parts.path.strip("/"):
        raise ValueError("must be an address like https://komora.example.org, without a path")
    return f"{parts.scheme}://{parts.netloc}"


def _different_ids(providers: list[OIDCProvider]) -> list[OIDCProvider]:
    if len({provider.id for provider in providers}) < len(providers):
        raise ValueError("each identity provider needs its own id")
    return providers


class OIDCProvider(BaseModel):
    """An identity provider that people can sign in with, such as Keycloak."""

    id: Annotated[str, Field(pattern=r"^[a-z0-9-]+$")]
    """Short name, used in the callback address: /api/auth/callback/<id>."""
    name: str
    issuer: str
    """The provider's address, exactly as it gives it, such as https://id.example.org/realms/home."""
    discovery_url: str | None = None
    """Where the server finds the provider's details, if it cannot use the issuer's address."""
    client_id: str
    client_secret: SecretStr
    scope: str = "openid email profile"
    trust_email: bool = False
    """Let this provider sign people in to an existing account with the same verified email.

    Only turn this on for providers that really check email addresses: one that does not
    would let anyone take over an account by claiming its address.
    """


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KOMORA_")

    database_url: str
    """postgresql+psycopg://user:password@host/database"""
    public_url: Annotated[str, AfterValidator(_site_address)]
    """The address people type in their browser."""
    secret_key: Annotated[SecretStr, Field(min_length=32)]
    """Signs the short-lived cookie used while someone is signing in."""
    oidc_providers: Annotated[
        list[OIDCProvider], Field(min_length=1), AfterValidator(_different_ids)
    ]
    session_days: Annotated[int, Field(gt=0)] = 30
    web_dir: Path | None = None
    """Folder with the built web app. Leave empty when Vite serves it during development."""

    @property
    def https(self) -> bool:
        return self.public_url.startswith("https://")
