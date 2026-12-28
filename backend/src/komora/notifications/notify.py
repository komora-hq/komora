"""Telling people that something happened. The worker emails what they have not read soon after."""

from uuid import UUID

from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
from sqlalchemy.sql.base import ExecutableOption

from komora.models import ItemRequest
from komora.models import Loan
from komora.models import Membership
from komora.models import Notification
from komora.models import NotificationKind
from komora.models import User


def with_details() -> list[ExecutableOption]:
    """Everything that komora.notifications.texts needs."""
    return [
        joinedload(Notification.actor),
        joinedload(Notification.item),
        joinedload(Notification.loan).joinedload(Loan.item),
        joinedload(Notification.request).joinedload(ItemRequest.community),
        joinedload(Notification.community),
    ]


def about_loan(
    db: AsyncSession,
    kind: NotificationKind,
    loan: Loan,
    to: UUID,
    actor: UUID,
    community: UUID | None = None,
) -> None:
    db.add(
        Notification(user_id=to, kind=kind, loan_id=loan.id, actor_id=actor, community_id=community)
    )


async def about_new_request(db: AsyncSession, request: ItemRequest) -> None:
    """Ask everyone else in the community."""
    members = await db.scalars(
        select(Membership.user_id).where(
            Membership.community_id == request.community_id,
            Membership.user_id != request.author_id,
        )
    )
    db.add_all(
        Notification(
            user_id=member,
            kind=NotificationKind.REQUEST_NEW,
            request_id=request.id,
            actor_id=request.author_id,
        )
        for member in members
    )


def about_offer(
    db: AsyncSession, kind: NotificationKind, request: ItemRequest, item_id: UUID, actor: UUID
) -> None:
    db.add(
        Notification(
            user_id=request.author_id,
            kind=kind,
            request_id=request.id,
            item_id=item_id,
            actor_id=actor,
        )
    )


async def mark_read(
    db: AsyncSession, user: User, loan_id: UUID | None = None, request_id: UUID | None = None
) -> None:
    """Mark what the person has seen: one loan, one request, or everything."""
    change = update(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None)
    )
    if loan_id:
        change = change.where(Notification.loan_id == loan_id)
    if request_id:
        change = change.where(Notification.request_id == request_id)
    await db.execute(change.values(read_at=func.now()))
