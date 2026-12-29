"""Work that should not keep anyone waiting. It runs inside the web server.

What is still to be done is read from the tables themselves, so nothing is lost in a restart.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable
from collections.abc import Callable
from collections.abc import Sequence
from contextlib import suppress
from datetime import datetime
from datetime import timedelta
from typing import Any

from pgvector import HalfVector
from sqlalchemy import ColumnElement
from sqlalchemy import and_
from sqlalchemy import delete
from sqlalchemy import exists
from sqlalchemy import func
from sqlalchemy import literal
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import aliased
from sqlalchemy.orm import joinedload

from komora.ai import AI
from komora.ai import AIAnswerUnusable
from komora.ai import AIUnavailable
from komora.items import search
from komora.items.photos import KEEP_UNSAVED
from komora.items.photos import delete_unsaved
from komora.items.storage import Storage
from komora.live import Live
from komora.models import Item
from komora.models import ItemRequest
from komora.models import Loan
from komora.models import LoanStatus
from komora.models import Notification
from komora.models import NotificationKind
from komora.models import Offer
from komora.models import Share
from komora.models import Suggestion
from komora.models import User
from komora.notifications import mail
from komora.notifications import telegram
from komora.notifications import texts
from komora.notifications.notify import about_offer
from komora.notifications.notify import with_details
from komora.settings import Settings

log = logging.getLogger(__name__)

PAUSE = 30
"""Seconds between looking for work."""
LONGEST_PAUSE = 30 * 60
"""Seconds to wait after repeated trouble, such as an AI service that is down."""
READING_TIME = timedelta(minutes=1)
"""People who are using Komora right now see a notification there and need no email about it."""
TOO_OLD_TO_EMAIL = timedelta(days=2)
AI_PATIENCE = timedelta(minutes=10)
"""How long a new item waits for the AI service before it is compared with requests without it."""
TELEGRAM_WAIT = 25
"""Seconds that Telegram may keep a question open while there is no new message to the bot."""
MORNING = 9
"""Reminders are sent after this hour."""
STUCK = 60 * 60
"""Seconds without getting anywhere, after which a part of the worker has hung: twice the longest
pause between its rounds."""


class Worker:
    def __init__(self, db: async_sessionmaker[AsyncSession], live: Live, photos: Storage) -> None:
        self._db = db
        self._live = live
        self._photos = photos
        self._new_items = asyncio.Event()
        self._telegram: tuple[tuple[str, str], telegram.Telegram] | None = None
        self._telegram_offset: int | None = None
        self._progress: dict[str, float] = {}
        """When each part of the worker last got somewhere, while the worker runs."""
        self._stopped = False

    @property
    def _settings(self) -> Settings:
        return self._live.settings

    @property
    def _ai(self) -> AI:
        """Read again each time, because an admin may change the AI service while it works."""
        return self._live.ai

    def wake(self) -> None:
        """There is a new or changed item, so look at it now."""
        self._new_items.set()

    async def run(self) -> None:
        parts = (self.read_items, self.tell_people, self.clean_up, self.listen_to_telegram)
        self._progress = dict.fromkeys((part.__name__ for part in parts), time.monotonic())
        try:
            async with asyncio.TaskGroup() as group:
                # Apart, because an AI service can take minutes, and emails should not wait for it.
                group.create_task(self._repeat(self.read_items, self._new_items))
                group.create_task(self._repeat(self.tell_people, asyncio.Event()))
                group.create_task(self._repeat(self.clean_up, asyncio.Event()))
                group.create_task(self.listen_to_telegram())
        except Exception:
            log.exception("The worker stopped: nobody gets notifications until Komora restarts")
            raise
        finally:
            self._progress = {}
            self._stopped = True

    def trouble(self) -> str | None:
        """Why the worker does not do its work, if it was started and it does not."""
        if self._stopped:
            return "the worker stopped"
        since = time.monotonic() - STUCK
        if stuck := sorted(part for part, at in self._progress.items() if at < since):
            return f"no progress for an hour: {', '.join(stuck)}"
        return None

    def _moved(self, part: str) -> None:
        if part in self._progress:
            self._progress[part] = time.monotonic()

    async def _repeat(self, work: Callable[[], Awaitable[None]], wake: asyncio.Event) -> None:
        failures = 0
        while True:
            wake.clear()
            try:
                await work()
                failures = 0
            except AIUnavailable as error:
                failures += 1
                log.warning("The AI service does not work: %s", error)
            except telegram.TelegramUnavailable as error:
                failures += 1
                log.warning("Telegram does not work: %s", error)
            except Exception:
                failures += 1
                log.exception("%s failed", work.__name__)
            # Failing is getting somewhere too: it is reported, and tried again.
            self._moved(work.__name__)
            try:
                async with asyncio.timeout(min(PAUSE * 2**failures, LONGEST_PAUSE)):
                    await wake.wait()
            except TimeoutError:
                pass

    # New and changed items

    async def read_items(self) -> None:
        """Ask the AI service about new and changed items, and find requests that they answer."""
        try:
            await self._read_meanings()
            while await self._describe_next():
                # Describing many new items can take longer than a part may stay silent.
                self._moved("read_items")
                await self._read_meanings()
                await self._compare_with_requests()
            await self._compare_with_requests()
        except AIUnavailable:
            await self._compare_with_requests(by_meaning=False)
            raise

    async def _describe_next(self) -> bool:
        """Have the text model write other names and uses for the newest item without them."""
        ai = self._ai
        if not ai.text_model:
            return False
        async with self._db() as db:
            item = await db.scalar(
                select(Item)
                .where(Item.uses.is_(None), Item.deleted_at.is_(None))
                .order_by(Item.id.desc())
                .limit(1)
            )
        if item is None:
            return False
        other_names, uses = item.other_names, ""
        try:
            written = await ai.describe(item.title, item.description)
            other_names = other_names or _join(written.names, ", ", leave_out=item.title)
            uses = _join(written.uses, "; ")
        except AIAnswerUnusable as error:
            log.warning("The AI service could not describe item %s: %s", item.id, error)
        async with self._db.begin() as db:
            await db.execute(
                update(Item)
                .where(_unchanged(item), Item.uses.is_(None))
                .values(other_names=other_names, uses=uses, meaning_model=None)
            )
        return True

    async def _read_meanings(self) -> None:
        """Get the search model's vector for every item that has none, or one of another model."""
        ai = self._ai
        model = ai.search_model
        if not model:
            return
        while True:
            async with self._db() as db:
                items = (
                    await db.execute(
                        select(Item, Item.uses)
                        .where(
                            Item.meaning_model.is_distinct_from(model), Item.deleted_at.is_(None)
                        )
                        .order_by(Item.id.desc())
                        .limit(16)
                    )
                ).all()
            if not items:
                return
            vectors = await ai.vectors([_meaning(item, uses) for item, uses in items])
            async with self._db.begin() as db:
                for (item, uses), vector in zip(items, vectors, strict=True):
                    await db.execute(
                        update(Item)
                        .where(
                            _unchanged(item),
                            Item.uses.is_not_distinct_from(uses),
                        )
                        .values(meaning=HalfVector(vector), meaning_model=model)
                    )

    async def _compare_with_requests(self, by_meaning: bool = True) -> None:
        """Tell people when something they asked for may have been added by someone else."""
        ai = self._ai
        model = ai.search_model
        ready: ColumnElement[bool] = literal(by_meaning)
        if ai.text_model:
            ready &= Item.uses.is_not(None)
        if model:
            ready &= Item.meaning_model == model
        waited_long_enough = Share.shared_at < func.now() - AI_PATIENCE

        async with self._db() as db:
            new = (
                await db.execute(
                    select(Share.item_id, Share.community_id)
                    .join(Item, Item.id == Share.item_id)
                    .where(Share.compared_at.is_(None), or_(ready, waited_long_enough))
                    .limit(100)
                )
            ).all()
            communities = {community_id for _, community_id in new}
            today = datetime.now(self._settings.time_zone).date()
            requests = (
                await db.scalars(
                    select(ItemRequest).where(
                        ItemRequest.community_id.in_(communities),
                        ItemRequest.closed_at.is_(None),
                        or_(ItemRequest.needed_until.is_(None), ItemRequest.needed_until >= today),
                    )
                )
            ).all()
        vectors = {}
        if model and by_meaning and requests:
            answers = await ai.question_vectors([request.title for request in requests])
            vectors = {request.id: v for request, v in zip(requests, answers, strict=True)}

        async with self._db.begin() as db:
            for item_id, community_id in new:
                for request in requests:
                    if request.community_id == community_id:
                        await self._compare(db, item_id, request, vectors.get(request.id), model)
                await db.execute(
                    update(Share)
                    .where(Share.item_id == item_id, Share.community_id == community_id)
                    .values(compared_at=func.now())
                )

    async def _compare(
        self,
        db: AsyncSession,
        item_id: object,
        request: ItemRequest,
        vector: list[float] | None,
        model: str | None,
    ) -> None:
        words = search.by_words(request.title)
        fits: ColumnElement[bool] = words.condition if words else literal(False)
        if vector:
            close = search.closeness(vector) >= self._settings.ai_request_cutoff
            fits = or_(fits, (Item.meaning_model == model) & close)
        item = await db.scalar(
            select(Item)
            .join(Share, Share.item_id == Item.id)  # Its owner may have just taken it back.
            .where(
                Item.id == item_id,
                Item.owner_id != request.author_id,
                Share.community_id == request.community_id,
                fits,
            )
        )
        if item is None:
            return
        is_new = await db.scalar(
            insert(Offer)
            .values(request_id=request.id, item_id=item.id, by_owner=False)
            .on_conflict_do_nothing()
            .returning(Offer.item_id)
        )
        if is_new:
            about_offer(db, NotificationKind.REQUEST_MATCHED, request, item.id, actor=item.owner_id)

    # Notifications

    async def tell_people(self) -> None:
        await self.remind()
        if self._settings.smtp_host:
            await self.send_emails()
        if self._settings.telegram_token:
            await self.send_telegrams()

    async def remind(self) -> None:
        """Remind people the day before the end of a loan, and once when it is late."""
        now = datetime.now(self._settings.time_zone)
        if now.hour < MORNING:
            return
        today = now.date()
        out = (
            select(Loan)
            .join(Loan.item)
            .where(Loan.status == LoanStatus.ACCEPTED, Loan.starts_on <= today)
        )
        late = out.where(Loan.ends_on < today)
        due, overdue = NotificationKind.LOAN_DUE, NotificationKind.LOAN_OVERDUE
        async with self._db.begin() as db:
            for loans, kind, to, about in (
                (
                    out.where(Loan.ends_on == today + timedelta(days=1)),
                    due,
                    Loan.borrower_id,
                    Item.owner_id,
                ),
                (late, overdue, Loan.borrower_id, Item.owner_id),
                (late, overdue, Item.owner_id, Loan.borrower_id),
            ):
                rows = loans.with_only_columns(
                    func.uuidv7(), to, literal(kind.value), Loan.id, about
                )
                await db.execute(
                    insert(Notification)
                    .from_select(["id", "user_id", "kind", "loan_id", "actor_id"], rows)
                    .on_conflict_do_nothing()  # Everyone gets each reminder once.
                )

    async def send_emails(self) -> None:
        async with self._db.begin() as db:
            letters = await self._letters(db)
            wanted = [letter for letter in letters if _wants_email(letter[0])]
            messages = [mail.write(letter, self._settings) for letter in wanted]
            done = 0
            if messages:
                done = await asyncio.to_thread(mail.send, messages, self._settings)
            unwanted = [letter for letter in letters if not _wants_email(letter[0])]
            for letter in unwanted + wanted[:done]:
                for notification in letter:
                    notification.emailed_at = func.now()

    async def send_telegrams(self) -> None:
        bot = self._bot()
        trouble = None
        async with self._db.begin() as db:
            for letter in await self._letters(db, sent="telegrammed_at"):
                user = letter[0].user
                if user.telegram_chat and _wants(letter[0], "telegram"):
                    try:
                        text = telegram.message(letter, self._settings.public_url)
                        await bot.send(user.telegram_chat, text)
                    except telegram.Blocked:
                        log.info("Someone stopped the Telegram bot, so it no longer writes to them")
                        user.telegram_chat = None
                    except telegram.MessageRefused as error:
                        # Sending it again would fail again, and hold up everyone after it.
                        log.warning("Telegram refused a message, so it is skipped: %s", error)
                    except telegram.TelegramUnavailable as error:
                        trouble = error  # Keep what was sent, and send the rest later.
                        break
                for notification in letter:
                    notification.telegrammed_at = func.now()
        if trouble:
            raise trouble

    async def listen_to_telegram(self) -> None:
        """Answer people who write to the bot, such as when they connect it to Komora."""
        failures = 0
        while True:
            self._moved("listen_to_telegram")
            if not self._settings.telegram_token:
                await asyncio.sleep(PAUSE)
                continue
            try:
                await self.read_telegram(wait=TELEGRAM_WAIT)
                failures = 0
            except telegram.TelegramUnavailable as error:
                failures += 1
                log.warning("Telegram does not work: %s", error)
                await asyncio.sleep(min(PAUSE * 2**failures, LONGEST_PAUSE))
            except Exception:
                failures += 1
                log.exception("Reading messages to the Telegram bot failed")
                await asyncio.sleep(min(PAUSE * 2**failures, LONGEST_PAUSE))

    async def read_telegram(self, wait: int = 0) -> None:
        """Read what people wrote to the bot since last time, waiting up to `wait` seconds."""
        bot = self._bot()
        for news in await bot.updates(self._telegram_offset, wait):
            self._telegram_offset = int(news["update_id"]) + 1
            message = news.get("message")
            if isinstance(message, dict) and message.get("chat", {}).get("type") == "private":
                answer = await self._answer_telegram(message)
                if answer:
                    with suppress(telegram.Blocked, telegram.MessageRefused):
                        await bot.send(int(message["chat"]["id"]), answer)

    async def _answer_telegram(self, message: dict[str, Any]) -> str | None:
        chat = int(message["chat"]["id"])
        words = str(message.get("text", "")).split()
        sender = message.get("from") or {}
        language = "uk" if str(sender.get("language_code", "")).startswith("uk") else "en"
        url = self._settings.public_url
        async with self._db.begin() as db:
            connected = await db.scalar(select(User).where(User.telegram_chat == chat))
            if words[:1] == ["/start"] and len(words) == 2:
                user = await db.scalar(
                    select(User)
                    .where(
                        User.telegram_code == words[1],
                        User.telegram_code_expires_at > func.now(),
                    )
                    .with_for_update()
                )
                if user is None:
                    return texts.phrase(language, "telegram_link_expired", url=url)
                if connected and connected is not user:
                    connected.telegram_chat = None
                    await db.flush()
                user.telegram_chat, user.telegram_code = chat, None
                user.telegram_code_expires_at = None
                return texts.phrase(user.language, "telegram_connected", name=user.name)
            if words[:1] == ["/stop"] and connected:
                connected.telegram_chat = None
                return texts.phrase(connected.language, "telegram_stopped", url=url)
            if connected:
                return texts.phrase(connected.language, "telegram_only_notifications", url=url)
            return texts.phrase(language, "telegram_not_connected", url=url)

    def _bot(self) -> telegram.Telegram:
        """A client for the bot, made again when an admin gives it another token."""
        token = self._settings.telegram_token
        assert token
        key = (token.get_secret_value(), self._settings.telegram_api)
        if self._telegram is None or self._telegram[0] != key:
            self._telegram = (key, telegram.Telegram(*key))
            self._telegram_offset = None
        return self._telegram[1]

    async def _letters(
        self, db: AsyncSession, sent: str = "emailed_at"
    ) -> list[list[Notification]]:
        """Unread notifications that nobody was emailed about yet, one list for each email.

        With sent="telegrammed_at", the same for Telegram messages.
        """
        waiting = (
            select(Notification)
            .options(joinedload(Notification.user), *with_details())
            .where(
                getattr(Notification, sent).is_(None),
                Notification.read_at.is_(None),
                Notification.created_at < func.now() - READING_TIME,
                Notification.created_at > func.now() - TOO_OLD_TO_EMAIL,
            )
            .order_by(Notification.created_at)
            .with_for_update(skip_locked=True, of=Notification)
        )
        is_request = Notification.kind == NotificationKind.REQUEST_NEW
        letters = [[one] for one in await db.scalars(waiting.where(~is_request).limit(50))]

        # Requests from the community come in one email a day at most, however many there are.
        earlier = aliased(Notification)
        had_one_today = exists().where(
            earlier.user_id == Notification.user_id,
            earlier.kind == NotificationKind.REQUEST_NEW,
            getattr(earlier, sent) > func.now() - timedelta(days=1),
        )
        still_open = exists().where(
            ItemRequest.id == Notification.request_id, ItemRequest.closed_at.is_(None)
        )
        requests = await db.scalars(
            waiting.where(is_request, ~had_one_today, still_open).limit(200)
        )
        for_one_person: dict[object, list[Notification]] = {}
        for notification in requests:
            for_one_person.setdefault(notification.user_id, []).append(notification)
        return letters + list(for_one_person.values())

    # Tidying up

    async def clean_up(self) -> None:
        today = datetime.now(self._settings.time_zone).date()
        async with self._db.begin() as db:
            await db.execute(
                update(Loan)
                .where(Loan.status == LoanStatus.REQUESTED, Loan.ends_on < today)
                .values(status=LoanStatus.EXPIRED, finished_at=func.now())
            )
        async with self._db.begin() as db:
            await delete_unsaved(db, self._photos, KEEP_UNSAVED)
            await db.execute(
                delete(Suggestion).where(
                    Suggestion.item_id.is_(None),
                    Suggestion.reported_at.is_(None),
                    Suggestion.created_at < func.now() - KEEP_UNSAVED,
                )
            )
            await db.execute(
                delete(Notification).where(
                    Notification.created_at < func.now() - timedelta(days=90)
                )
            )


def _unchanged(item: Item) -> ColumnElement[bool]:
    """Its owner may have changed it while the AI service was thinking."""
    return and_(
        Item.id == item.id,
        Item.title == item.title,
        Item.description == item.description,
        Item.other_names == item.other_names,
    )


def _meaning(item: Item, uses: str | None) -> str:
    """What the search model reads. Tested in this form, see docs/search.md."""
    more = uses or item.description[:500]
    return ". ".join(part for part in (item.title, item.other_names, more) if part)


def _join(phrases: Sequence[str], separator: str, leave_out: str = "") -> str:
    """The phrases on one line, without repeats."""
    lines = [" ".join(phrase.split()) for phrase in phrases]
    different = {line.casefold(): line for line in lines if line}
    different.pop(leave_out.casefold(), None)
    return separator.join(different.values())[:300]


def _wants_email(notification: Notification) -> bool:
    user = notification.user
    return bool(_wants(notification, "email") and user.email and user.can_email)


def _wants(notification: Notification, channel: str) -> bool:
    """Whether the person wants to hear about this kind of thing by email or Telegram."""
    about = "loans" if notification.loan_id else "requests"
    return bool(getattr(notification.user, f"{channel}_{about}"))
