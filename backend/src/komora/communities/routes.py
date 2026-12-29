"""Communities, their members and the links that let people join."""

import secrets
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Annotated
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from fastapi import Depends
from fastapi import Request
from pydantic import BaseModel
from pydantic import StringConstraints
from sqlalchemy import ColumnElement
from sqlalchemy import exists
from sqlalchemy import func
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from komora.auth.sessions import CurrentUser
from komora.auth.sessions import MaybeSession
from komora.communities.slugs import slugify
from komora.db import Db
from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.errors import Problem
from komora.limits import PLANS
from komora.limits import limits_of
from komora.limits import must_be_under
from komora.models import Community
from komora.models import Invite
from komora.models import Membership
from komora.models import Plan
from komora.models import Role
from komora.models import User

router = APIRouter(
    tags=["communities"],
    responses={status: {"model": Problem} for status in (401, 403, 404, 409)},
)


class NewCommunity(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class CommunityInfo(BaseModel):
    slug: str
    name: str
    role: Role
    member_count: int


class Member(BaseModel):
    id: UUID
    name: str
    role: Role
    joined_at: datetime


class NewInvite(BaseModel):
    expires_in_days: Literal[1, 7, 30] | None = 7
    """Empty for a link that works until someone turns it off."""


class InviteInfo(BaseModel):
    id: UUID
    url: str
    expires_at: datetime | None
    joined_count: int


class InvitePreview(BaseModel):
    community_name: str
    member_count: int
    already_member_of: str | None
    """The community's slug, if the person looking at the invite is already in it."""


async def _membership(slug: str, user: CurrentUser, db: Db) -> Membership:
    membership: Membership | None = await db.scalar(
        select(Membership)
        .join(Membership.community)
        .options(joinedload(Membership.community))
        .where(Community.slug == slug, Membership.user_id == user.id)
    )
    if membership is None:
        # The same answer whether or not the community exists, so outsiders cannot probe for names.
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return membership


CurrentMembership = Annotated[Membership, Depends(_membership)]


async def _admin_membership(membership: CurrentMembership) -> Membership:
    if membership.role not in (Role.OWNER, Role.ADMIN):
        raise ApiError(403, ErrorCode.FORBIDDEN)
    return membership


AdminMembership = Annotated[Membership, Depends(_admin_membership)]


async def member_count(db: AsyncSession, community_id: UUID) -> int:
    count = (
        select(func.count()).select_from(Membership).where(Membership.community_id == community_id)
    )
    return await db.scalar(count) or 0


@router.get("/communities")
async def list_communities(user: CurrentUser, db: Db) -> list[CommunityInfo]:
    others = Membership.__table__.alias()
    count = (
        select(func.count())
        .select_from(others)
        .where(others.c.community_id == Community.id)
        .scalar_subquery()
    )
    rows = await db.execute(
        select(Community, Membership.role, count)
        .join(Membership, Membership.community_id == Community.id)
        .where(Membership.user_id == user.id)
        .order_by(func.lower(Community.name), Community.id)
    )
    return [
        CommunityInfo(slug=community.slug, name=community.name, role=role, member_count=members)
        for community, role, members in rows
    ]


@router.post("/communities", status_code=201)
async def create_community(
    request: Request, body: NewCommunity, user: CurrentUser, db: Db
) -> CommunityInfo:
    settings = request.app.state.live.settings
    limits = await limits_of(db, user.id, settings)
    owned = select(func.count()).where(Membership.user_id == user.id, Membership.role == Role.OWNER)
    must_be_under(await db.scalar(owned) or 0, limits.communities, ErrorCode.COMMUNITY_LIMIT)
    community = await add_community(db, body.name, user, settings.plan)
    await db.commit()
    return CommunityInfo(slug=community.slug, name=community.name, role=Role.OWNER, member_count=1)


async def add_community(
    db: AsyncSession, name: str, owner: User, plan: Plan = Plan.UNLIMITED
) -> Community:
    """Its address is made from its name, with something random at the end if that is taken."""
    base = slug = slugify(name)
    community: Community | None = None
    while not community:
        community = await db.scalar(
            insert(Community)
            .values(slug=slug, name=name, plan=plan)
            .on_conflict_do_nothing(index_elements=[Community.slug])
            .returning(Community)
        )
        slug = f"{base}-{secrets.token_hex(2)}"
    db.add(Membership(community_id=community.id, user_id=owner.id, role=Role.OWNER))
    return community


@router.get("/communities/{slug}")
async def get_community(membership: CurrentMembership, db: Db) -> CommunityInfo:
    return CommunityInfo(
        slug=membership.community.slug,
        name=membership.community.name,
        role=membership.role,
        member_count=await member_count(db, membership.community_id),
    )


@router.get("/communities/{slug}/members")
async def list_members(membership: CurrentMembership, db: Db) -> list[Member]:
    rows = await db.execute(
        select(User.id, User.name, Membership.role, Membership.joined_at)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.community_id == membership.community_id)
        .order_by(func.lower(User.name), User.id)
    )
    return [
        Member(id=id, name=name, role=role, joined_at=joined) for id, name, role, joined in rows
    ]


def _is_usable() -> ColumnElement[bool]:
    return Invite.revoked_at.is_(None) & or_(
        Invite.expires_at.is_(None), Invite.expires_at > func.now()
    )


def _invite_info(request: Request, invite: Invite) -> InviteInfo:
    return InviteInfo(
        id=invite.id,
        url=f"{request.app.state.live.settings.public_url}/join/{invite.token}",
        expires_at=invite.expires_at,
        joined_count=invite.joined_count,
    )


@router.get("/communities/{slug}/invites")
async def list_invites(request: Request, membership: AdminMembership, db: Db) -> list[InviteInfo]:
    invites = await db.scalars(
        select(Invite)
        .where(Invite.community_id == membership.community_id, _is_usable())
        .order_by(Invite.id.desc())
    )
    return [_invite_info(request, invite) for invite in invites]


@router.post("/communities/{slug}/invites", status_code=201)
async def create_invite(
    request: Request, body: NewInvite, membership: AdminMembership, user: CurrentUser, db: Db
) -> InviteInfo:
    lifetime = timedelta(days=body.expires_in_days) if body.expires_in_days else None
    invite = Invite(
        community_id=membership.community_id,
        token=secrets.token_urlsafe(16),
        created_by_id=user.id,
        expires_at=datetime.now(UTC) + lifetime if lifetime else None,
        joined_count=0,
    )
    db.add(invite)
    await db.commit()
    return _invite_info(request, invite)


@router.delete("/communities/{slug}/invites/{invite_id}", status_code=204)
async def revoke_invite(invite_id: UUID, membership: AdminMembership, db: Db) -> None:
    await db.execute(
        update(Invite)
        .where(
            Invite.id == invite_id,
            Invite.community_id == membership.community_id,
            Invite.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
    )
    await db.commit()


@router.get("/invites/{token}")
async def preview_invite(token: str, session: MaybeSession, db: Db) -> InvitePreview:
    """What an invite is for. Works before signing in, so people know what they are joining."""
    community: Community | None = await db.scalar(
        select(Community)
        .join(Invite, Invite.community_id == Community.id)
        .where(Invite.token == token, _is_usable())
    )
    if community is None:
        raise ApiError(404, ErrorCode.INVITE_INVALID)
    is_member = session is not None and await db.scalar(
        select(
            exists().where(
                Membership.community_id == community.id, Membership.user_id == session.user_id
            )
        )
    )
    return InvitePreview(
        community_name=community.name,
        member_count=await member_count(db, community.id),
        already_member_of=community.slug if is_member else None,
    )


@router.post("/invites/{token}/accept")
async def accept_invite(token: str, user: CurrentUser, db: Db) -> CommunityInfo:
    invite: Invite | None = await db.scalar(
        select(Invite)
        .options(joinedload(Invite.community, innerjoin=True))
        .where(Invite.token == token, _is_usable())
    )
    if invite is None:
        raise ApiError(404, ErrorCode.INVITE_INVALID)
    # Locked, so that two people cannot both take the last place.
    community = await db.get_one(Community, invite.community_id, with_for_update=True)
    is_member = await db.get(Membership, (community.id, user.id))
    if not is_member:
        members = await member_count(db, community.id)
        must_be_under(members, PLANS[community.plan].members, ErrorCode.COMMUNITY_FULL)
    joined = await db.scalar(
        insert(Membership)
        .values(community_id=invite.community_id, user_id=user.id, role=Role.MEMBER)
        .on_conflict_do_nothing()
        .returning(Membership.user_id)
    )
    if joined:
        await db.execute(
            update(Invite)
            .where(Invite.id == invite.id)
            .values(joined_count=Invite.joined_count + 1)
        )
    await db.commit()
    membership = await db.get_one(Membership, (invite.community_id, user.id))
    return CommunityInfo(
        slug=invite.community.slug,
        name=invite.community.name,
        role=membership.role,
        member_count=await member_count(db, invite.community_id),
    )
