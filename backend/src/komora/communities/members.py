"""Renaming a community, changing roles, removing people, and leaving."""

from typing import Annotated
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from pydantic import StringConstraints
from sqlalchemy import delete
from sqlalchemy import exists
from sqlalchemy import func
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from komora.auth.sessions import CurrentUser
from komora.communities.routes import AdminMembership
from komora.communities.routes import CommunityInfo
from komora.communities.routes import CurrentMembership
from komora.communities.routes import Member
from komora.communities.routes import member_count
from komora.db import Db
from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.errors import Problem
from komora.models import Community
from komora.models import Item
from komora.models import ItemRequest
from komora.models import Loan
from komora.models import LoanStatus
from komora.models import Membership
from komora.models import Notification
from komora.models import NotificationKind
from komora.models import Offer
from komora.models import Role
from komora.models import Share
from komora.models import User
from komora.notifications.notify import about_loan

router = APIRouter(
    tags=["communities"],
    responses={status: {"model": Problem} for status in (401, 403, 404, 409)},
)

_RANK = {Role.MEMBER: 1, Role.ADMIN: 2, Role.OWNER: 3}


class NewName(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class NewRole(BaseModel):
    role: Literal[Role.OWNER, Role.ADMIN, Role.MEMBER]
    """Making someone the owner hands the community over: the old owner becomes an admin."""


@router.patch("/communities/{slug}")
async def rename_community(body: NewName, membership: AdminMembership, db: Db) -> CommunityInfo:
    """Its address stays the same, so that links people have saved keep working."""
    community = membership.community
    community.name = body.name
    await db.commit()
    return CommunityInfo(
        slug=community.slug,
        name=community.name,
        role=membership.role,
        member_count=await member_count(db, community.id),
    )


async def _both(db: AsyncSession, mine: Membership, user_id: UUID) -> tuple[Membership, Membership]:
    """Mine and theirs, locked in the same order everywhere, so that two changes cannot cross."""
    rows = {
        membership.user_id: membership
        for membership in await db.scalars(
            select(Membership)
            .where(
                Membership.community_id == mine.community_id,
                Membership.user_id.in_([mine.user_id, user_id]),
            )
            .order_by(Membership.user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    if user_id not in rows or mine.user_id not in rows:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return rows[mine.user_id], rows[user_id]


def _must_outrank(mine: Membership, theirs: Membership) -> None:
    """Owners and admins can only change people below them, and nobody can change themselves."""
    if mine.user_id == theirs.user_id or _RANK[mine.role] <= _RANK[theirs.role]:
        raise ApiError(403, ErrorCode.FORBIDDEN)


@router.patch("/communities/{slug}/members/{user_id}")
async def change_role(user_id: UUID, body: NewRole, membership: AdminMembership, db: Db) -> Member:
    mine, theirs = await _both(db, membership, user_id)
    _must_outrank(mine, theirs)
    # Admins can make more admins, but only the owner can hand the community over.
    if body.role == Role.OWNER and mine.role != Role.OWNER:
        raise ApiError(403, ErrorCode.FORBIDDEN)
    if body.role == Role.OWNER:
        mine.role = Role.ADMIN
    theirs.role = body.role
    await db.commit()
    user = await db.get_one(User, user_id)
    return Member(id=user.id, name=user.name, role=theirs.role, joined_at=theirs.joined_at)


@router.delete("/communities/{slug}/members/{user_id}", status_code=204)
async def remove_member(user_id: UUID, membership: AdminMembership, db: Db) -> None:
    mine, theirs = await _both(db, membership, user_id)
    _must_outrank(mine, theirs)
    await db.delete(theirs)
    await after_leaving(db, theirs.community_id, user_id)
    await db.commit()


@router.post("/communities/{slug}/leave", status_code=204)
async def leave_community(membership: CurrentMembership, user: CurrentUser, db: Db) -> None:
    """The owner hands the community over first, unless nobody else is in it: then it goes."""
    mine = await db.scalar(
        select(Membership)
        .where(Membership.community_id == membership.community_id, Membership.user_id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if mine is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    if mine.role == Role.OWNER:
        if await member_count(db, mine.community_id) > 1:
            raise ApiError(409, ErrorCode.OWNER_MUST_HAND_OVER)
        await db.execute(delete(Community).where(Community.id == mine.community_id))
    else:
        await db.delete(mine)
        await after_leaving(db, mine.community_id, user.id)
    await db.commit()


async def after_leaving(db: AsyncSession, community_id: UUID, user_id: UUID) -> None:
    """Tidy up after someone is no longer in a community.

    Their things are no longer shared there, and their requests there close. Loans that were only
    asked for, and only possible because of this community, are cancelled. Loans that were
    agreed go on, so that things still find their way back.
    """
    await db.flush()
    own_item = select(Item.id).where(Item.owner_id == user_id).scalar_subquery()
    await db.execute(
        delete(Share).where(Share.community_id == community_id, Share.item_id.in_(own_item))
    )
    requests_here = select(ItemRequest.id).where(ItemRequest.community_id == community_id)
    await db.execute(
        update(ItemRequest)
        .where(
            ItemRequest.community_id == community_id,
            ItemRequest.author_id == user_id,
            ItemRequest.closed_at.is_(None),
        )
        .values(closed_at=func.now())
    )
    await db.execute(
        delete(Offer).where(
            Offer.request_id.in_(requests_here.scalar_subquery()), Offer.item_id.in_(own_item)
        )
    )
    await db.execute(
        delete(Notification).where(
            Notification.user_id == user_id,
            Notification.kind == NotificationKind.REQUEST_NEW,
            Notification.read_at.is_(None),
            Notification.request_id.in_(requests_here.scalar_subquery()),
        )
    )

    still_visible = exists().where(
        Share.item_id == Loan.item_id,
        Share.community_id == Membership.community_id,
        Membership.user_id == Loan.borrower_id,
    )
    stranded = await db.execute(
        select(Loan, Item.owner_id)
        .join(Item, Item.id == Loan.item_id)
        .where(
            Loan.status == LoanStatus.REQUESTED,
            or_(Loan.borrower_id == user_id, Item.owner_id == user_id),
            ~still_visible,
        )
        .with_for_update(of=Loan)
    )
    for loan, owner_id in stranded.all():
        loan.status, loan.finished_at = LoanStatus.CANCELLED, func.now()
        other = owner_id if loan.borrower_id == user_id else loan.borrower_id
        # The same words whether they left or were removed: others need not know which.
        about_loan(
            db,
            NotificationKind.LOAN_LEFT_COMMUNITY,
            loan,
            to=other,
            actor=user_id,
            community=community_id,
        )
