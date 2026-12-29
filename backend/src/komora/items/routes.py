"""Things people lend, and finding them."""

import logging
from collections.abc import Sequence
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from fastapi import Query
from fastapi import Request
from pydantic import BaseModel
from pydantic import Field
from pydantic import StringConstraints
from sqlalchemy import delete
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from komora.ai import AI
from komora.ai import AIAnswerUnusable
from komora.ai import AIUnavailable
from komora.auth.sessions import CurrentUser
from komora.communities.routes import CurrentMembership
from komora.contacts import contacts_of
from komora.contacts import must_be_reachable
from komora.db import Db
from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.errors import Problem
from komora.fields import CommunityRef
from komora.fields import Contacts
from komora.fields import Line
from komora.fields import Paragraphs
from komora.fields import PhotoInfo
from komora.fields import Title
from komora.fields import Today
from komora.items import search
from komora.items.access import own_item
from komora.items.access import visible_item
from komora.items.cards import ItemCard
from komora.items.cards import cards
from komora.items.cards import photo_info
from komora.items.photos import keep_files
from komora.items.photos import remove_files
from komora.items.suggestions import ItemSuggestion
from komora.items.suggestions import suggestion_info
from komora.limits import MAX_PHOTOS
from komora.limits import limits_of
from komora.limits import must_be_under
from komora.models import Category
from komora.models import CategoryKind
from komora.models import Community
from komora.models import Item
from komora.models import ItemRequest
from komora.models import Loan
from komora.models import LoanStatus
from komora.models import Membership
from komora.models import NotificationKind
from komora.models import Offer
from komora.models import Photo
from komora.models import Share
from komora.models import Suggestion
from komora.models import User
from komora.notifications.notify import about_loan
from komora.requests.offers import kept_offer
from komora.requests.offers import offer_item

log = logging.getLogger(__name__)
router = APIRouter(
    tags=["items"],
    responses={status: {"model": Problem} for status in (401, 404, 409)},
)

PAGE = 24
SIMILAR = 6

Question = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Categories = Annotated[list[str], Query(alias="category", max_length=50, default_factory=list)]
"""Only look in these. None means all of them."""


class CategoryInfo(BaseModel):
    id: str
    names: dict[str, str]
    """One name per language."""
    kind: CategoryKind


class CategoryQuestion(BaseModel):
    title: Title
    description: Paragraphs = ""


class CategorySuggestion(BaseModel):
    category_id: str | None
    """Empty if there is no AI service, or if it could not decide."""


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
    suggestion_id: UUID | None = None
    """What the AI service wrote for this form, if its owner asked for that."""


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
    suggestion: ItemSuggestion | None
    """What the AI service wrote from the photos. Only for its owner."""
    contacts: Contacts
    """How to get in touch with its owner."""


class MyItem(ItemCard):
    communities: list[CommunityRef]


@router.get("/categories")
async def list_categories(user: CurrentUser, db: Db) -> list[CategoryInfo]:
    categories = await db.scalars(select(Category).order_by(Category.position))
    return [
        CategoryInfo(id=category.id, names=category.names, kind=category.kind)
        for category in categories
    ]


@router.post("/categories/suggestion")
async def suggest_category(
    request: Request, body: CategoryQuestion, user: CurrentUser, db: Db
) -> CategorySuggestion:
    ai: AI = request.app.state.live.ai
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
    ai: AI = request.app.state.live.ai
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
        request.app.state.live.settings.ai_search_cutoff,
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
    must_be_reachable(user)
    limits = await limits_of(db, user.id, request.app.state.live.settings)
    own = select(func.count()).where(Item.owner_id == user.id, Item.deleted_at.is_(None))
    must_be_under(await db.scalar(own) or 0, limits.items, ErrorCode.ITEM_LIMIT)
    item = Item(owner_id=user.id, title=body.title)
    await _fill_in(db, item, body, user, limits.photos_per_item)
    if body.answers_request:
        await offer_item(db, body.answers_request, item, user, today)
    await keep_files(request.app.state.photos, body.photos)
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
    limits = await limits_of(db, user.id, request.app.state.live.settings)
    added, removed = await _fill_in(db, item, body, user, limits.photos_per_item)
    await keep_files(request.app.state.photos, added)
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


async def _fill_in(
    db: AsyncSession, item: Item, body: ItemFields, user: User, most_photos: int
) -> tuple[Sequence[UUID], Sequence[UUID]]:
    """Set everything the owner typed. Returns the photos that are new, and those that are gone.

    A thing keeps the photos it had before a smaller plan, but cannot get more of them.
    """
    if await db.get(Category, body.category_id) is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    if len(body.photos) > most_photos:
        had = 0
        if item.id is not None:
            had = await db.scalar(select(func.count()).where(Photo.item_id == item.id)) or 0
        if len(body.photos) > had:
            raise ApiError(409, ErrorCode.PHOTO_LIMIT, most_photos)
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
    removed_ids = removed.all()
    added = await db.scalars(
        select(Photo.id).where(Photo.id.in_(body.photos), Photo.item_id.is_(None))
    )
    added_ids = added.all()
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
    if body.suggestion_id:
        await db.execute(
            update(Suggestion)
            .where(
                Suggestion.id == body.suggestion_id,
                Suggestion.owner_id == user.id,
                Suggestion.item_id.is_(None),
            )
            .values(item_id=item.id)
        )
    return added_ids, removed_ids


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
    suggestion = await db.scalar(
        select(Suggestion)
        .where(Suggestion.item_id == item.id)
        .order_by(Suggestion.id.desc())
        .limit(1)
    )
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
        suggestion=suggestion_info(suggestion) if suggestion and mine else None,
        contacts=contacts_of(await db.get_one(User, item.owner_id)),
    )
