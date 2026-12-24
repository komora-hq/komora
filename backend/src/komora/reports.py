"""Make a page with photos and what the AI service wrote about them, to see where it was wrong.

It has everything from the last 30 days, also about things that were never saved, and every mistake
that people reported. Run it with: python -m komora.reports > reports.html
"""

import asyncio
import sys
from base64 import b64encode
from collections.abc import Sequence
from html import escape

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from komora.items.photos import KEEP_UNSAVED, read_file
from komora.items.storage import Storage, storage
from komora.models import Item, Suggestion
from komora.settings import Settings

PARTS = {"title": "Name", "description": "Description", "category_id": "Category"}

START = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy"
  content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>What the AI wrote about photos</title>
<style>
  :root { color-scheme: light dark; font: 1rem/1.5 system-ui, sans-serif }
  body { max-width: 80rem; margin: 2rem auto; padding: 0 1rem }
  article { display: flex; flex-wrap: wrap; gap: 1rem 2rem }
  article { padding: 1.5rem 0; border-top: 1px solid #8886 }
  article > div { flex: 1 1 20rem; overflow-wrap: anywhere }
  img { max-width: 100%; max-height: 13rem; border-radius: 0.5rem }
  p { margin: 0 0 1rem }
  dt { font-weight: 600 }
  dd { margin: 0; white-space: pre-line }
  dd + dt { margin-top: 0.75rem }
  blockquote { margin: 1rem 0; padding-left: 1rem; border-left: 3px solid; white-space: pre-line }
</style>
<h1>What the AI wrote about photos</h1>"""


async def main(settings: Settings) -> None:
    engine = create_async_engine(settings.database_url)
    async with AsyncSession(engine) as db:
        rows = await db.execute(
            select(Suggestion, *(getattr(Item, part) for part in PARTS))
            .outerjoin(Item, Item.id == Suggestion.item_id)
            .where(
                or_(
                    Suggestion.reported_at.is_not(None),
                    Suggestion.created_at > func.now() - KEEP_UNSAVED,
                )
            )
            .order_by(Suggestion.created_at.desc())
        )
        everything = rows.all()
    await engine.dispose()

    print(START)
    suggestions = [suggestion for suggestion, *_ in everything]
    print(
        f"<p>Descriptions: {len(suggestions)}."
        f" With a reported mistake: {sum(bool(each.reported_at) for each in suggestions)}."
        f" Never saved with a thing: {sum(not each.item_id for each in suggestions)}.</p>"
    )
    files = storage(settings)
    for suggestion, *now in everything:
        written_at = suggestion.created_at.astimezone(settings.time_zone)
        about = [f"{written_at:%Y-%m-%d %H:%M}", escape(suggestion.model)]
        about += ["never saved with a thing"] if not suggestion.item_id else []
        about += ["<mark>reported</mark>"] if suggestion.reported_at else []
        print("<article>")
        print(f"<div>{await _photos(files, suggestion)}</div>")
        print(f"<div><p>{', '.join(about)}</p>{_texts(suggestion, now)}</div>")
        print("</article>")


async def _photos(files: Storage, suggestion: Suggestion) -> str:
    found = [await read_file(files, photo_id, "small") for photo_id in suggestion.photos]
    shown = [
        f'<img alt="Photo" src="data:image/webp;base64,{b64encode(file).decode()}">'
        for file in found
        if file
    ]
    removed = len(found) - len(shown)
    return " ".join(shown) + (f"<p>Photos removed since: {removed}</p>" if removed else "")


def _texts(suggestion: Suggestion, now: Sequence[str | None]) -> str:
    """What the AI service wrote, what the item says now if that differs, and any comment."""
    lines = []
    for (part, name), text_now in zip(PARTS.items(), now, strict=True):
        written = getattr(suggestion, part)
        lines.append(f"<dt>{name}{' <mark>wrong</mark>' if part in suggestion.wrong else ''}</dt>")
        lines.append(f"<dd>{escape(written)}</dd>")
        if text_now is not None and text_now != written:  # None if it was never saved.
            lines.append(f"<dd>Now: {escape(text_now) or '<em>empty</em>'}</dd>")
    comment = f"<blockquote>{escape(suggestion.comment)}</blockquote>" if suggestion.comment else ""
    return f"<dl>{''.join(lines)}</dl>{comment}"


if __name__ == "__main__":
    if sys.stdout.isatty():
        sys.exit(
            "This makes a page to open in a browser. Save it to a file:\n"
            "docker compose exec app python -m komora.reports > reports.html"
        )
    asyncio.run(main(Settings()))
