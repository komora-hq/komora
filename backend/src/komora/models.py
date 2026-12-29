"""Database tables."""

from datetime import date
from datetime import datetime
from enum import StrEnum
from typing import Any
from typing import ClassVar
from uuid import UUID
from uuid import uuid7

from pgvector import HalfVector
from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import ARRAY
from sqlalchemy import BigInteger
from sqlalchemy import CheckConstraint
from sqlalchemy import Computed
from sqlalchemy import DateTime
from sqlalchemy import Enum
from sqlalchemy import ForeignKey
from sqlalchemy import Index
from sqlalchemy import MetaData
from sqlalchemy import String
from sqlalchemy import UniqueConstraint
from sqlalchemy import Uuid
from sqlalchemy import func
from sqlalchemy import text
from sqlalchemy import true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column
from sqlalchemy.orm import relationship


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map: ClassVar = {datetime: DateTime(timezone=True)}


def _enum(kind: type[StrEnum], name: str) -> Enum:
    """Stored as text with a check, so that adding a value later is a small change."""
    return Enum(
        kind,
        name=name,
        native_enum=False,
        create_constraint=True,
        values_callable=lambda members: [member.value for member in members],
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        # Two people can claim the same address, but only one can have proved it is theirs.
        Index("uq_users_verified_email", "email", unique=True, postgresql_where="email_verified"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    name: Mapped[str]
    email: Mapped[str | None]
    email_verified: Mapped[bool] = mapped_column(default=False)
    """True only if a provider we trust has checked the address."""
    can_email: Mapped[bool] = mapped_column(server_default=text("false"), default=False)
    """The provider says the address is theirs, so writing to it will not bother a stranger."""
    language: Mapped[str] = mapped_column(server_default="en", default="en")
    """For emails. The web app follows each browser."""
    email_loans: Mapped[bool] = mapped_column(server_default=true(), default=True)
    email_requests: Mapped[bool] = mapped_column(server_default=true(), default=True)
    telegram_chat: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    """Their chat with the bot, once they have connected it."""
    telegram_code: Mapped[str | None] = mapped_column(unique=True)
    """In the link that connects their Telegram. It works once, for an hour."""
    telegram_code_expires_at: Mapped[datetime | None]
    telegram_loans: Mapped[bool] = mapped_column(server_default=true(), default=True)
    telegram_requests: Mapped[bool] = mapped_column(server_default=true(), default=True)
    ai_blocked: Mapped[bool] = mapped_column(server_default=text("false"), default=False)
    """An admin stopped them from asking the AI about photos, such as for using it too much."""
    on_leaderboard: Mapped[bool] = mapped_column(server_default=true(), default=True)
    """Others see how often they lent something. They can opt out."""
    phone: Mapped[str] = mapped_column(server_default="", default="")
    telegram: Mapped[str] = mapped_column(server_default="", default="")
    """A username, without the @."""
    whatsapp: Mapped[str] = mapped_column(server_default="", default="")
    """How others reach them. One is needed before they lend or borrow, because there is no chat."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Identity(Base):
    """Someone's account at an identity provider. One person can have several."""

    __tablename__ = "identities"
    __table_args__ = (UniqueConstraint("issuer", "subject"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    issuer: Mapped[str]
    subject: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped[User] = relationship()


class LoginSession(Base):
    __tablename__ = "login_sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    """Only the hash is stored, so a leaked database cannot be used to sign in."""
    provider: Mapped[str]
    id_token: Mapped[str]
    """Sent back to the provider on sign-out, so it can end its own session too."""
    provider_session: Mapped[str | None] = mapped_column(index=True)
    """The provider's own session ("sid"), which it names when it signs someone out of it."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(index=True)

    user: Mapped[User] = relationship()


class SavedSettings(Base):
    """Settings that an admin changed on screen. They win over the environment's."""

    __tablename__ = "saved_settings"

    group: Mapped[str] = mapped_column(primary_key=True)
    """Such as "ai" or "email"."""
    values: Mapped[dict[str, Any]] = mapped_column(JSONB)
    """Passwords and keys in it are encrypted with the secret key."""
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    changed_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    changed_by: Mapped[User | None] = relationship()


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"


class Plan(StrEnum):
    """How much a community and its people can do. Komora/limits.py says what each allows."""

    FREE = "free"
    PLUS = "plus"
    UNLIMITED = "unlimited"
    """For a Komora that is not hosted for others: nothing is limited."""


class Community(Base):
    __tablename__ = "communities"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    slug: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    plan: Mapped[Plan] = mapped_column(
        _enum(Plan, "plan"), server_default="unlimited", default=Plan.UNLIMITED
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Membership(Base):
    __tablename__ = "memberships"

    community_id: Mapped[UUID] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[Role] = mapped_column(
        Enum(
            Role,
            name="role",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda roles: [role.value for role in roles],
        )
    )
    joined_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped[User] = relationship()
    community: Mapped[Community] = relationship()


class Invite(Base):
    """A link that lets anyone who has it join a community."""

    __tablename__ = "invites"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    community_id: Mapped[UUID] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), index=True
    )
    token: Mapped[str] = mapped_column(unique=True)
    created_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]
    joined_count: Mapped[int] = mapped_column(server_default=text("0"), default=0)

    community: Mapped[Community] = relationship()


class CategoryKind(StrEnum):
    THING = "thing"
    """Lent for some days, and then given back."""
    HELP = "help"
    """Skills, advice and recommendations. Nothing to book: people get in touch."""


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[str] = mapped_column(primary_key=True)
    names: Mapped[dict[str, str]] = mapped_column(JSONB)
    """One name per language."""
    examples: Mapped[str]
    """Helps the AI service choose. People do not see it."""
    position: Mapped[int]
    kind: Mapped[CategoryKind] = mapped_column(
        _enum(CategoryKind, "category_kind"), server_default="thing", default=CategoryKind.THING
    )


# PostgreSQL knows ʼ as a letter, but splits words at the other apostrophes people type.
_WORDS = """
    setweight(to_tsvector('ukrainian', translate(title, '''’`', 'ʼʼʼ')), 'A')
    || setweight(to_tsvector('simple', translate(title, '''’`', 'ʼʼʼ')), 'A')
    || setweight(to_tsvector('ukrainian', translate(other_names, '''’`', 'ʼʼʼ')), 'B')
    || setweight(to_tsvector('simple', translate(other_names, '''’`', 'ʼʼʼ')), 'B')
    || setweight(to_tsvector('ukrainian', translate(description, '''’`', 'ʼʼʼ')), 'C')
"""


class Item(Base):
    """A thing that someone lends. It belongs to a person, not to a community."""

    __tablename__ = "items"
    __table_args__ = (Index("ix_items_words", "words", postgresql_using="gin"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"))
    title: Mapped[str]
    description: Mapped[str] = mapped_column(server_default="", default="")
    other_names: Mapped[str] = mapped_column(server_default="", default="")
    """What else people call it. The AI service fills this in when the owner leaves it empty."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    deleted_at: Mapped[datetime | None]
    """Set instead of deleting the row, because past loans still need the title."""

    words: Mapped[Any] = mapped_column(TSVECTOR, Computed(_WORDS, persisted=True), deferred=True)
    uses: Mapped[str | None] = mapped_column(deferred=True)
    """What people need it for, written by the AI service. Empty until it has been asked."""
    meaning: Mapped[HalfVector | None] = mapped_column(HALFVEC(), deferred=True)
    """The search model's vector. The column has no fixed size, so that the model can change."""
    meaning_model: Mapped[str | None] = mapped_column(deferred=True)

    owner: Mapped[User] = relationship()
    photos: Mapped[list[Photo]] = relationship(order_by="Photo.position", viewonly=True)


class Share(Base):
    """An item that is offered in a community. Its owner can share it in several."""

    __tablename__ = "shares"

    item_id: Mapped[UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
    )
    community_id: Mapped[UUID] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    shared_at: Mapped[datetime] = mapped_column(server_default=func.now())
    compared_at: Mapped[datetime | None]
    """When it was compared with the community's open requests. Empty means it still has to be."""

    community: Mapped[Community] = relationship()


class Photo(Base):
    """The files are kept in the photo folder, named after the id."""

    __tablename__ = "photos"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    """Empty while someone is still filling in the form."""
    position: Mapped[int] = mapped_column(server_default=text("0"), default=0)
    width: Mapped[int]
    height: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Suggestion(Base):
    """What the AI service wrote about someone's photos. Kept, so that they can report mistakes."""

    __tablename__ = "suggestions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    """Empty while someone is still filling in the form."""
    model: Mapped[str]
    photos: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid))
    """What it looked at. Some may have been removed since."""
    title: Mapped[str]
    description: Mapped[str]
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    reported_at: Mapped[datetime | None]
    wrong: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}", default=list)
    """Which of title, description and category_id are wrong, says its owner."""
    comment: Mapped[str] = mapped_column(server_default="", default="")


class LoanStatus(StrEnum):
    REQUESTED = "requested"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    CANCELLED = "cancelled"
    RETURNED = "returned"
    EXPIRED = "expired"
    """Nobody answered before the last day was over."""


def _days() -> Any:
    return func.daterange(text("starts_on"), text("ends_on"), text("'[]'"))


class Loan(Base):
    __tablename__ = "loans"
    __table_args__ = (
        CheckConstraint("starts_on <= ends_on", name="dates"),
        # The database itself makes sure that an item is never lent to two people at once.
        ExcludeConstraint(
            ("item_id", "="),
            (_days(), "&&"),
            name="ex_loans_booked_twice",
            where=text("status = 'accepted'"),
        ),
        # Pressing the button twice must not ask twice.
        ExcludeConstraint(
            ("item_id", "="),
            ("borrower_id", "="),
            (_days(), "&&"),
            name="ex_loans_asked_twice",
            where=text("status IN ('requested', 'accepted')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    borrower_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    """The last day of the loan."""
    status: Mapped[LoanStatus] = mapped_column(
        _enum(LoanStatus, "status"), default=LoanStatus.REQUESTED
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    """When it was declined, cancelled or returned, or expired."""
    note: Mapped[str] = mapped_column(server_default="", default="")
    """What the borrower wrote with the question. There is no chat: people get in touch."""

    item: Mapped[Item] = relationship()
    borrower: Mapped[User] = relationship()


class ItemRequest(Base):
    """Something a community does not have yet, and someone needs."""

    __tablename__ = "requests"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    community_id: Mapped[UUID] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str]
    details: Mapped[str] = mapped_column(server_default="", default="")
    needed_until: Mapped[date | None]
    """After this day the request closes by itself."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    closed_at: Mapped[datetime | None]

    author: Mapped[User] = relationship()
    community: Mapped[Community] = relationship()


class Offer(Base):
    """An item that may answer a request: its owner said so, or Komora noticed."""

    __tablename__ = "offers"

    request_id: Mapped[UUID] = mapped_column(
        ForeignKey("requests.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    by_owner: Mapped[bool]
    kept_until: Mapped[date | None]
    """Through this day, only the person who made the request can ask to borrow the item."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    request: Mapped[ItemRequest] = relationship()


class NotificationKind(StrEnum):
    LOAN_REQUESTED = "loan_requested"
    LOAN_ACCEPTED = "loan_accepted"
    LOAN_DECLINED = "loan_declined"
    LOAN_TAKEN = "loan_taken"
    LOAN_CANCELLED = "loan_cancelled"
    LOAN_LEFT_COMMUNITY = "loan_left_community"
    """Cancelled because someone left the community, or was removed from it."""
    LOAN_DUE = "loan_due"
    LOAN_OVERDUE = "loan_overdue"
    REQUEST_NEW = "request_new"
    REQUEST_OFFERED = "request_offered"
    REQUEST_MATCHED = "request_matched"


class Notification(Base):
    """The text is written when someone reads it, in their language."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_id_created_at", "user_id", "created_at"),
        # A reminder is only sent once, whoever sends it.
        Index(
            "uq_notifications_reminder",
            "user_id",
            "loan_id",
            "kind",
            unique=True,
            postgresql_where=text("kind IN ('loan_due', 'loan_overdue')"),
        ),
        Index(
            "ix_notifications_to_email",
            "id",
            postgresql_where=text("emailed_at IS NULL AND read_at IS NULL"),
        ),
        Index(
            "ix_notifications_to_telegram",
            "id",
            postgresql_where=text("telegrammed_at IS NULL AND read_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[NotificationKind] = mapped_column(_enum(NotificationKind, "kind"))
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    """Who caused it."""
    loan_id: Mapped[UUID | None] = mapped_column(ForeignKey("loans.id", ondelete="CASCADE"))
    request_id: Mapped[UUID | None] = mapped_column(ForeignKey("requests.id", ondelete="CASCADE"))
    item_id: Mapped[UUID | None] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"))
    community_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE")
    )
    """For news about the community itself, such as someone no longer being in it."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    read_at: Mapped[datetime | None]
    emailed_at: Mapped[datetime | None]
    """When it was emailed, or when it was decided that it should not be."""
    telegrammed_at: Mapped[datetime | None]
    """The same for Telegram."""

    user: Mapped[User] = relationship(foreign_keys=[user_id])
    actor: Mapped[User | None] = relationship(foreign_keys=[actor_id])
    loan: Mapped[Loan | None] = relationship()
    request: Mapped[ItemRequest | None] = relationship()
    item: Mapped[Item | None] = relationship()
    community: Mapped[Community | None] = relationship()


class UseKind(StrEnum):
    PHOTO_AI = "photo_ai"
    """The AI service filled in a thing from photos, which costs money each time."""
    PHOTO_UPLOAD = "photo_upload"


class Use(Base):
    """Something that is limited per person and day, counted where every server sees it."""

    __tablename__ = "uses"
    __table_args__ = (
        Index("ix_uses_user_id_kind_created_at", "user_id", "kind", "created_at"),
        Index("ix_uses_kind_created_at", "kind", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    """Empty once they deleted their account. It still counts for the whole of Komora."""
    kind: Mapped[UseKind] = mapped_column(_enum(UseKind, "use_kind"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
