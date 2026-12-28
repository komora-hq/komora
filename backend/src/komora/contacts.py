"""How people reach each other. Komora has no chat, so lenders and borrowers get in touch."""

from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.fields import Contacts
from komora.models import User


def contacts_of(user: User) -> Contacts:
    return Contacts.model_construct(
        phone=user.phone, telegram=user.telegram, whatsapp=user.whatsapp
    )


def must_be_reachable(user: User) -> None:
    """Before someone lends or borrows, others must be able to get in touch with them."""
    if not contacts_of(user):
        raise ApiError(409, ErrorCode.CONTACTS_NEEDED)
