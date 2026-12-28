"""The short form of an item, as it stands on a shelf."""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from komora.fields import PersonRef
from komora.fields import PhotoInfo
from komora.models import Item
from komora.models import Loan
from komora.models import LoanStatus
from komora.models import Photo
from komora.models import User


class ItemCard(BaseModel):
    id: UUID
    title: str
    category_id: str
    owner: PersonRef
    mine: bool
    photo: PhotoInfo | None
    taken: bool
    """Someone has it today."""
    back_on: date | None
    """The last day of that loan. Empty if it is free, or if it should have been back already."""


async def cards(
    db: AsyncSession, item_ids: Sequence[UUID], user: User, today: date
) -> list[ItemCard]:
    """Cards for these items, in the same order."""
    if not item_ids:
        return []
    items = await db.scalars(
        select(Item).options(joinedload(Item.owner)).where(Item.id.in_(item_ids))
    )
    first_photos = await db.scalars(
        select(Photo)
        .ext(distinct_on(Photo.item_id))
        .where(Photo.item_id.in_(item_ids))
        .order_by(Photo.item_id, Photo.position)
    )
    out_now = await db.execute(
        select(Loan.item_id, func.min(Loan.ends_on))
        .where(
            Loan.item_id.in_(item_ids),
            Loan.status == LoanStatus.ACCEPTED,
            Loan.starts_on <= today,
        )
        .group_by(Loan.item_id)
    )
    photos = {photo.item_id: photo for photo in first_photos}
    back_on = {item_id: last_day for item_id, last_day in out_now}
    found = {
        item.id: ItemCard(
            id=item.id,
            title=item.title,
            category_id=item.category_id,
            owner=PersonRef(id=item.owner.id, name=item.owner.name),
            mine=item.owner_id == user.id,
            photo=photo_info(photos[item.id]) if item.id in photos else None,
            taken=item.id in back_on,
            back_on=back_on[item.id] if back_on.get(item.id, date.min) >= today else None,
        )
        for item in items
    }
    return [found[item_id] for item_id in item_ids if item_id in found]


def photo_info(photo: Photo) -> PhotoInfo:
    return PhotoInfo(id=photo.id, width=photo.width, height=photo.height)
