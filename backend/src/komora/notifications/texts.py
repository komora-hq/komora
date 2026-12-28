"""What each notification says, in the language of the person who reads it."""

import json
from datetime import date
from pathlib import Path

from komora.models import Notification
from komora.models import NotificationKind

_TEXTS: dict[str, dict[str, str]] = {
    language: json.loads((Path(__file__).parent / f"{language}.json").read_text("utf-8"))
    for language in ("en", "uk")
}


def phrase(language: str, key: str, **values: str) -> str:
    return _TEXTS[language][key].format(**values)


def day(on: date, language: str) -> str:
    return f"{on.day} {_TEXTS[language]['months'].split()[on.month - 1]}"


def days(first: date, last: date, language: str) -> str:
    """3 January, 3–5 January or 30 January – 2 February."""
    if first == last:
        return day(first, language)
    if (first.year, first.month) == (last.year, last.month):
        return f"{first.day}–{day(last, language)}"
    return f"{day(first, language)} – {day(last, language)}"


def title(notification: Notification) -> str:
    """The thing it is about. Its name stands on its own, so it never needs another word form."""
    if notification.request:
        return notification.request.title
    return notification.loan.item.title if notification.loan else ""


def text(notification: Notification, language: str) -> str:
    key = str(notification.kind)
    loan, request, item = notification.loan, notification.request, notification.item
    values = {"who": notification.actor.name if notification.actor else "?"}
    if loan:
        values["dates"] = days(loan.starts_on, loan.ends_on, language)
        values["end"] = day(loan.ends_on, language)
        if notification.kind == NotificationKind.LOAN_OVERDUE:
            key += "_borrower" if notification.user_id == loan.borrower_id else "_lender"
    if request:
        values["community"] = request.community.name
    if notification.community:
        values["community"] = notification.community.name
    if item:
        values["item"] = item.title
    return phrase(language, key, **values)


def link(notification: Notification) -> str:
    """The page of the web app that it is about."""
    if notification.loan_id:
        return f"/loans/{notification.loan_id}"
    return f"/requests/{notification.request_id}"
