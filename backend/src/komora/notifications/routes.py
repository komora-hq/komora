"""What happened while someone was away, and which emails they want."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy import select

from komora.auth.sessions import CurrentUser
from komora.db import Db
from komora.errors import Problem
from komora.fields import Language
from komora.models import Notification
from komora.notifications import texts
from komora.notifications.notify import mark_read
from komora.notifications.notify import with_details

router = APIRouter(tags=["notifications"], responses={401: {"model": Problem}})

SHOWN = 50


class NotificationInfo(BaseModel):
    id: UUID
    title: str
    text: str
    link: str
    """A page of the web app."""
    created_at: datetime
    read: bool


class Notifications(BaseModel):
    unread: int
    latest: list[NotificationInfo]


class Seen(BaseModel):
    """Leave both empty to mark everything as read."""

    loan_id: UUID | None = None
    request_id: UUID | None = None


@router.get("/notifications")
async def list_notifications(user: CurrentUser, db: Db, lang: Language = "en") -> Notifications:
    unread = select(func.count()).where(
        Notification.user_id == user.id, Notification.read_at.is_(None)
    )
    latest = await db.scalars(
        select(Notification)
        .options(*with_details())
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(SHOWN)
    )
    return Notifications(
        unread=await db.scalar(unread) or 0,
        latest=[
            NotificationInfo(
                id=notification.id,
                title=texts.title(notification),
                text=texts.text(notification, lang),
                link=texts.link(notification),
                created_at=notification.created_at,
                read=notification.read_at is not None,
            )
            for notification in latest
        ],
    )


@router.post("/notifications/read", status_code=204)
async def mark_notifications_read(body: Seen, user: CurrentUser, db: Db) -> None:
    await mark_read(db, user, loan_id=body.loan_id, request_id=body.request_id)
    await db.commit()
