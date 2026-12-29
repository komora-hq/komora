"""Everything Komora keeps about someone, for them to download: their right of access."""

from datetime import UTC
from datetime import datetime
from typing import Any

from fastapi import APIRouter
from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from komora.auth.sessions import CurrentUser
from komora.db import Db
from komora.errors import Problem
from komora.models import Community
from komora.models import Identity
from komora.models import Invite
from komora.models import Item
from komora.models import ItemRequest
from komora.models import Loan
from komora.models import LoginSession
from komora.models import Membership
from komora.models import Notification
from komora.models import Photo
from komora.models import Share
from komora.models import Suggestion
from komora.models import User

router = APIRouter(tags=["auth"])


@router.get(
    "/me/data", responses={200: {"content": {"application/json": {}}}, 401: {"model": Problem}}
)
async def download_data(request: Request, user: CurrentUser, db: Db) -> JSONResponse:
    """A file with everything about this person, and what they added.

    Other people only appear by name, where this person sees them in Komora too.
    """
    site = request.app.state.live.settings.public_url
    data = {
        "exported_at": datetime.now(UTC).isoformat(),
        "site": site,
        "account": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "email_verified": user.email_verified,
            "language": user.language,
            "contacts": {"phone": user.phone, "telegram": user.telegram, "whatsapp": user.whatsapp},
            "emails": {"loans": user.email_loans, "requests": user.email_requests},
            "telegram": {
                "connected": user.telegram_chat is not None,
                "loans": user.telegram_loans,
                "requests": user.telegram_requests,
            },
            "on_leaderboard": user.on_leaderboard,
            "created_at": user.created_at,
        },
        "sign_ins": await _rows(
            db,
            select(Identity.issuer, Identity.subject, Identity.created_at).where(
                Identity.user_id == user.id
            ),
        ),
        "sessions": await _rows(
            db,
            select(LoginSession.provider, LoginSession.created_at, LoginSession.expires_at).where(
                LoginSession.user_id == user.id
            ),
        ),
        "communities": await _rows(
            db,
            select(Community.name, Community.slug, Membership.role, Membership.joined_at)
            .join(Membership)
            .where(Membership.user_id == user.id)
            .order_by(Membership.joined_at),
        ),
        "things": await _things(db, user, site),
        "photos_not_saved": [
            _photo(photo, site)
            for photo in await db.scalars(
                select(Photo).where(Photo.owner_id == user.id, Photo.item_id.is_(None))
            )
        ],
        "borrowed": await _loans(db, Loan.borrower_id == user.id, "owner", Item.owner_id),
        "lent": await _loans(db, Item.owner_id == user.id, "borrower", Loan.borrower_id),
        "requests": await _rows(
            db,
            select(
                Community.name.label("community"),
                ItemRequest.title,
                ItemRequest.details,
                ItemRequest.needed_until,
                ItemRequest.created_at,
                ItemRequest.closed_at,
            )
            .select_from(ItemRequest)
            .join(Community)
            .where(ItemRequest.author_id == user.id)
            .order_by(ItemRequest.created_at),
        ),
        "invites": await _rows(
            db,
            select(
                Community.name.label("community"),
                Invite.created_at,
                Invite.expires_at,
                Invite.revoked_at,
                Invite.joined_count,
            )
            .select_from(Invite)
            .join(Community)
            .where(Invite.created_by_id == user.id)
            .order_by(Invite.created_at),
        ),
        "ai_answers": await _rows(
            db,
            select(
                Suggestion.model,
                Suggestion.photos,
                Suggestion.title,
                Suggestion.description,
                Suggestion.category_id.label("category"),
                Suggestion.created_at,
                Suggestion.reported_at,
                Suggestion.wrong,
                Suggestion.comment,
            )
            .where(Suggestion.owner_id == user.id)
            .order_by(Suggestion.created_at),
        ),
        "notifications": await _rows(
            db,
            select(
                Notification.kind,
                Notification.created_at,
                Notification.read_at,
                Notification.emailed_at,
                Notification.telegrammed_at,
            )
            .where(Notification.user_id == user.id)
            .order_by(Notification.created_at),
        ),
    }
    return JSONResponse(
        jsonable_encoder(data),
        headers={"Content-Disposition": 'attachment; filename="komora-data.json"'},
    )


async def _rows(db: AsyncSession, query: Any) -> list[dict[str, Any]]:
    return [dict(row._mapping) for row in await db.execute(query)]


async def _things(db: AsyncSession, user: User, site: str) -> list[dict[str, Any]]:
    items = (
        await db.scalars(select(Item).where(Item.owner_id == user.id).order_by(Item.created_at))
    ).all()
    shares = await db.execute(
        select(Share.item_id, Community.slug)
        .join(Community)
        .where(Share.item_id.in_([item.id for item in items]))
    )
    shared_in: dict[Any, list[str]] = {}
    for item_id, slug in shares:
        shared_in.setdefault(item_id, []).append(slug)
    photos = await db.scalars(
        select(Photo)
        .where(Photo.owner_id == user.id, Photo.item_id.is_not(None))
        .order_by(Photo.position)
    )
    photos_of: dict[Any, list[dict[str, Any]]] = {}
    for photo in photos:
        photos_of.setdefault(photo.item_id, []).append(_photo(photo, site))
    return [
        {
            "id": item.id,
            "title": item.title,
            "description": item.description,
            "other_names": item.other_names,
            "category": item.category_id,
            "created_at": item.created_at,
            "deleted_at": item.deleted_at,
            "shared_in": shared_in.get(item.id, []),
            "photos": photos_of.get(item.id, []),
        }
        for item in items
    ]


def _photo(photo: Photo, site: str) -> dict[str, Any]:
    """Only an address: the file opens there while its owner is signed in."""
    return {
        "address": f"{site}/api/photos/{photo.id}/large",
        "width": photo.width,
        "height": photo.height,
        "created_at": photo.created_at,
    }


async def _loans(db: AsyncSession, whose: Any, other: str, other_id: Any) -> list[dict[str, Any]]:
    person = aliased(User)
    return await _rows(
        db,
        select(
            Item.title.label("thing"),
            person.name.label(other),
            Loan.starts_on,
            Loan.ends_on,
            Loan.status,
            Loan.note,
            Loan.created_at,
            Loan.finished_at,
        )
        .select_from(Loan)
        .join(Item, Item.id == Loan.item_id)
        .join(person, person.id == other_id)
        .where(whose)
        .order_by(Loan.created_at),
    )
