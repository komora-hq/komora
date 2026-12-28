"""Answering a request with an item, and keeping that item for the person who asked."""

from datetime import date
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager

from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.models import Item
from komora.models import ItemRequest
from komora.models import Membership
from komora.models import NotificationKind
from komora.models import Offer
from komora.models import Share
from komora.models import User
from komora.notifications.notify import about_offer

KEPT_DAYS = 2


async def visible_request(db: AsyncSession, request_id: UUID, user: User) -> ItemRequest:
    request: ItemRequest | None = await db.scalar(
        select(ItemRequest)
        .join(Membership, Membership.community_id == ItemRequest.community_id)
        .where(ItemRequest.id == request_id, Membership.user_id == user.id)
    )
    if request is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return request


async def offer_item(
    db: AsyncSession, request_id: UUID, item: Item, owner: User, today: date
) -> None:
    """Share the item where it is needed, tell the person who asked, and give them first go."""
    request = await visible_request(db, request_id, owner)
    if request.author_id == owner.id:
        raise ApiError(403, ErrorCode.FORBIDDEN)
    await db.execute(
        insert(Share)
        .values(item_id=item.id, community_id=request.community_id)
        .on_conflict_do_nothing()
    )
    offer = {"by_owner": True, "kept_until": today + timedelta(days=KEPT_DAYS)}
    is_new = await db.scalar(
        insert(Offer)
        .values(request_id=request.id, item_id=item.id, **offer)
        .on_conflict_do_update(
            index_elements=[Offer.request_id, Offer.item_id],
            set_=offer,
            where=Offer.by_owner.is_(False),  # Komora had noticed it before its owner said so.
        )
        .returning(Offer.item_id)
    )
    if is_new:
        about_offer(db, NotificationKind.REQUEST_OFFERED, request, item.id, actor=owner.id)


async def kept_offer(db: AsyncSession, item_id: UUID, today: date) -> Offer | None:
    """The offer that keeps this item for someone right now, if there is one."""
    offer: Offer | None = await db.scalar(
        select(Offer)
        .join(Offer.request)
        .options(contains_eager(Offer.request))
        .where(Offer.item_id == item_id, Offer.kept_until >= today, ItemRequest.closed_at.is_(None))
        .order_by(Offer.created_at)
        .limit(1)
    )
    return offer
