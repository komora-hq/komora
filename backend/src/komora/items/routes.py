"""Things people lend, and finding them."""

import asyncio
import logging
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from komora.ai import AI, AIAnswerUnusable, AIUnavailable
from komora.auth.sessions import CurrentUser
from komora.communities.routes import CurrentMembership
from komora.db import Db
from komora.errors import ApiError, ErrorCode, Problem
from komora.fields import CommunityRef, Language, Line, Paragraphs, PhotoInfo, Title, Today
from komora.items import search
from komora.items.access import own_item, visible_item
from komora.items.cards import ItemCard, cards, photo_info
from komora.items.photos import copy_for_ai, file_name, remove_files
from komora.models import (
    Category,
    Community,
    Item,
    ItemRequest,
    Loan,
    LoanStatus,
    Membership,
    NotificationKind,
    Offer,
    Photo,
    Share,
    User,
)
from komora.notifications.notify import about_loan
from komora.requests.offers import kept_offer, offer_item

log = logging.getLogger(__name__)
router = APIRouter(
    tags=["items"],
    responses={status: {"model": Problem} for status in (401, 404, 409)},
)

PAGE = 24
SIMILAR = 6
MAX_PHOTOS = 6

Question = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Categories = Annotated[list[str], Query(alias="category", max_length=50, default_factory=list)]
"""Only look in these. None means all of them."""


class CategoryInfo(BaseModel):
    id: str
    names: dict[str, str]
    """One name per language."""


class CategoryQuestion(BaseModel):
    title: Title
    description: Paragraphs = ""


class CategorySuggestion(BaseModel):
    category_id: str | None
    """Empty if there is no AI service, or if it could not decide."""


class PhotosQuestion(BaseModel):
    photos: Annotated[list[UUID], Field(min_length=1, max_length=MAX_PHOTOS)]
    title: Title | None = None
    """What the owner calls it, if they have typed that already."""
    language: Language


class ItemSuggestion(BaseModel):
    title: str
    description: str
    category_id: str


class CategoryCount(BaseModel):
    id: str
    count: int


class SearchResult(BaseModel):
    total: int
    """How many items match in the selected categories, or in all of them if none is selected."""
    categories: list[CategoryCount]
    """How many match in each category, whichever are selected. Empty categories are left out."""
    items: list[ItemCard]
    misspelt: bool
    """Nothing has exactly these words, so these are items with similar ones."""


class ItemFields(BaseModel):
    title: Title
    description: Paragraphs = ""
    other_names: Line = ""
    category_id: str
    communities: Annotated[list[str], Field(max_length=100)]
    """Addresses of the communities to share it in. Can be empty."""
    photos: Annotated[list[UUID], Field(max_length=MAX_PHOTOS)] = []
    """In the order to show them."""


class NewItem(ItemFields):
    answers_request: UUID | None = None


class Dates(BaseModel):
    starts_on: date
    ends_on: date


class Kept(BaseModel):
    """The item was added for someone who asked for it, so they can borrow it first."""

    until: date
    for_me: bool


class ItemDetail(ItemCard):
    description: str
    other_names: str
    """Only for its owner."""
    photos: list[PhotoInfo]
    communities: list[CommunityRef]
    """Where it is shared. Others only see the communities they are in too."""
    booked: list[Dates]
    kept: Kept | None


class MyItem(ItemCard):
    communities: list[CommunityRef]


@router.get("/categories")
async def list_categories(user: CurrentUser, db: Db) -> list[CategoryInfo]:
    categories = await db.scalars(select(Category).order_by(Category.position))
    return [CategoryInfo(id=category.id, names=category.names) for category in categories]


@router.post("/categories/suggestion")
async def suggest_category(
    request: Request, body: CategoryQuestion, user: CurrentUser, db: Db
) -> CategorySuggestion:
    ai: AI = request.app.state.ai
    if not ai.text_model:
        return CategorySuggestion(category_id=None)
    categories = (await db.scalars(select(Category).order_by(Category.position))).all()
    await db.commit()  # The answer takes a while, so let others use this connection.
    try:
        chosen = await ai.choose_category(body.title, body.description, categories)
    except (AIUnavailable, AIAnswerUnusable) as error:
        log.warning("No category suggestion: %s", error)
        chosen = None
    return CategorySuggestion(category_id=chosen)


@router.post("/items/suggestion")
async def suggest_item(
    request: Request, body: PhotosQuestion, user: CurrentUser, db: Db
) -> ItemSuggestion:
    """What the form for an item could say, judging by photos this person uploaded for it."""
    ai: AI = request.app.state.ai
    own = await db.scalars(
        select(Photo.id).where(Photo.id.in_(body.photos), Photo.owner_id == user.id)
    )
    if not ai.photo_model or set(own) != set(body.photos):
        raise ApiError(404, ErrorCode.NOT_FOUND)
    categories = (await db.scalars(select(Category).order_by(Category.position))).all()
    await db.commit()  # The answer takes a while, so let others use this connection.
    photos = []
    for photo_id in body.photos:
        file = await asyncio.to_thread(request.app.state.photos.read, file_name(photo_id, "large"))
        if file is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        photos.append(await asyncio.to_thread(copy_for_ai, file))
    try:
        seen = await ai.look(photos, body.title, body.language, categories)
    except (AIUnavailable, AIAnswerUnusable) as error:
        log.warning("No suggestion from photos: %s", error)
        raise ApiError(422, ErrorCode.PHOTOS_UNCLEAR) from error
    return ItemSuggestion(title=seen.name, description=seen.description, category_id=seen.category)


@router.get("/communities/{slug}/items")
async def search_items(
    membership: CurrentMembership,
    user: CurrentUser,
    db: Db,
    today: Today,
    categories: Categories,
    q: Question = "",
    offset: Annotated[int, Query(ge=0)] = 0,
) -> SearchResult:
    """Items that contain the words, with exact counts. Without words, the newest items."""
    found = await search.find(db, membership.community_id, q, categories, offset, PAGE)
    counts = found.counts
    return SearchResult(
        total=sum(count for id, count in counts.items() if not categories or id in categories),
        categories=[CategoryCount(id=id, count=counts[id]) for id in sorted(counts)],
        items=await cards(db, found.item_ids, user, today),
        misspelt=bool(found.counts and found.match and found.match.misspelt),
    )


@router.get("/communities/{slug}/items/similar")
async def search_similar_items(
    request: Request,
    membership: CurrentMembership,
    user: CurrentUser,
    db: Db,
    today: Today,
    categories: Categories,
    q: Annotated[Question, StringConstraints(min_length=2)],
) -> list[ItemCard]:
    """Items with a similar meaning, without those the other search finds.

    Always empty if there is no AI service.
    """
    ai: AI = request.app.state.ai
    if not ai.search_model:
        return []
    await db.commit()  # Let others use this connection while the AI service works.
    try:
        [vector] = await ai.question_vectors([q])
    except AIUnavailable as error:
        log.warning("No search by meaning: %s", error)
        return []
    item_ids = await search.find_similar(
        db,
        membership.community_id,
        q,
        vector,
        ai.search_model,
        request.app.state.settings.ai_search_cutoff,
        categories,
        SIMILAR,
    )
    return await cards(db, item_ids, user, today)


@router.get("/items")
async def list_my_items(user: CurrentUser, db: Db, today: Today) -> list[MyItem]:
    """Everything this person lends, newest first."""
    item_ids = (
        await db.scalars(
            select(Item.id)
            .where(Item.owner_id == user.id, Item.deleted_at.is_(None))
            .order_by(Item.id.desc())
        )
    ).all()
    rows = await db.execute(
        select(Share.item_id, Community.slug, Community.name)
        .join(Community, Community.id == Share.community_id)
        .where(Share.item_id.in_(item_ids))
        .order_by(func.lower(Community.name))
    )
    shared: dict[UUID, list[CommunityRef]] = {}
    for item_id, slug, name in rows:
        shared.setdefault(item_id, []).append(CommunityRef(slug=slug, name=name))
    return [
        MyItem(**card.model_dump(), communities=shared.get(card.id, []))
        for card in await cards(db, item_ids, user, today)
    ]


@router.post("/items", status_code=201)
async def create_item(
    request: Request, body: NewItem, user: CurrentUser, db: Db, today: Today
) -> ItemDetail:
    item = Item(owner_id=user.id, title=body.title)
    await _fill_in(db, item, body, user)
    if body.answers_request:
        await offer_item(db, body.answers_request, item, user, today)
    await db.commit()
    request.app.state.worker.wake()
    return await _detail(db, item, user, today)


@router.get("/items/{item_id}")
async def get_item(item_id: UUID, user: CurrentUser, db: Db, today: Today) -> ItemDetail:
    return await _detail(db, await visible_item(db, item_id, user), user, today)


@router.put("/items/{item_id}")
async def update_item(
    request: Request, item_id: UUID, body: ItemFields, user: CurrentUser, db: Db, today: Today
) -> ItemDetail:
    item = await own_item(db, item_id, user)
    removed = await _fill_in(db, item, body, user)
    await remove_files(request.app.state.photos, removed)
    await db.commit()
    request.app.state.worker.wake()
    return await _detail(db, item, user, today)


@router.delete("/items/{item_id}", status_code=204)
async def delete_item(request: Request, item_id: UUID, user: CurrentUser, db: Db) -> None:
    item = await own_item(db, item_id, user)
    loans = await db.scalars(
        select(Loan).where(
            Loan.item_id == item.id,
            Loan.status.in_([LoanStatus.ACCEPTED, LoanStatus.REQUESTED]),
        )
    )
    for loan in loans:
        if loan.status == LoanStatus.ACCEPTED:
            raise ApiError(409, ErrorCode.ON_LOAN)
        loan.status, loan.finished_at = LoanStatus.DECLINED, func.now()
        about_loan(db, NotificationKind.LOAN_DECLINED, loan, to=loan.borrower_id, actor=user.id)
    item.deleted_at = func.now()
    await db.execute(delete(Share).where(Share.item_id == item.id))
    await db.execute(delete(Offer).where(Offer.item_id == item.id))
    photo_ids = await db.scalars(delete(Photo).where(Photo.item_id == item.id).returning(Photo.id))
    await remove_files(request.app.state.photos, list(photo_ids))
    await db.commit()


async def _fill_in(db: AsyncSession, item: Item, body: ItemFields, user: User) -> list[UUID]:
    """Set everything the owner typed. Returns the photos that are no longer used."""
    if await db.get(Category, body.category_id) is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    texts = (body.title, body.description, body.other_names)
    if item.id is None or texts != (item.title, item.description, item.other_names):
        item.title, item.description, item.other_names = texts
        item.uses = item.meaning_model = None  # The worker reads the item again.
    item.category_id = body.category_id
    db.add(item)
    await db.flush()

    communities = await db.scalars(
        select(Community.id)
        .join(Membership, Membership.community_id == Community.id)
        .where(Membership.user_id == user.id, Community.slug.in_(body.communities))
    )
    community_ids = list(communities)
    if len(community_ids) != len(set(body.communities)):
        raise ApiError(404, ErrorCode.NOT_FOUND)
    await db.execute(
        delete(Share).where(Share.item_id == item.id, Share.community_id.not_in(community_ids))
    )
    elsewhere = select(ItemRequest.id).where(ItemRequest.community_id.not_in(community_ids))
    await db.execute(delete(Offer).where(Offer.item_id == item.id, Offer.request_id.in_(elsewhere)))
    if community_ids:
        await db.execute(
            insert(Share)
            .values([{"item_id": item.id, "community_id": id} for id in community_ids])
            .on_conflict_do_nothing()
        )

    removed = await db.scalars(
        delete(Photo)
        .where(Photo.item_id == item.id, Photo.id.not_in(body.photos))
        .returning(Photo.id)
    )
    removed_ids = list(removed)
    for position, photo_id in enumerate(body.photos):
        changed = await db.scalar(
            update(Photo)
            .where(
                Photo.id == photo_id,
                Photo.owner_id == user.id,
                Photo.item_id.is_(None) | (Photo.item_id == item.id),
            )
            .values(item_id=item.id, position=position)
            .returning(Photo.id)
        )
        if not changed:
            raise ApiError(404, ErrorCode.NOT_FOUND)
    return removed_ids


async def _detail(db: AsyncSession, item: Item, user: User, today: date) -> ItemDetail:
    [card] = await cards(db, [item.id], user, today)
    mine = item.owner_id == user.id
    photos = await db.scalars(
        select(Photo).where(Photo.item_id == item.id).order_by(Photo.position)
    )
    communities = await db.execute(
        select(Community.slug, Community.name)
        .join(Share, Share.community_id == Community.id)
        .join(Membership, Membership.community_id == Community.id)
        .where(Share.item_id == item.id, Membership.user_id == user.id)
        .order_by(func.lower(Community.name))
    )
    loans = await db.scalars(
        select(Loan)
        .where(Loan.item_id == item.id, Loan.status == LoanStatus.ACCEPTED)
        .order_by(Loan.starts_on)
    )
    kept = await kept_offer(db, item.id, today)
    return ItemDetail(
        **card.model_dump(),
        description=item.description,
        other_names=item.other_names if mine else "",
        photos=[photo_info(photo) for photo in photos],
        communities=[CommunityRef(slug=slug, name=name) for slug, name in communities],
        # Something that should have been back already is still out today.
        booked=[
            Dates(starts_on=loan.starts_on, ends_on=max(loan.ends_on, today)) for loan in loans
        ],
        kept=Kept(until=kept.kept_until, for_me=kept.request.author_id == user.id)
        if kept and kept.kept_until
        else None,
    )
