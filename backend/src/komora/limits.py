"""What each plan allows, and counting what people use.

Each community has a plan. A person's own limits, such as how many things they can add, come from
the largest plan among their communities, so joining a community with a larger plan gives them
more. People in no community yet have the plan that new communities get.
"""

from dataclasses import dataclass
from datetime import datetime
from datetime import time
from uuid import UUID

from sqlalchemy import delete
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.models import Community
from komora.models import Membership
from komora.models import Plan
from komora.models import Use
from komora.models import UseKind
from komora.models import User
from komora.settings import Settings


@dataclass(frozen=True)
class Limits:
    """None means as many as people like."""

    ai_per_day: int | None
    """Things filled in from photos by the AI service, per person."""
    ai_per_month: int | None


PLANS = {
    Plan.FREE: Limits(ai_per_day=5, ai_per_month=20),
    Plan.PLUS: Limits(ai_per_day=20, ai_per_month=200),
    Plan.UNLIMITED: Limits(ai_per_day=None, ai_per_month=None),
}
_ORDER = list(Plan)
"""From the smallest plan to the largest."""

_COUNTING = 7_354_621
"""Locks the counting of uses, so that two people at once cannot both take the last one."""


async def plan_of(db: AsyncSession, user_id: UUID, settings: Settings) -> Plan:
    plans = set(
        await db.scalars(
            select(Community.plan)
            .join(Membership, Membership.community_id == Community.id)
            .where(Membership.user_id == user_id)
        )
    )
    return max(plans, key=_ORDER.index) if plans else settings.plan


def day_start(settings: Settings) -> datetime:
    """When today began where this Komora is. Limits per day start again then."""
    today = datetime.now(settings.time_zone).date()
    return datetime.combine(today, time(), settings.time_zone)


def month_start(settings: Settings) -> datetime:
    today = datetime.now(settings.time_zone).date()
    return datetime.combine(today.replace(day=1), time(), settings.time_zone)


async def count_uses(
    db: AsyncSession, kind: UseKind, since: datetime, user_id: UUID | None = None
) -> int:
    """How often something was used since then, by one person or by everyone."""
    query = select(func.count()).where(Use.kind == kind, Use.created_at >= since)
    if user_id is not None:
        query = query.where(Use.user_id == user_id)
    return await db.scalar(query) or 0


@dataclass(frozen=True)
class AIUse:
    id: UUID
    budget_used_up: bool
    """This was the question that spent the rest of today's budget."""


async def ai_budget_left(db: AsyncSession, settings: Settings) -> bool:
    """Whether Komora may still ask the AI about photos today."""
    budget = settings.ai_daily_budget
    if budget is None:
        return True
    used = await count_uses(db, UseKind.PHOTO_AI, day_start(settings))
    return used * settings.ai_photo_price < budget


async def use_ai(db: AsyncSession, user: User, settings: Settings) -> AIUse:
    """Count one more question to the AI about photos, unless it is over a limit or the budget.

    Commits, so that the use counts while the AI service is still answering.
    """
    limits = PLANS[await plan_of(db, user.id, settings)]
    await db.execute(select(func.pg_advisory_xact_lock(_COUNTING)))
    if not await ai_budget_left(db, settings):
        raise ApiError(503, ErrorCode.AI_BUDGET_USED)
    for limit, since, code in (
        (limits.ai_per_day, day_start(settings), ErrorCode.AI_LIMIT_DAY),
        (limits.ai_per_month, month_start(settings), ErrorCode.AI_LIMIT_MONTH),
    ):
        if limit is not None and await count_uses(db, UseKind.PHOTO_AI, since, user.id) >= limit:
            raise ApiError(429, code, limit)
    use = Use(user_id=user.id, kind=UseKind.PHOTO_AI)
    db.add(use)
    await db.flush()
    used_up = not await ai_budget_left(db, settings)
    await db.commit()
    return AIUse(id=use.id, budget_used_up=used_up)


async def give_back(db: AsyncSession, use_id: UUID) -> None:
    """The service did not answer, so it cost nothing. Commits."""
    await db.execute(delete(Use).where(Use.id == use_id))
    await db.commit()
