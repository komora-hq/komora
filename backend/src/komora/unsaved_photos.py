"""Count or delete the photos that people uploaded without ever saving the thing they belong to.

They are deleted by themselves after 30 days. This is for those who want to do that sooner.
Run it with: python -m komora.unsaved_photos [--delete]
"""

import argparse
import asyncio
from datetime import timedelta

from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.ext.asyncio import create_async_engine

from komora.items.photos import delete_unsaved
from komora.items.storage import storage
from komora.models import Photo
from komora.settings import Settings

AGE = timedelta(days=1)
"""Someone may still be filling in the form that newer photos belong to."""
WHICH = "photos that are more than a day old and were never saved with a thing"


async def main(settings: Settings, *, delete_them: bool) -> None:
    engine = create_async_engine(settings.database_url)
    async with AsyncSession(engine) as db, db.begin():
        if delete_them:
            print(f"Deleted {WHICH}: {await delete_unsaved(db, storage(settings), AGE)}")
        else:
            unsaved = Photo.item_id.is_(None), Photo.created_at < func.now() - AGE
            count = await db.scalar(select(func.count()).where(*unsaved))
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
