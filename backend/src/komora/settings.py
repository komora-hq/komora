"""Settings, read from KOMORA_* environment variables when the app starts."""

from pathlib import Path
from typing import Annotated
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from pydantic import AfterValidator
from pydantic import BaseModel
from pydantic import BeforeValidator
from pydantic import Field
from pydantic import SecretStr
from pydantic_settings import BaseSettings
from pydantic_settings import NoDecode
from pydantic_settings import SettingsConfigDict


def _site_address(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc or parts.path.strip("/"):
        raise ValueError("must be an address like https://komora.example.org, without a path")
    return f"{parts.scheme}://{parts.netloc}"


def _addresses(value: str | list[str]) -> list[str]:
    listed = value.split(",") if isinstance(value, str) else value
    return [address.strip().lower() for address in listed if address.strip()]


def _different_ids(providers: list[OIDCProvider]) -> list[OIDCProvider]:
    if len({provider.id for provider in providers}) < len(providers):
        raise ValueError("each identity provider needs its own id")
    return providers


def sendable_key(key: str) -> str:
    """A key goes in a header, which only takes Latin letters, digits and signs."""
    if not (key.isascii() and key.isprintable()):
        raise ValueError(
            "a key only has Latin letters, digits and signs: check the keyboard layout"
        )
    return key


def _sendable_secret(key: SecretStr | None) -> SecretStr | None:
    if key is not None:
        sendable_key(key.get_secret_value())
    return key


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
    registration: bool = False
    """People can create an account there by themselves, so show them a button for it."""
    account_url: str | None = None
    """Where people change or delete their account at this provider, such as Keycloak's
    <issuer>/account. Komora points there when someone deletes their Komora account."""
    trust_email: bool = False
    """Let this provider sign people in to an existing account with the same verified email.

    Only turn this on for providers that really check email addresses: one that does not
    would let anyone take over an account by claiming its address.
    """


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KOMORA_", env_ignore_empty=True)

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
    registration: bool = True
    """People can create an account with "Create an account", for providers that allow it.

    Turn it off so that only people who already have an account, such as from a company's
    directory, can sign in. The bundled Keycloak then also closes its own sign-up page.
    """
    admins: Annotated[list[str], NoDecode, BeforeValidator(_addresses)] = []
    """Email addresses of the people who run this Komora, separated by commas.

    They can change settings on screen. An address only counts once the identity provider has
    confirmed that it belongs to the person signing in.
    """
    operator: str | None = None
    """The person or organisation that runs this Komora and is responsible for its data.

    The privacy policy and the terms of use name them. A site open to the public needs this.
    """
    contact_email: str | None = None
    """Where people write with questions, such as about their data. Shown on every page."""
    operator_address: str | None = None
    """The operator's postal address, for the privacy policy."""
    hosting: str | None = None
    """Who keeps the server and its data, and in which country, such as "Hetzner, Germany"."""
    privacy_url: str | None = None
    """A privacy policy of your own, instead of the one Komora writes from these settings."""
    terms_url: str | None = None
    """Terms of use of your own, instead of the ones Komora writes from these settings."""
    photo_dir: Path = Path(".photos")
    """Folder where photos are kept, unless there is an S3 bucket for them."""
    s3_bucket: str | None = None
    """Keep photos in this bucket instead. Its files stay private: Komora hands them out itself."""
    s3_endpoint: str | None = None
    """Such as http://localhost:9000 for MinIO. Leave empty for Amazon S3."""
    s3_region: str = "us-east-1"
    s3_access_key: str | None = None
    """Leave empty on a server that Amazon already gives access to the bucket."""
    s3_secret_key: SecretStr | None = None
    time_zone: ZoneInfo = ZoneInfo("UTC")
    """Decides when a new day starts, and that reminders arrive in the morning."""
    web_dir: Path | None = None
    """Folder with the built web app. Leave empty when Vite serves it during development."""

    ai_url: str | None = None
    """An AI service with an OpenAI-style API, such as http://localhost:11434/v1 for Ollama."""
    ai_key: Annotated[SecretStr | None, AfterValidator(_sendable_secret)] = None
    ai_text_model: str | None = None
    """Suggests categories, and writes the other names and uses that help people find an item."""
    ai_photo_model: str | None = None
    """Fills in the form for an item from its photos. The text model can do both if it can see."""
    ai_text_options: dict[str, Any] = {"reasoning_effort": "none"}
    """Sent with every request to these two. Thinking first makes them about ten times slower."""
    ai_search_model: str | None = None
    """An embedding model, which finds things by meaning. Changing it is safe: Komora notices."""
    ai_search_prefix: str = (
        "Instruct: Given a search query, retrieve the household item that solves the need\nQuery: "
    )
    """What the search model expects in front of a question. Qwen needs this; others may not."""
    ai_search_cutoff: float = 0.42
    """How close in meaning, from 0 to 1, something must be to be shown. Depends on the model."""
    ai_request_cutoff: float = 0.46
    """The same, before someone is told that a new item may be what they asked for."""
    ai_timeout: Annotated[float, Field(gt=0)] = 300
    """Seconds to wait for a model's answer. Ollama first loads a model it has put away after five
    unused minutes, which took gemma4:31b over three minutes on a server with a slow disk."""

    smtp_host: str | None = None
    """The mail server. Leave empty to only notify people inside Komora."""
    smtp_port: int = 587
    smtp_tls: bool = False
    """Encrypted from the start, as on port 465. Otherwise encryption starts with STARTTLS."""
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str = "komora@localhost"

    telegram_token: SecretStr | None = None
    """From @BotFather in Telegram. People can then get notifications from that bot."""
    telegram_api: str = "https://api.telegram.org"

    @property
    def https(self) -> bool:
        return self.public_url.startswith("https://")
