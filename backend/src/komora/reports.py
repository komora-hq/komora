"""Show what people reported about the AI service's descriptions of their photos, newest last.

Run it with: python -m komora.reports
"""

import asyncio

from sqlalchemy import any_, exists, select
from sqlalchemy.ext.asyncio import create_async_engine

from komora.items.photos import file_name
from komora.models import Item, Photo, Suggestion
from komora.settings import Settings

PARTS = {"title": "name", "description": "description", "category_id": "category"}


async def main(settings: Settings) -> None:
    engine = create_async_engine(settings.database_url)
    async with engine.connect() as db:
        reports = await db.execute(
            select(
                Suggestion.__table__, *(getattr(Item, part).label(f"now_{part}") for part in PARTS)
            )
            .outerjoin(Item, Item.id == Suggestion.item_id)
            .where(Suggestion.reported_at.is_not(None))
            .order_by(Suggestion.reported_at)
        )
        rows = reports.all()
        photos_left = await db.execute(
            select(Photo.id, Photo.item_id).where(
                exists().where(
                    Suggestion.reported_at.is_not(None), Photo.id == any_(Suggestion.photos)
                )
            )
        )
        is_saved = {photo_id: item_id is not None for photo_id, item_id in photos_left}
    await engine.dispose()
    if not rows:
        print("Nobody has reported a mistake yet.")
    for report in rows:
        when = report.reported_at.astimezone(settings.time_zone)
        print(f"{when:%Y-%m-%d %H:%M}, {report.model}")
        for part, name in PARTS.items():
            print(f"  {name}: {getattr(report, part)}")
            if part in report.wrong:
                now = getattr(report, f"now_{part}")
                print("    is wrong" + (f", and now says: {now}" if now else ""))
        if report.comment:
            print("  They say: " + report.comment.replace("\n", "\n    "))
        photos = [
            file_name(id, "large", saved=is_saved[id]) for id in report.photos if id in is_saved
        ]
        print("  Photos: " + (", ".join(photos) or "removed since"))
        print()


if __name__ == "__main__":
    asyncio.run(main(Settings()))
