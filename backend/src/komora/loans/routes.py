"""Borrowing: someone asks for dates, the owner answers, and later marks the item as returned."""

from datetime import date, datetime, timedelta
from typing import Annotated, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, model_validator
from sqlalchemy import ColumnElement, Select, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager, joinedload

from komora.auth.sessions import CurrentUser
from komora.db import Db
from komora.errors import ApiError, ErrorCode, Problem
from komora.fields import Paragraphs, PersonRef, PhotoInfo, Today
from komora.items.access import OPEN, visible_item
from komora.items.cards import photo_info
from komora.models import (
    Category,
    CategoryKind,
    Item,
    ItemRequest,
    Loan,
    LoanMessage,
    LoanStatus,
    NotificationKind,
    Offer,
    User,
)
from komora.notifications.notify import about_loan, about_message
from komora.requests.offers import kept_offer

router = APIRouter(
    tags=["loans"],
    responses={status: {"model": Problem} for status in (401, 403, 404, 409)},
)

PAST = 50


class NewLoan(BaseModel):
    starts_on: date
    ends_on: date
    message: Paragraphs = ""

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if not timedelta(0) <= self.ends_on - self.starts_on <= timedelta(days=366):
            raise ValueError("ends_on must be within a year after starts_on")
        return self


class NewMessage(BaseModel):
    text: Paragraphs

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if not self.text:
            raise ValueError("the message is empty")
        return self


class LoanItem(BaseModel):
    id: UUID
    title: str
    category_id: str
    photo: PhotoInfo | None


class LoanInfo(BaseModel):
    id: UUID
    item: LoanItem
    lender: PersonRef
    borrower: PersonRef
    i_lend: bool
    """Whether the person asking owns the item. Otherwise they are the borrower."""
    starts_on: date
    ends_on: date
    status: LoanStatus


class Message(BaseModel):
    id: UUID
    mine: bool
    text: str
    created_at: datetime


class LoanDetail(LoanInfo):
    messages: list[Message]
    also_asked: int
    """How many others want the item on the same days. Accepting this loan turns them down."""


def _loans_of(user: User) -> Select[Loan]:
    """The loans that this person is part of."""
    return (
        select(Loan)
        .join(Loan.item)
        .options(
            joinedload(Loan.borrower),
            contains_eager(Loan.item).joinedload(Item.owner),
            contains_eager(Loan.item).selectinload(Item.photos),
        )
        .where(or_(Loan.borrower_id == user.id, Item.owner_id == user.id))
    )


async def _my_loan(request: Request, loan_id: UUID, user: CurrentUser, db: Db) -> Loan:
    loans = _loans_of(user).where(Loan.id == loan_id)
    if request.method != "GET":
        # Changes to the loans of one item happen one after the other.
        loans = loans.with_for_update(of=(Item, Loan))
    loan: Loan | None = await db.scalar(loans)
    if loan is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return loan


MyLoan = Annotated[Loan, Depends(_my_loan)]


async def _loan_i_lend(loan: MyLoan, user: CurrentUser) -> Loan:
    if loan.item.owner_id != user.id:
        raise ApiError(403, ErrorCode.FORBIDDEN)
    return loan


LoanILend = Annotated[Loan, Depends(_loan_i_lend)]


def _overlaps(starts_on: date, ends_on: date) -> ColumnElement[bool]:
    return (Loan.starts_on <= ends_on) & (Loan.ends_on >= starts_on)


def _info(loan: Loan, user: User) -> LoanInfo:
    item = loan.item
    return LoanInfo(
        id=loan.id,
        item=LoanItem(
            id=item.id,
            title=item.title,
            category_id=item.category_id,
            photo=photo_info(item.photos[0]) if item.photos else None,
        ),
        lender=PersonRef(id=item.owner.id, name=item.owner.name),
        borrower=PersonRef(id=loan.borrower.id, name=loan.borrower.name),
        i_lend=item.owner_id == user.id,
        starts_on=loan.starts_on,
        ends_on=loan.ends_on,
        status=loan.status,
    )


async def _detail(db: AsyncSession, loan: Loan, user: User) -> LoanDetail:
    messages = await db.scalars(
        select(LoanMessage).where(LoanMessage.loan_id == loan.id).order_by(LoanMessage.id)
    )
    others = select(func.count()).where(
        Loan.item_id == loan.item_id,
        Loan.id != loan.id,
        Loan.status == LoanStatus.REQUESTED,
        _overlaps(loan.starts_on, loan.ends_on),
    )
    waiting = loan.item.owner_id == user.id and loan.status == LoanStatus.REQUESTED
    return LoanDetail(
        **_info(loan, user).model_dump(),
        messages=[
            Message(id=m.id, mine=m.author_id == user.id, text=m.text, created_at=m.created_at)
            for m in messages
        ],
        also_asked=(await db.scalar(others) or 0) if waiting else 0,
    )


@router.get("/loans")
async def list_loans(user: CurrentUser, db: Db) -> list[LoanInfo]:
    """What this person lends and borrows: everything that is not finished, and recent loans."""
    loans = _loans_of(user)
    now = await db.scalars(loans.where(Loan.status.in_(OPEN)).order_by(Loan.starts_on, Loan.id))
    past = await db.scalars(
        loans.where(Loan.status.not_in(OPEN)).order_by(Loan.finished_at.desc()).limit(PAST)
    )
    return [_info(loan, user) for loan in [*now, *past]]


@router.post("/items/{item_id}/loans", status_code=201)
async def ask_to_borrow(
    item_id: UUID, body: NewLoan, user: CurrentUser, db: Db, today: Today
) -> LoanDetail:
    item = await visible_item(db, item_id, user, lock=True)
    if item.owner_id == user.id:
        raise ApiError(403, ErrorCode.FORBIDDEN)
    if (await db.get_one(Category, item.category_id)).kind == CategoryKind.HELP:
        raise ApiError(409, ErrorCode.NOT_LENT)
    if body.starts_on < today - timedelta(days=1):  # It may still be yesterday for them.
        raise ApiError(409, ErrorCode.DATES_PASSED)
    kept = await kept_offer(db, item.id, today)
    if kept and kept.request.author_id != user.id:
        raise ApiError(409, ErrorCode.KEPT)
    booked = select(Loan.id).where(
        Loan.item_id == item.id,
        Loan.status == LoanStatus.ACCEPTED,
        _overlaps(body.starts_on, body.ends_on),
    )
    if await db.scalar(booked.limit(1)):
        raise ApiError(409, ErrorCode.DATES_TAKEN)

    loan = Loan(
        item_id=item.id, borrower_id=user.id, starts_on=body.starts_on, ends_on=body.ends_on
    )
    db.add(loan)
    try:
        await db.flush()
    except IntegrityError as error:
        raise ApiError(409, ErrorCode.ALREADY_ASKED) from error
    if body.message:
        db.add(LoanMessage(loan_id=loan.id, author_id=user.id, text=body.message))
    if kept:
        kept.kept_until = None  # They had first go, and used it.
    about_loan(db, NotificationKind.LOAN_REQUESTED, loan, to=item.owner_id, actor=user.id)
    await db.commit()
    loan = (await db.scalars(_loans_of(user).where(Loan.id == loan.id))).one()
    return await _detail(db, loan, user)


@router.get("/loans/{loan_id}")
async def get_loan(loan: MyLoan, user: CurrentUser, db: Db) -> LoanDetail:
    return await _detail(db, loan, user)


@router.post("/loans/{loan_id}/accept")
async def accept_loan(loan: LoanILend, user: CurrentUser, db: Db, today: Today) -> LoanDetail:
    _must_be(loan, LoanStatus.REQUESTED)
    if loan.ends_on < today:
        raise ApiError(409, ErrorCode.DATES_PASSED)
    loan.status = LoanStatus.ACCEPTED
    try:
        await db.flush()
    except IntegrityError as error:
        raise ApiError(409, ErrorCode.DATES_TAKEN) from error

    others = await db.scalars(
        select(Loan).where(
            Loan.item_id == loan.item_id,
            Loan.status == LoanStatus.REQUESTED,
            _overlaps(loan.starts_on, loan.ends_on),
        )
    )
    for other in others:
        other.status, other.finished_at = LoanStatus.DECLINED, func.now()
        about_loan(db, NotificationKind.LOAN_TAKEN, other, to=other.borrower_id, actor=user.id)
    # What the borrower was looking for has been found.
    await db.execute(
        update(ItemRequest)
        .where(
            ItemRequest.author_id == loan.borrower_id,
            ItemRequest.closed_at.is_(None),
            ItemRequest.id.in_(select(Offer.request_id).where(Offer.item_id == loan.item_id)),
        )
        .values(closed_at=func.now())
    )
    about_loan(db, NotificationKind.LOAN_ACCEPTED, loan, to=loan.borrower_id, actor=user.id)
    await db.commit()
    return await _detail(db, loan, user)


@router.post("/loans/{loan_id}/decline")
async def decline_loan(loan: LoanILend, user: CurrentUser, db: Db) -> LoanDetail:
    _must_be(loan, LoanStatus.REQUESTED)
    loan.status, loan.finished_at = LoanStatus.DECLINED, func.now()
    about_loan(db, NotificationKind.LOAN_DECLINED, loan, to=loan.borrower_id, actor=user.id)
    await db.commit()
    return await _detail(db, loan, user)


@router.post("/loans/{loan_id}/cancel")
async def cancel_loan(loan: MyLoan, user: CurrentUser, db: Db) -> LoanDetail:
    """The borrower no longer needs it, or the owner has to go back on a yes."""
    i_lend = loan.item.owner_id == user.id
    _must_be(loan, *((LoanStatus.ACCEPTED,) if i_lend else OPEN))
    loan.status, loan.finished_at = LoanStatus.CANCELLED, func.now()
    other = loan.borrower_id if i_lend else loan.item.owner_id
    about_loan(db, NotificationKind.LOAN_CANCELLED, loan, to=other, actor=user.id)
    await db.commit()
    return await _detail(db, loan, user)


@router.post("/loans/{loan_id}/return")
async def mark_returned(loan: LoanILend, user: CurrentUser, db: Db) -> LoanDetail:
    """The owner has it back. The rest of the booked days become free."""
    _must_be(loan, LoanStatus.ACCEPTED)
    loan.status, loan.finished_at = LoanStatus.RETURNED, func.now()
    await db.commit()
    return await _detail(db, loan, user)


@router.post("/loans/{loan_id}/messages", status_code=201)
async def send_message(loan: MyLoan, body: NewMessage, user: CurrentUser, db: Db) -> LoanDetail:
    db.add(LoanMessage(loan_id=loan.id, author_id=user.id, text=body.text))
    other = loan.borrower_id if loan.item.owner_id == user.id else loan.item.owner_id
    await about_message(db, loan, to=other, actor=user.id)
    await db.commit()
    return await _detail(db, loan, user)


def _must_be(loan: Loan, *statuses: LoanStatus) -> None:
    if loan.status not in statuses:
        raise ApiError(409, ErrorCode.ALREADY_DECIDED)
