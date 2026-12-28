"""A few people and things, to try Komora out with. Add them with: python -m komora.sample_data

Their password is known to everyone, so keep them away from a Komora that strangers can reach.
"""

import asyncio
import os
import sys
from collections.abc import Mapping
from datetime import datetime
from datetime import timedelta
from pathlib import Path
from uuid import UUID
from uuid import uuid7

import httpx2
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine

from komora.communities.routes import add_community
from komora.items.photos import file_name
from komora.items.photos import redraw
from komora.items.storage import Storage
from komora.items.storage import storage
from komora.models import Community
from komora.models import Identity
from komora.models import Item
from komora.models import ItemRequest
from komora.models import Loan
from komora.models import LoanStatus
from komora.models import Membership
from komora.models import Notification
from komora.models import NotificationKind
from komora.models import Offer
from komora.models import Photo
from komora.models import Role
from komora.models import Share
from komora.models import User
from komora.requests.offers import KEPT_DAYS
from komora.sample_data.things import COMMUNITIES
from komora.sample_data.things import HOME
from komora.sample_data.things import LOANS
from komora.sample_data.things import PEOPLE
from komora.sample_data.things import REQUESTS
from komora.sample_data.things import THINGS
from komora.sample_data.things import WORK
from komora.sample_data.things import SampleLoan
from komora.sample_data.things import SampleRequest
from komora.sample_data.things import Thing
from komora.settings import OIDCProvider
from komora.settings import Settings

PASSWORD = "komora"


async def main() -> None:
    settings = Settings()
    provider = settings.oidc_providers[0]
    try:
        accounts = await add_accounts(provider, os.environ["KEYCLOAK_ADMIN_PASSWORD"])
    except httpx2.HTTPError as error:
        sys.exit(f"No sample data, because this only works with the bundled Keycloak: {error}")
    photos = storage(settings)
    await asyncio.to_thread(photos.prepare)
    engine = create_async_engine(settings.database_url)
    async with async_sessionmaker(engine).begin() as db:
        await add_things(db, photos, provider, accounts, datetime.now(settings.time_zone))
    await engine.dispose()
    print(f"Sample people: {', '.join(map(_address, PEOPLE))}. Password: {PASSWORD}")


def _address(username: str) -> str:
    return f"{username}@example.org"


async def add_accounts(provider: OIDCProvider, admin_password: str) -> dict[str, str]:
    """Add the people to Keycloak, unless they are there already. Returns their ids."""
    server, _, rest = (provider.discovery_url or provider.issuer).partition("/realms/")
    realm = rest.split("/")[0]
    people = [
        {
            "username": username,
            "email": _address(username),
            "emailVerified": True,
            "firstName": person.first_name,
            "lastName": person.last_name,
            "enabled": True,
            "credentials": [{"type": "password", "value": PASSWORD}],
        }
        for username, person in PEOPLE.items()
    ]
    admin = {"client_id": "admin-cli", "username": "admin", "password": admin_password}
    async with httpx2.AsyncClient(base_url=server) as http:
        signed_in = await http.post(
            "/realms/master/protocol/openid-connect/token",
            data={"grant_type": "password", **admin},
        )
        signed_in.raise_for_status()
        added = await http.post(
            f"/admin/realms/{realm}/partialImport",
            headers={"Authorization": f"Bearer {signed_in.json()['access_token']}"},
            json={"ifResourceExists": "SKIP", "users": people},
        )
        added.raise_for_status()
    return {result["resourceName"]: result["id"] for result in added.json()["results"]}


async def add_things(
    db: AsyncSession,
    photos: Storage,
    provider: OIDCProvider,
    accounts: Mapping[str, str],
    now: datetime,
) -> None:
    """Fill the database, unless these people are there already."""
    known = select(Identity.id).where(
        Identity.issuer == provider.issuer, Identity.subject.in_(accounts.values())
    )
    if await db.scalar(known.limit(1)):
        return

    people = {
        username: User(
            name=f"{person.first_name} {person.last_name}",
            email=_address(username),
            email_verified=provider.trust_email,
            can_email=True,
            language=person.language,
            phone=person.phone,
            telegram=person.telegram,
            whatsapp=person.whatsapp,
        )
        for username, person in PEOPLE.items()
    }
    for username, user in people.items():
        db.add(Identity(issuer=provider.issuer, subject=accounts[username], user=user))
    await db.flush()

    communities = {}
    for name, (owner, *others) in COMMUNITIES.items():
        communities[name] = community = await add_community(db, name, people[owner])
        for other in others:
            db.add(
                Membership(community_id=community.id, user_id=people[other].id, role=Role.MEMBER)
            )

    items = {}
    for age, thing in enumerate(THINGS):
        added_at = now - timedelta(days=2 * age, hours=1)
        shared_in = [communities[HOME]] + [communities[WORK]] * thing.also_at_work
        items[thing.title] = await _add_item(
            db, photos, thing, people[thing.owner], shared_in, added_at
        )
    for loan in LOANS:
        await _add_loan(db, loan, items[loan.thing], people, now)
    for request in REQUESTS:
        await _add_request(db, request, communities[HOME], people, items, now)


async def _add_item(
    db: AsyncSession,
    photos: Storage,
    thing: Thing,
    owner: User,
    shared_in: list[Community],
    added_at: datetime,
) -> Item:
    item = Item(
        owner=owner,
        category_id=thing.category_id,
        title=thing.title,
        description=thing.description,
        other_names=thing.other_names,
        uses=thing.uses,
        created_at=added_at,
    )
    db.add(item)
    await db.flush()
    for community in shared_in:
        db.add(
            Share(
                item_id=item.id,
                community_id=community.id,
                shared_at=added_at,
                compared_at=added_at,
            )
        )
    if thing.photo:
        file = Path(__file__).parent / "photos" / f"{thing.photo}.webp"
        files, width, height = await asyncio.to_thread(redraw, file.read_bytes())
        photo = Photo(id=uuid7(), owner_id=owner.id, item_id=item.id, width=width, height=height)
        db.add(photo)
        for size, content in files.items():
            await asyncio.to_thread(photos.save, file_name(photo.id, size), content)
    return item


async def _add_loan(
    db: AsyncSession, sample: SampleLoan, item: Item, people: Mapping[str, User], now: datetime
) -> None:
    borrower, owner = people[sample.borrower], item.owner
    asked_at = now - timedelta(days=max(0, -sample.first), hours=3)
    is_open = sample.status in (LoanStatus.REQUESTED, LoanStatus.ACCEPTED)
    loan = Loan(
        item=item,
        borrower=borrower,
        starts_on=now.date() + timedelta(days=sample.first),
        ends_on=now.date() + timedelta(days=sample.last),
        status=sample.status,
        created_at=asked_at,
        finished_at=None if is_open else now + timedelta(days=sample.last),
        note=sample.note,
    )
    db.add(loan)
    await db.flush()
    if sample.status == LoanStatus.REQUESTED:
        _tell(db, owner, NotificationKind.LOAN_REQUESTED, borrower, asked_at, loan_id=loan.id)


async def _add_request(
    db: AsyncSession,
    sample: SampleRequest,
    community: Community,
    people: Mapping[str, User],
    items: Mapping[str, Item],
    now: datetime,
) -> None:
    author, asked_at = people[sample.author], now - timedelta(hours=5)
    request = ItemRequest(
        community_id=community.id,
        author_id=author.id,
        title=sample.title,
        details=sample.details,
        needed_until=now.date() + timedelta(days=sample.days),
        created_at=asked_at,
    )
    db.add(request)
    await db.flush()
    about = {"request_id": request.id}
    if sample.answer is None:
        for user in people.values():
            if user is not author:
                _tell(db, user, NotificationKind.REQUEST_NEW, author, asked_at, **about)
        return
    item = items[sample.answer]
    kept_until = now.date() + timedelta(days=KEPT_DAYS)
    db.add(Offer(request_id=request.id, item_id=item.id, by_owner=True, kept_until=kept_until))
    offered = NotificationKind.REQUEST_OFFERED
    _tell(db, author, offered, item.owner, now - timedelta(hours=1), item_id=item.id, **about)


def _tell(
    db: AsyncSession, to: User, kind: NotificationKind, actor: User, at: datetime, **about: UUID
) -> None:
    """Only inside Komora: nobody gets an email about something that never happened."""
    db.add(
        Notification(
            user_id=to.id, kind=kind, actor_id=actor.id, created_at=at, emailed_at=at, **about
        )
    )
