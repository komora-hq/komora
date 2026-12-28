"""Matching a sign-in at an identity provider to a Komora account."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from komora.models import Identity
from komora.models import User
from komora.settings import OIDCProvider


@dataclass(frozen=True)
class Profile:
    """What a provider told us about the person who just signed in."""

    issuer: str
    subject: str
    name: str
    email: str | None
    email_verified: bool
    can_email: bool

    @classmethod
    def from_claims(cls, claims: Mapping[str, Any], provider: OIDCProvider) -> Profile:
        email = str(claims.get("email") or "").strip().lower() or None
        # Usernames are often email addresses. Other members see this name, so drop the domain.
        username = str(claims.get("preferred_username") or email or "").split("@")[0]
        return cls(
            issuer=claims["iss"],
            subject=claims["sub"],
            name=str(claims.get("name") or "").strip() or username or "?",
            email=email,
            email_verified=bool(
                provider.trust_email and email and claims.get("email_verified") is True
            ),
            # Some providers only have real addresses, and so never say whether one is verified.
            can_email=bool(email and claims.get("email_verified", provider.trust_email) is True),
        )


async def account_for(db: AsyncSession, profile: Profile) -> User:
    """Find the account this sign-in belongs to, or create one, and update its details."""
    identity = await db.scalar(
        select(Identity)
        .options(joinedload(Identity.user))
        .where(Identity.issuer == profile.issuer, Identity.subject == profile.subject)
    )
    verified_owner = None
    if profile.email_verified:
        verified_owner = await db.scalar(
            select(User).where(User.email == profile.email, User.email_verified)
        )

    if identity:
        user = identity.user
    else:
        user = verified_owner or User()
        db.add(Identity(issuer=profile.issuer, subject=profile.subject, user=user))

    user.name = profile.name
    address_is_taken = verified_owner is not None and verified_owner is not user
    would_lose_proof = user.email_verified and not profile.email_verified
    if not address_is_taken and not would_lose_proof:
        user.email = profile.email
        user.email_verified = profile.email_verified
        user.can_email = profile.can_email

    await db.flush()
    return user
