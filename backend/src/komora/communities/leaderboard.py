"""Who in a community lends the most: how often their things came back from someone there."""

from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.orm import aliased

from komora.auth.sessions import CurrentUser
from komora.communities.routes import CurrentMembership
from komora.db import Db
from komora.errors import Problem
from komora.models import Item
from komora.models import Loan
from komora.models import LoanStatus
from komora.models import Membership
from komora.models import User

router = APIRouter(
    tags=["communities"],
    responses={status: {"model": Problem} for status in (401, 404)},
)

PLACES = 10


class Place(BaseModel):
    id: UUID
    name: str
    lent: int
    """How many loans to others in the community ended with the thing coming back."""


class Leaderboard(BaseModel):
    places: list[Place]
    """The ten who lent the most, most first. Those who opted out are left out."""
    mine: int
    """How often this person lent, whether or not they are on the board."""
    shown: bool
    """Whether this person lets others see them on it."""


@router.get("/communities/{slug}/leaderboard")
async def get_leaderboard(membership: CurrentMembership, user: CurrentUser, db: Db) -> Leaderboard:
    lender = aliased(Membership)
    borrower = aliased(Membership)
    lent = func.count(Loan.id).label("lent")
    counts = (
        select(Item.owner_id, lent)
        .join(Loan, Loan.item_id == Item.id)
        .join(
            lender,
            (lender.user_id == Item.owner_id) & (lender.community_id == membership.community_id),
        )
        .join(
            borrower,
            (borrower.user_id == Loan.borrower_id)
            & (borrower.community_id == membership.community_id),
        )
        .where(Loan.status == LoanStatus.RETURNED)
        .group_by(Item.owner_id)
        .subquery()
    )
    rows = await db.execute(
        select(User.id, User.name, counts.c.lent)
        .join(counts, counts.c.owner_id == User.id)
        .where(User.on_leaderboard)
        .order_by(counts.c.lent.desc(), func.lower(User.name), User.id)
        .limit(PLACES)
    )
    mine = await db.scalar(select(counts.c.lent).where(counts.c.owner_id == user.id))
    return Leaderboard(
        places=[Place(id=id, name=name, lent=count) for id, name, count in rows],
        mine=mine or 0,
        shown=user.on_leaderboard,
    )
