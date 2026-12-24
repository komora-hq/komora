"""Count or delete the photos that people uploaded without ever saving the thing they belong to.

Run it with: python -m komora.unsaved_photos [--delete]
"""

import argparse
import asyncio
from datetime import timedelta

from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import create_async_engine

from komora.items.photos import remove_files
from komora.items.storage import storage
from komora.models import Photo
from komora.settings import Settings

AGE = timedelta(days=1)
"""Someone may still be filling in the form that newer photos belong to."""
WHICH = "photos that are more than a day old and were never saved with a thing"


async def main(settings: Settings, *, delete_them: bool) -> None:
    unsaved = and_(Photo.item_id.is_(None), Photo.created_at < func.now() - AGE)
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as db:
        if delete_them:
            deleted = await db.scalars(delete(Photo).where(unsaved).returning(Photo.id))
            photo_ids = deleted.all()
            await remove_files(storage(settings), photo_ids)
            print(f"Deleted {WHICH}: {len(photo_ids)}")
        else:
            count = await db.scalar(select(func.count()).where(unsaved))
            print(f"{WHICH.capitalize()}: {count}")
            if count:
                print("To delete them, add --delete.")
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        prog="python -m komora.unsaved_photos", description=f"Count {WHICH}."
    )
    parser.add_argument("--delete", action="store_true", help="delete them")
    asyncio.run(main(Settings(), delete_them=parser.parse_args().delete))
