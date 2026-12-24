"""Photos of items. Each upload is redrawn, so that nothing hidden in the file is kept."""

import asyncio
import warnings
from io import BytesIO
from typing import Annotated, Literal
from uuid import UUID, uuid7

from fastapi import APIRouter, File, Request, Response, UploadFile
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from sqlalchemy import exists, func, or_, select

from komora.auth.sessions import CurrentUser
from komora.db import Db
from komora.errors import ApiError, ErrorCode, Problem
from komora.fields import PhotoInfo
from komora.items.access import visible_to
from komora.items.cards import photo_info
from komora.items.storage import Storage
from komora.models import Item, Loan, Photo

register_heif_opener()  # The format iPhones save photos in.

router = APIRouter(
    tags=["photos"], responses={status: {"model": Problem} for status in (401, 404, 413)}
)

SIZES = {"large": 1600, "small": 480}
"""The longest side of each file we keep, in pixels."""
FOR_AI = 1024
"""The longest side of the copies that an AI service gets. Small print can still be read."""
MAX_BYTES = 25 * 1024 * 1024
MAX_PIXELS = 60_000_000
MAX_PHOTOS = 6
"""How many photos an item can have."""
MAX_UNUSED = 20
"""How many photos someone can upload without saving the item they belong to."""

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
    """Turn one of our files into a JPEG, because not every AI service can read WebP."""
    with Image.open(BytesIO(data), formats=("WEBP",)) as photo:
        image = photo.convert("RGBA")
    image.thumbnail((FOR_AI, FOR_AI), Image.Resampling.LANCZOS)
    on_white = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image)
    file = BytesIO()
    on_white.convert("RGB").save(file, "JPEG", quality=85)
    return file.getvalue()


def file_name(photo_id: UUID, size: str) -> str:
    return f"{photo_id}-{size}.webp"


async def remove_files(storage: Storage, photo_ids: list[UUID]) -> None:
    """Do this before saving that the photos are gone, so that a failure changes nothing."""
    for photo_id in photo_ids:
        for size in SIZES:
            await asyncio.to_thread(storage.remove, file_name(photo_id, size))


@router.post("/photos", status_code=201)
async def upload_photo(
    request: Request, file: Annotated[UploadFile, File()], user: CurrentUser, db: Db
) -> PhotoInfo:
    """Keep a photo until the item it belongs to is saved."""
    unused = select(func.count()).where(Photo.owner_id == user.id, Photo.item_id.is_(None))
    if (await db.scalar(unused) or 0) >= MAX_UNUSED:
        raise ApiError(409, ErrorCode.TOO_MANY_PHOTOS)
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
    await db.commit()  # First, so that the worker tidies up if the files are only half saved.
    for size, content in files.items():
        await asyncio.to_thread(request.app.state.photos.save, file_name(photo.id, size), content)
    return photo_info(photo)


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
                ),
            )
        )
    )
    if not allowed:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    await db.commit()  # Reading the file may take a moment, so let others use this connection.
    data = await asyncio.to_thread(request.app.state.photos.read, file_name(photo_id, size))
    if data is None:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    # The file never changes, but only this person's browser may keep it.
    headers = {"Cache-Control": "private, max-age=31536000, immutable"}
    return Response(data, media_type="image/webp", headers=headers)
