"""Errors the API returns on purpose. The web app translates each code."""

from enum import StrEnum

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorCode(StrEnum):
    SIGNED_OUT = "signed_out"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    INVITE_INVALID = "invite_invalid"
    CROSS_SITE = "cross_site"
    PHOTO_TOO_BIG = "photo_too_big"
    PHOTO_UNREADABLE = "photo_unreadable"
    TOO_MANY_PHOTOS = "too_many_photos"
    PHOTOS_UNCLEAR = "photos_unclear"
    EMAIL_UNCONFIRMED = "email_unconfirmed"
    """The AI is only for people whose address the identity provider has confirmed."""
    COMMUNITY_NEEDED = "community_needed"
    """The AI is only for people who are in a community."""
    AI_BLOCKED = "ai_blocked"
    """An admin stopped this person from asking the AI about photos."""
    AI_LIMIT_DAY = "ai_limit_day"
    """They filled in as many things from photos today as their plan allows."""
    AI_LIMIT_MONTH = "ai_limit_month"
    AI_BUDGET_USED = "ai_budget_used"
    ITEM_LIMIT = "item_limit"
    """Someone has as many things as their plan allows. The others are per plan too."""
    PHOTO_LIMIT = "photo_limit"
    COMMUNITY_FULL = "community_full"
    COMMUNITY_LIMIT = "community_limit"
    REQUEST_LIMIT = "request_limit"
    UPLOAD_LIMIT = "upload_limit"
    """What Komora may spend on the AI today is spent. It starts again tomorrow."""
    ON_LOAN = "on_loan"
    CONTACTS_NEEDED = "contacts_needed"
    """Fill in a phone number, Telegram or WhatsApp first."""
    NOT_LENT = "not_lent"
    """Help, such as advice, is not booked: people get in touch instead."""
    DATES_PASSED = "dates_passed"
    DATES_TAKEN = "dates_taken"
    ALREADY_ASKED = "already_asked"
    KEPT = "kept"
    ALREADY_DECIDED = "already_decided"
    OWNER_MUST_HAND_OVER = "owner_must_hand_over"
    PROVIDER_INCOMPLETE = "provider_incomplete"
    PROVIDER_UNREACHABLE = "provider_unreachable"
    PROVIDER_EXISTS = "provider_exists"
    TELEGRAM_UNAVAILABLE = "telegram_unavailable"


class Problem(BaseModel):
    code: ErrorCode
    limit: int | None = None
    """At a limit of someone's plan: how much it allows."""


class ApiError(Exception):
    def __init__(self, status: int, code: ErrorCode, limit: int | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.limit = limit


async def api_error_response(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, ApiError)
    body: dict[str, object] = {"code": error.code}
    if error.limit is not None:
        body["limit"] = error.limit
    return JSONResponse(body, error.status)
