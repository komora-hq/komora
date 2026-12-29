"""The settings in use: those from the environment, with what admins changed on screen.

Like in Open WebUI, the environment gives the first values, and a change on screen wins over it
until an admin goes back to the environment's. Komora runs as one process, so a change takes effect
at once: what depends on these settings is made again.
"""

import asyncio
import base64
import hashlib
import logging
from collections.abc import Mapping
from typing import Any
from uuid import UUID

from cryptography.fernet import Fernet
from cryptography.fernet import InvalidToken
from pydantic import SecretStr
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from komora.ai import AI
from komora.auth.providers import Providers
from komora.models import SavedSettings
from komora.settings import OIDCProvider
from komora.settings import Settings

log = logging.getLogger(__name__)

GROUPS: dict[str, tuple[str, ...]] = {
    "ai": (
        "ai_url",
        "ai_key",
        "ai_text_model",
        "ai_photo_model",
        "ai_search_model",
        "ai_daily_budget",
        "ai_photo_price",
    ),
    "email": ("smtp_host", "smtp_port", "smtp_tls", "smtp_user", "smtp_password", "smtp_from"),
    "telegram": ("telegram_token",),
}
"""The settings that can be changed on screen, in the groups they are changed in together."""

PROVIDERS = "providers"
"""The group for identity providers that admins added on screen. Those from the environment stay."""

SECRET = {"ai_key", "smtp_password", "client_secret", "telegram_token"}

_OLD_ONES_LIVE = 120
"""Seconds that a replaced AI client stays open, for the questions it is still answering."""


def _ai(settings: Settings) -> AI:
    """Start without AI rather than not at all, if what was saved cannot be used."""
    try:
        return AI(settings)
    except (ValueError, TypeError) as error:  # UnicodeEncodeError is a ValueError.
        log.error("Cannot use the AI service's settings, so Komora goes on without it: %r", error)
        return AI(settings.model_copy(update={"ai_url": None, "ai_key": None}))


class Live:
    def __init__(self, env: Settings) -> None:
        self.env = env
        self.settings = env
        self.saved: dict[str, SavedSettings] = {}
        """What admins changed, by group."""
        self.ai = AI(env)
        self.providers = Providers(env.oidc_providers)
        self._cipher = Fernet(
            base64.urlsafe_b64encode(
                hashlib.sha256(
                    b"komora settings\0" + env.secret_key.get_secret_value().encode()
                ).digest()
            )
        )
        self._closing: set[asyncio.Task[None]] = set()

    async def load(self, db: AsyncSession) -> None:
        """Read what admins changed, and use it."""
        saved = await db.scalars(
            select(SavedSettings).options(joinedload(SavedSettings.changed_by))
        )
        self._use({row.group: row for row in saved})

    def stored(self, group: str, values: Mapping[str, Any]) -> dict[str, Any]:
        """How a group's settings are kept in the database: passwords and keys encrypted."""
        if group == PROVIDERS:
            added: list[OIDCProvider] = values[PROVIDERS]
            return {
                PROVIDERS: [
                    provider.model_dump(mode="json")
                    | {"client_secret": self._seal("client_secret", provider.client_secret)}
                    for provider in added
                ]
            }
        return {name: self._seal(name, values[name]) for name in GROUPS[group]}

    def added_providers(self) -> list[OIDCProvider]:
        """The identity providers that admins added on screen."""
        fixed = {provider.id for provider in self.env.oidc_providers}
        return [provider for provider in self.settings.oidc_providers if provider.id not in fixed]

    def trial(self, changes: Mapping[str, Any]) -> Settings:
        """The settings with these changes, without using them."""
        return self.settings.model_copy(update=dict(changes))

    def _use(self, saved: dict[str, SavedSettings]) -> None:
        changes: dict[str, Any] = {}
        for group, row in saved.items():
            if group in GROUPS:
                # A setting that is newer than what was saved comes from the environment.
                changes |= {
                    name: self._open(name, row.values[name])
                    for name in GROUPS[group]
                    if name in row.values
                }
        if PROVIDERS in saved:
            changes["oidc_providers"] = [
                *self.env.oidc_providers,
                *self._providers(saved[PROVIDERS].values.get(PROVIDERS, [])),
            ]
        settings = self.env.model_copy(update=changes)
        old_ai = self.ai
        self.saved, self.settings = saved, settings
        self.ai = _ai(settings)
        self.providers = Providers(settings.oidc_providers)
        if old_ai is not self.ai:
            self._close_later(old_ai)

    async def save(self, db: AsyncSession, group: str, values: Mapping[str, Any], by: UUID) -> None:
        """Keep a group's settings and use them. Commits."""
        row = await db.get(SavedSettings, group, with_for_update=True)
        if row is None:
            row = SavedSettings(group=group)
            db.add(row)
        row.values, row.changed_by_id = self.stored(group, values), by
        row.changed_at = func.now()
        await db.flush()
        await db.refresh(row, ["changed_at", "changed_by"])
        await db.commit()
        self._use(self.saved | {group: row})

    async def forget(self, db: AsyncSession, group: str) -> None:
        """Go back to the environment's settings for a group. Commits."""
        row = await db.get(SavedSettings, group)
        if row:
            await db.delete(row)
            await db.commit()
        self._use({name: row for name, row in self.saved.items() if name != group})

    def _providers(self, stored: list[dict[str, Any]]) -> list[OIDCProvider]:
        fixed = {provider.id for provider in self.env.oidc_providers}
        found = []
        for raw in stored:
            secret = self._open("client_secret", raw.get("client_secret"))
            if secret is not None and raw.get("id") not in fixed:
                found.append(OIDCProvider.model_validate(raw | {"client_secret": secret}))
        return found

    async def close(self) -> None:
        await self.ai.close()
        for task in list(self._closing):
            task.cancel()

    def _close_later(self, ai: AI) -> None:
        async def close() -> None:
            await asyncio.sleep(_OLD_ONES_LIVE)
            await ai.close()

        try:
            task = asyncio.get_running_loop().create_task(close())
        except RuntimeError:  # Not running yet, so nothing has used it.
            return
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)

    def _seal(self, name: str, value: Any) -> Any:
        if name not in SECRET or value is None:
            return value
        plain = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
        return {"sealed": self._cipher.encrypt(plain.encode()).decode()}

    def _open(self, name: str, value: Any) -> Any:
        if name not in SECRET or value is None:
            return value
        try:
            return SecretStr(self._cipher.decrypt(value["sealed"].encode()).decode())
        except InvalidToken, KeyError, TypeError:
            # The secret key has changed since, so it has to be entered again.
            log.warning("A saved %s cannot be read with this secret key", name)
            return None
