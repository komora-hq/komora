"""Who may see an item."""

from uuid import UUID

from sqlalchemy import ColumnElement
from sqlalchemy import exists
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.models import Item
from komora.models import Loan
from komora.models import LoanStatus
from komora.models import Membership
from komora.models import Share
from komora.models import User

OPEN = (LoanStatus.REQUESTED, LoanStatus.ACCEPTED)
"""Loans that are not finished yet."""


def visible_to(user_id: UUID) -> ColumnElement[bool]:
    """Its owner, everyone in the communities it is shared in, and whoever is borrowing it."""
    shared = exists().where(
        Share.item_id == Item.id,
        Share.community_id == Membership.community_id,
        Membership.user_id == user_id,
    )
    borrowed = exists().where(
        Loan.item_id == Item.id, Loan.borrower_id == user_id, Loan.status.in_(OPEN)
    )
    return Item.deleted_at.is_(None) & or_(Item.owner_id == user_id, shared, borrowed)


async def visible_item(db: AsyncSession, item_id: UUID, user: User, lock: bool = False) -> Item:
    items = select(Item).options(joinedload(Item.owner))
    if lock:
        items = items.with_for_update(of=Item)
    item: Item | None = await db.scalar(items.where(Item.id == item_id, visible_to(user.id)))
    if item is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return item


async def own_item(db: AsyncSession, item_id: UUID, user: User) -> Item:
    """The item, locked until the change is saved."""
    item: Item | None = await db.scalar(
        select(Item)
        .where(Item.id == item_id, Item.owner_id == user.id, Item.deleted_at.is_(None))
        .with_for_update()
    )
    if item is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return item
