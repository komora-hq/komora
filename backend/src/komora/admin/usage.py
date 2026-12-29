"""For the people who run this Komora: how much people and communities use, and their plans."""

from uuid import UUID

from fastapi import APIRouter
from fastapi import Request
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy import update

from komora.auth.sessions import AdminUser
from komora.db import Db
from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.errors import Problem
from komora.limits import count_uses
from komora.limits import day_start
from komora.limits import month_start
from komora.models import Community
from komora.models import Membership
from komora.models import Plan
from komora.models import Share
from komora.models import Use
from komora.models import UseKind
from komora.models import User
from komora.settings import Settings

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    responses={status: {"model": Problem} for status in (401, 403, 404)},
)

LONGEST_LIST = 500


class PersonUsage(BaseModel):
    id: UUID
    name: str
    email: str | None
    ai_today: int
    """Things the AI filled in from their photos today."""
    ai_month: int
    """And this month."""
    ai_blocked: bool


class CommunityUsage(BaseModel):
    slug: str
    name: str
    plan: Plan
    members: int
    items: int
    """Things shared in it."""
    ai_month: int
    """Things the AI filled in this month for the people in it, wherever they shared them."""


class Usage(BaseModel):
    ai_today: int
    ai_month: int
    people: list[PersonUsage]
    """Those who asked the AI this month, the most first, and those who are blocked."""
    communities: list[CommunityUsage]
    """Those whose people asked the AI most this month first."""


class NewPlan(BaseModel):
    plan: Plan


class AIBlock(BaseModel):
    blocked: bool


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.live.settings
    return settings


@router.get("/usage")
async def get_usage(request: Request, _: AdminUser, db: Db) -> Usage:
    settings = _settings(request)
    today, month = day_start(settings), month_start(settings)
    ai = (Use.kind == UseKind.PHOTO_AI) & (Use.created_at >= month)
    ai_today = func.count().filter(Use.created_at >= today)
    people = await db.execute(
        select(User, ai_today, func.count(Use.id))
        .outerjoin(Use, (Use.user_id == User.id) & ai)
        .group_by(User.id)
        .having(or_(func.count(Use.id) > 0, User.ai_blocked))
        .order_by(func.count(Use.id).desc(), func.lower(User.name))
        .limit(LONGEST_LIST)
    )

    members = (
        select(func.count())
        .where(Membership.community_id == Community.id)
        .correlate(Community)
        .scalar_subquery()
    )
    shared = (
        select(func.count())
        .where(Share.community_id == Community.id)
        .correlate(Community)
        .scalar_subquery()
    )
    ai_month = (
        select(func.count())
        .select_from(Use)
        .join(Membership, Membership.user_id == Use.user_id)
        .where(Membership.community_id == Community.id, ai)
        .correlate(Community)
        .scalar_subquery()
    )
    communities = await db.execute(
        select(Community, members, shared, ai_month)
        .order_by(ai_month.desc(), func.lower(Community.name))
        .limit(LONGEST_LIST)
    )
    return Usage(
        ai_today=await count_uses(db, UseKind.PHOTO_AI, today),
        ai_month=await count_uses(db, UseKind.PHOTO_AI, month),
        people=[
            PersonUsage(
                id=user.id,
                name=user.name,
                email=user.email,
                ai_today=used_today,
                ai_month=used_month,
                ai_blocked=user.ai_blocked,
            )
            for user, used_today, used_month in people
        ],
        communities=[
            CommunityUsage(
                slug=community.slug,
                name=community.name,
                plan=community.plan,
                members=member_count,
                items=item_count,
                ai_month=used,
            )
            for community, member_count, item_count, used in communities
        ],
    )


@router.put("/communities/{slug}/plan", status_code=204)
async def change_plan(slug: str, body: NewPlan, _: AdminUser, db: Db) -> None:
    """What it allows changes at once. Nothing is removed if the new plan allows less."""
    changed = await db.scalar(
        update(Community)
        .where(Community.slug == slug)
        .values(plan=body.plan)
        .returning(Community.id)
    )
    if not changed:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    await db.commit()


@router.put("/people/{user_id}/ai", status_code=204)
async def block_ai(user_id: UUID, body: AIBlock, _: AdminUser, db: Db) -> None:
    """Stop someone from asking the AI about photos, or let them again."""
    changed = await db.scalar(
        update(User).where(User.id == user_id).values(ai_blocked=body.blocked).returning(User.id)
    )
    if not changed:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    await db.commit()
