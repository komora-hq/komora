"""Photos of items. Each upload is redrawn, so that nothing hidden in the file is kept."""

import asyncio
import warnings
from collections.abc import Sequence
from datetime import timedelta
from io import BytesIO
from typing import Annotated
from typing import Literal
from uuid import UUID
from uuid import uuid7

from fastapi import APIRouter
from fastapi import File
from fastapi import Request
from fastapi import Response
from fastapi import UploadFile
from PIL import Image
from PIL import ImageOps
from pillow_heif import register_heif_opener
from sqlalchemy import delete
from sqlalchemy import exists
from sqlalchemy import func
from sqlalchemy import literal
from sqlalchemy import or_
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from komora.auth.sessions import CurrentUser
from komora.auth.sessions import is_admin
from komora.db import Db
from komora.errors import ApiError
from komora.errors import ErrorCode
from komora.errors import Problem
from komora.fields import PhotoInfo
from komora.items.access import visible_to
from komora.items.cards import photo_info
from komora.items.storage import Storage
from komora.limits import use_upload
from komora.models import Item
from komora.models import Loan
from komora.models import Photo
from komora.models import Suggestion

register_heif_opener()  # The format iPhones save photos in.

router = APIRouter(
    tags=["photos"], responses={status: {"model": Problem} for status in (401, 404, 413, 429)}
)

SIZES = {"large": 1600, "small": 480}
"""The longest side of each file we keep, in pixels."""
FOR_AI = 768
"""The sides of the copies that an AI service gets, in pixels. Larger ones cost more to read."""
AI_PHOTOS = 3
"""How many of an item's photos the AI service gets. More rarely help, and each one costs."""
MAX_BYTES = 25 * 1024 * 1024
MAX_PIXELS = 60_000_000
MAX_UNSAVED = 20
"""How many photos someone can upload in a day without saving the item they belong to."""
KEEP_UNSAVED = timedelta(days=30)
"""How long we keep those, and what the AI service wrote about them, to see where it was wrong."""

_two_at_a_time = asyncio.Semaphore(2)
"""Large photos take a lot of memory while they are redrawn."""


def redraw(data: bytes) -> tuple[dict[str, bytes], int, int]:
    """Turn an upload into our own files. Location, camera and other hidden details are left out."""
    files = {}
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP", "HEIF")) as original:
            # Phones take JPEGs of up to 200 megapixels, but those can be read at a smaller size.
            original.draft("RGB", (SIZES["large"], SIZES["large"]))
            if original.width * original.height > MAX_PIXELS:
                raise ValueError("too many pixels")
            colours = original.info.get("icc_profile")
            image = ImageOps.exif_transpose(original)
            image = image.convert("RGBA" if image.has_transparency_data else "RGB")
    for size, longest_side in SIZES.items():
        image.thumbnail((longest_side, longest_side), Image.Resampling.LANCZOS)
        if size == "large":
            width, height = image.size
        file = BytesIO()
        image.save(file, "WEBP", quality=80, icc_profile=colours, exif=b"", xmp=b"")
        files[size] = file.getvalue()
    return files, width, height


def copy_for_ai(data: bytes) -> bytes:
    """Turn one of our files into a JPEG, because not every AI service can read WebP.

    All are squares, because Ollama scrambles photos of different shapes. The docs repository
    explains it in ollama-scrambled-images.md.
    """
    with Image.open(BytesIO(data), formats=("WEBP",)) as photo:
        image = photo.convert("RGBA")
    on_white = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image).convert("RGB")
    square = ImageOps.pad(on_white, (FOR_AI, FOR_AI), Image.Resampling.LANCZOS, "white")
    file = BytesIO()
    square.save(file, "JPEG", quality=85)
    return file.getvalue()


def file_name(photo_id: UUID, size: str, *, saved: bool = True) -> str:
    """Photos wait in a folder of their own until the item they belong to is saved."""
    return f"{'' if saved else 'unsaved/'}{photo_id}-{size}.webp"


async def read_file(storage: Storage, photo_id: UUID, size: str) -> bytes | None:
    for saved in (True, False):  # Most photos that people look at belong to an item.
        data = await asyncio.to_thread(storage.read, file_name(photo_id, size, saved=saved))
        if data is not None:
            return data
    return None


async def keep_files(storage: Storage, photo_ids: Sequence[UUID]) -> None:
    """Move the photos of an item that is being saved to those of the other items.

    Do this before saving the item, so that people can try again after a failure.
    """

    async def keep(photo_id: UUID, size: str) -> None:
        data = await read_file(storage, photo_id, size)
        if data is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        await asyncio.to_thread(storage.save, file_name(photo_id, size), data)
        await asyncio.to_thread(storage.remove, file_name(photo_id, size, saved=False))

    await asyncio.gather(*(keep(photo_id, size) for photo_id in photo_ids for size in SIZES))


async def remove_files(storage: Storage, photo_ids: Sequence[UUID]) -> None:
    """Do this before saving that the photos are gone, so that a failure changes nothing."""
    for photo_id in photo_ids:
        for size in SIZES:
            for saved in (True, False):
                await asyncio.to_thread(storage.remove, file_name(photo_id, size, saved=saved))


async def delete_unsaved(db: AsyncSession, storage: Storage, older_than: timedelta) -> int:
    """Delete the photos whose item was not saved in that time. Returns how many there were."""
    deleted = await db.scalars(
        delete(Photo)
        .where(Photo.item_id.is_(None), Photo.created_at < func.now() - older_than)
        .returning(Photo.id)
    )
    photo_ids = deleted.all()
    await remove_files(storage, photo_ids)
    return len(photo_ids)


@router.post("/photos", status_code=201)
async def upload_photo(
    request: Request, file: Annotated[UploadFile, File()], user: CurrentUser, db: Db
) -> PhotoInfo:
    """Keep a photo for the item it belongs to, which is saved later."""
    unsaved = select(func.count()).where(
        Photo.owner_id == user.id,
        Photo.item_id.is_(None),
        Photo.created_at > func.now() - timedelta(days=1),
    )
    if (await db.scalar(unsaved) or 0) >= MAX_UNSAVED:
        raise ApiError(409, ErrorCode.TOO_MANY_PHOTOS)
    await use_upload(db, user, request.app.state.live.settings)
    await db.commit()  # Redrawing takes a moment, so let others use this connection.

    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ApiError(413, ErrorCode.PHOTO_TOO_BIG)
    async with _two_at_a_time:
        try:
            files, width, height = await asyncio.to_thread(redraw, data)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombWarning) as error:
            raise ApiError(422, ErrorCode.PHOTO_UNREADABLE) from error

    photo = Photo(id=uuid7(), owner_id=user.id, width=width, height=height)
    db.add(photo)
    await db.commit()  # First, so that half an upload is known too, and can be deleted.
    for size, content in files.items():
        name = file_name(photo.id, size, saved=False)
        await asyncio.to_thread(request.app.state.photos.save, name, content)
    return photo_info(photo)


@router.delete("/photos/{photo_id}", status_code=204)
async def delete_photo(request: Request, photo_id: UUID, user: CurrentUser, db: Db) -> None:
    """Take back an upload. The photos of a saved item go when its owner saves it without them."""
    deleted = await db.scalar(
        delete(Photo)
        .where(Photo.id == photo_id, Photo.owner_id == user.id, Photo.item_id.is_(None))
        .returning(Photo.id)
    )
    if not deleted:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    await remove_files(request.app.state.photos, [photo_id])
    await db.commit()


@router.get("/photos/{photo_id}/{size}", response_class=Response)
async def get_photo(
    request: Request, photo_id: UUID, size: Literal["small", "large"], user: CurrentUser, db: Db
) -> Response:
    allowed = await db.scalar(
        select(
            exists().where(
                Photo.id == photo_id,
                or_(
                    Photo.owner_id == user.id,
                    exists().where(Item.id == Photo.item_id, visible_to(user.id)),
                    # Also in the list of what they borrowed before.
                    exists().where(Loan.item_id == Photo.item_id, Loan.borrower_id == user.id),
                    # Admins see what the AI service was shown, to judge what it wrote.
                    literal(is_admin(user, request.app.state.live.settings))
                    & exists().where(
                        Suggestion.photos.any_() == Photo.id,
                        or_(
                            Suggestion.reported_at.is_not(None),
                            Suggestion.created_at > func.now() - KEEP_UNSAVED,
                        ),
                    ),
                ),
            )
        )
    )
    if not allowed:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    await db.commit()  # Reading the file may take a moment, so let others use this connection.
    data = await read_file(request.app.state.photos, photo_id, size)
    if data is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    # The file never changes, but only this person's browser may keep it.
    headers = {"Cache-Control": "private, max-age=31536000, immutable"}
    return Response(data, media_type="image/webp", headers=headers)
