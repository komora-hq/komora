"""Finding items in a community: first by their words, then by what they mean."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from pgvector import HalfVector
from sqlalchemy import ColumnElement
from sqlalchemy import Select
from sqlalchemy import cast
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import REGCONFIG
from sqlalchemy.ext.asyncio import AsyncSession

from komora.models import Item
from komora.models import Share

_APOSTROPHES = str.maketrans("'’`", "ʼʼʼ")
"""The same change as in Item.words."""
ALIKE = 0.4
"""How much, from 0 to 1, misspelt words and part of a title must look like each other."""


@dataclass(frozen=True)
class Match:
    """How to find the items that a search is about."""

    condition: ColumnElement[bool]
    order: ColumnElement[float] | None
    misspelt: bool = False


@dataclass(frozen=True)
class Found:
    match: Match | None
    counts: dict[str, int]
    """How many items match in each category, whatever categories are selected."""
    item_ids: Sequence[UUID]


def by_words(question: str) -> Match | None:
    """Items with every word in any of its forms, or with every word as it is being typed."""
    question = question.translate(_APOSTROPHES)
    typed = re.findall(r"\w+", question)
    if not typed:
        return None
    beginnings = " & ".join(f"'{word}'" for word in typed) + ":*"
    any_form = func.websearch_to_tsquery(cast("ukrainian", REGCONFIG), question)
    so_far = func.to_tsquery(cast("simple", REGCONFIG), beginnings)
    query = any_form.op("||")(so_far)
    return Match(Item.words.bool_op("@@")(query), func.ts_rank(Item.words, query))


def by_spelling(question: str) -> Match:
    """Items whose names look like this."""
    names = Item.title + " " + Item.other_names
    likeness = func.word_similarity(question, names)
    return Match(likeness >= ALIKE, likeness, misspelt=True)


async def find(
    db: AsyncSession,
    community_id: UUID,
    question: str,
    categories: Sequence[str],
    offset: int,
    limit: int,
) -> Found:
    match = by_words(question)
    counts = await _count(db, community_id, match)
    if match and not counts:
        match = by_spelling(question)
        counts = await _count(db, community_id, match)

    page = _items_in(community_id, match).with_only_columns(Item.id)
    if categories:
        page = page.where(Item.category_id.in_(categories))
    if match and match.order is not None:
        page = page.order_by(match.order.desc())
    page = page.order_by(Share.shared_at.desc(), Item.id.desc())
    item_ids = (await db.scalars(page.offset(offset).limit(limit))).all()
    return Found(match, counts, item_ids)


def _items_in(community_id: UUID, match: Match | None) -> Select[Item]:
    items = (
        select(Item)
        .join(Share, Share.item_id == Item.id)
        .where(Share.community_id == community_id, Item.deleted_at.is_(None))
    )
    return items.where(match.condition) if match else items


async def _count(db: AsyncSession, community_id: UUID, match: Match | None) -> dict[str, int]:
    rows = await db.execute(
        _items_in(community_id, match)
        .with_only_columns(Item.category_id, func.count())
        .group_by(Item.category_id)
    )
    return {category: count for category, count in rows}


def closeness(vector: Sequence[float]) -> ColumnElement[float]:
    """From 1 for the same meaning to 0 for none in common."""
    distance: ColumnElement[float] = Item.meaning.cosine_distance(HalfVector(vector))
    return 1 - distance


async def find_similar(
    db: AsyncSession,
    community_id: UUID,
    question: str,
    vector: Sequence[float],
    model: str,
    cutoff: float,
    categories: Sequence[str],
    limit: int,
) -> Sequence[UUID]:
    """Items close in meaning, without the ones that `find` returns for the same search."""
    found = (await find(db, community_id, question, [], 0, 1)).match
    items = (
        _items_in(community_id, None)
        .with_only_columns(Item.id)
        # Vectors from different models cannot be compared.
        .where(Item.meaning_model == model, closeness(vector) >= cutoff)
    )
    if found:
        items = items.where(~found.condition)
    if categories:
        items = items.where(Item.category_id.in_(categories))
    return (await db.scalars(items.order_by(closeness(vector).desc()).limit(limit))).all()
