"""Asking a community for something nobody has added yet."""

from collections.abc import Sequence
from datetime import date
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from fastapi import Request
from pydantic import BaseModel
from sqlalchemy import ColumnElement
from sqlalchemy import func
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from komora.auth.sessions import CurrentUser
from komora.communities.routes import CurrentMembership
from komora.db import Db
from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.errors import Problem
from komora.fields import CommunityRef
from komora.fields import Paragraphs
from komora.fields import PersonRef
from komora.fields import Title
from komora.fields import Today
from komora.items.access import own_item
from komora.items.access import visible_to
from komora.items.cards import ItemCard
from komora.items.cards import cards
from komora.limits import limits_of
from komora.limits import must_be_under
from komora.models import Item
from komora.models import ItemRequest
from komora.models import Membership
from komora.models import Offer
from komora.models import Role
from komora.models import User
from komora.notifications.notify import about_new_request
from komora.requests.offers import offer_item
from komora.requests.offers import visible_request

router = APIRouter(
    tags=["requests"],
    responses={status: {"model": Problem} for status in (401, 403, 404, 409)},
)


class NewRequest(BaseModel):
    title: Title
    """What is needed. Short, because items are compared with it."""
    details: Paragraphs = ""
    needed_until: date | None = None
    """After this day the request closes by itself."""


class RequestInfo(BaseModel):
    id: UUID
    community: CommunityRef
    title: str
    details: str
    author: PersonRef
    mine: bool
    needed_until: date | None
    created_at: datetime
    open: bool
    offers: int


class OfferInfo(BaseModel):
    item: ItemCard
    by_owner: bool
    """The owner offered it. Otherwise Komora noticed that it might fit."""
    kept_until: date | None
    """Through this day, only the person who made the request can ask to borrow it."""


class RequestDetail(RequestInfo):
    can_close: bool
    items: list[OfferInfo]


class ExistingItem(BaseModel):
    item_id: UUID


def is_open(today: date) -> ColumnElement[bool]:
    return ItemRequest.closed_at.is_(None) & or_(
        ItemRequest.needed_until.is_(None), ItemRequest.needed_until >= today
    )


async def _info(
    db: AsyncSession, requests: Sequence[ItemRequest], user: User, today: date
) -> list[RequestInfo]:
    counts = await db.execute(
        select(Offer.request_id, func.count())
        .join(Item, Item.id == Offer.item_id)
        .where(Offer.request_id.in_([r.id for r in requests]), visible_to(user.id))
        .group_by(Offer.request_id)
    )
    offers = {request_id: count for request_id, count in counts}
    return [
        RequestInfo(
            id=request.id,
            community=CommunityRef(slug=request.community.slug, name=request.community.name),
            title=request.title,
            details=request.details,
            author=PersonRef(id=request.author.id, name=request.author.name),
            mine=request.author_id == user.id,
            needed_until=request.needed_until,
            created_at=request.created_at,
            open=request.closed_at is None
            and (request.needed_until is None or request.needed_until >= today),
            offers=offers.get(request.id, 0),
        )
        for request in requests
    ]


async def _detail(db: AsyncSession, request_id: UUID, user: User, today: date) -> RequestDetail:
    request = await visible_request(db, request_id, user)
    await db.refresh(request, ["author", "community"])
    [info] = await _info(db, [request], user, today)
    offers = (
        await db.scalars(
            select(Offer)
            .join(Item, Item.id == Offer.item_id)
            .where(Offer.request_id == request.id, visible_to(user.id))
            .order_by(Offer.by_owner.desc(), Offer.created_at)
        )
    ).all()
    items = await cards(db, [offer.item_id for offer in offers], user, today)
    return RequestDetail(
        **info.model_dump(),
        can_close=info.open and await _can_close(db, request, user),
        items=[
            OfferInfo(
                item=item,
                by_owner=offer.by_owner,
                kept_until=offer.kept_until
                if offer.kept_until and offer.kept_until >= today
                else None,
            )
            for offer, item in zip(offers, items, strict=True)
        ],
    )


async def _can_close(db: AsyncSession, request: ItemRequest, user: User) -> bool:
    """Whoever asked, and the people who look after the community."""
    if request.author_id == user.id:
        return True
    membership = await db.get(Membership, (request.community_id, user.id))
    return membership is not None and membership.role in (Role.OWNER, Role.ADMIN)


@router.get("/communities/{slug}/requests")
async def list_requests(
    membership: CurrentMembership, user: CurrentUser, db: Db, today: Today
) -> list[RequestInfo]:
    """What people are looking for right now, newest first."""
    requests = await db.scalars(
        select(ItemRequest)
        .options(joinedload(ItemRequest.author), joinedload(ItemRequest.community))
        .where(ItemRequest.community_id == membership.community_id, is_open(today))
        .order_by(ItemRequest.id.desc())
    )
    return await _info(db, requests.all(), user, today)


@router.post("/communities/{slug}/requests", status_code=201)
async def create_request(
    request: Request,
    body: NewRequest,
    membership: CurrentMembership,
    user: CurrentUser,
    db: Db,
    today: Today,
) -> RequestDetail:
    limits = await limits_of(db, user.id, request.app.state.live.settings)
    mine = select(func.count()).where(ItemRequest.author_id == user.id, is_open(today))
    must_be_under(await db.scalar(mine) or 0, limits.open_requests, ErrorCode.REQUEST_LIMIT)
    asked = ItemRequest(
        community_id=membership.community_id, author_id=user.id, **body.model_dump()
    )
    db.add(asked)
    await db.flush()
    await about_new_request(db, asked)
    await db.commit()
    return await _detail(db, asked.id, user, today)


@router.get("/requests/{request_id}")
async def get_request(request_id: UUID, user: CurrentUser, db: Db, today: Today) -> RequestDetail:
    return await _detail(db, request_id, user, today)


@router.post("/requests/{request_id}/close")
async def close_request(request_id: UUID, user: CurrentUser, db: Db, today: Today) -> RequestDetail:
    request = await visible_request(db, request_id, user)
    if not await _can_close(db, request, user):
        raise ApiError(403, ErrorCode.FORBIDDEN)
    request.closed_at = request.closed_at or func.now()
    await db.commit()
    return await _detail(db, request_id, user, today)


@router.post("/requests/{request_id}/offers", status_code=201)
async def offer_existing_item(
    request_id: UUID, body: ExistingItem, user: CurrentUser, db: Db, today: Today
) -> RequestDetail:
    """Answer with something this person already has in Komora. It is shared there from now on."""
    await offer_item(db, request_id, await own_item(db, body.item_id, user), user, today)
    await db.commit()
    return await _detail(db, request_id, user, today)
