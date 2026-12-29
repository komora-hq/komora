import shutil
from base64 import b64decode
from collections.abc import Iterator
from io import BytesIO
from typing import Any

import pytest
from ai_service import IN_PHOTOS
from ai_service import FakeAI
from conftest import Browser
from conftest import Join
from conftest import NewBrowser
from conftest import picture
from fastapi import FastAPI
from PIL import Image
from PIL.ExifTags import GPS
from PIL.ExifTags import IFD
from PIL.ExifTags import Base
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from komora import unsaved_photos
from komora.items.storage import Bucket
from komora.items.storage import Folder
from komora.items.storage import Storage
from komora.items.storage import storage
from komora.settings import Settings
from komora.worker import Worker


@pytest.fixture(autouse=True, params=["folder", "bucket"])
def photos(
    request: pytest.FixtureRequest, app: FastAPI, worker: Worker, settings: Settings
) -> Iterator[Storage]:
    """Everything here is tried with both ways to keep files."""
    folder = app.state.photos
    photos: Storage = folder
    if request.param == "bucket":
        photos = storage(settings.model_copy(update=request.getfixturevalue("bucket")))
        assert isinstance(photos, Bucket)
        photos.prepare()
    app.state.photos = worker._photos = photos
    yield photos
    app.state.photos = worker._photos = folder


async def count_photos(db: AsyncSession) -> int:
    count: int = await db.scalar(text("SELECT count(*) FROM photos"))
    return count


def places(photos: Storage, photo: Any) -> set[str]:
    """The folders that files of this photo are in. Those of items are not in one."""
    files = [f"{photo['id']}-{size}.webp" for size in ("small", "large")]
    return {folder for folder in ("", "unsaved/") for file in files if photos.read(folder + file)}


async def days_pass(db: AsyncSession, days: int) -> None:
    earlier = "UPDATE photos SET created_at = created_at - make_interval(days => :days)"
    await db.execute(text(earlier), {"days": days})
    await db.commit()


async def upload(browser: Browser, data: bytes) -> Any:
    response = await browser.http.post("/api/photos", files={"file": ("photo.jpg", data)})
    assert response.status_code == 201, response.text
    return response.json()


async def download(browser: Browser, photo: Any, size: str = "large") -> Image.Image:
    response = await browser.http.get(f"/api/photos/{photo['id']}/{size}")
    assert response.status_code == 200 and response.headers["content-type"] == "image/webp"
    assert response.headers["cache-control"].startswith("private")
    return Image.open(BytesIO(response.content))


def secret_photo() -> bytes:
    """Taken on its side, with a location, a camera and a serial number inside."""
    exif = Image.Exif()
    exif[Base.Orientation] = 6
    exif[Base.Make] = "SecretCamera"
    exif.get_ifd(IFD.GPSInfo)[GPS.GPSLatitude] = (50.0, 27.0, 0.0)
    return picture(400, 300, exif=exif, xmp=b"<x>SecretSerial</x>", comment=b"SecretComment")


async def test_hidden_details_are_removed(olena: Browser, photos: Storage) -> None:
    assert b"SecretCamera" in secret_photo() and b"SecretSerial" in secret_photo()
    photo = await upload(olena, secret_photo())
    assert (photo["width"], photo["height"]) == (300, 400)  # Turned the right way up.
    for size in ("small", "large"):
        kept = await download(olena, photo, size)
        assert kept.size == (300, 400)
        assert not kept.getexif() and set(kept.info) <= {"loop", "background", "timestamp"}
        data = photos.read(f"unsaved/{photo['id']}-{size}.webp")
        assert data and b"Secret" not in data and b"Exif" not in data and b"GPS" not in data


@pytest.mark.parametrize("format", ["JPEG", "PNG", "WEBP", "HEIF"])
async def test_formats(olena: Browser, format: str) -> None:
    photo = await upload(olena, picture(2000, 1000, format))
    assert (await download(olena, photo)).size == (1600, 800)
    assert (await download(olena, photo, "small")).size == (480, 240)


async def test_seeing_through_stays_possible(olena: Browser) -> None:
    file = BytesIO()
    Image.new("RGBA", (40, 40), (255, 0, 0, 0)).save(file, "PNG")
    assert (await download(olena, await upload(olena, file.getvalue()))).mode == "RGBA"


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"<svg onload='alert(1)'/>",
        picture()[:300],
        picture(format="GIF"),
        picture(9000, 9000, "PNG"),
    ],
    ids=["empty", "not a photo", "cut short", "another format", "too many pixels"],
)
async def test_unusable_files_are_refused(olena: Browser, db: AsyncSession, data: bytes) -> None:
    response = await olena.http.post("/api/photos", files={"file": ("photo.jpg", data)})
    assert response.status_code == 422 and response.json() == {"code": "photo_unreadable"}
    assert await count_photos(db) == 0


async def test_very_large_files_are_refused(olena: Browser) -> None:
    data = b"\xff\xd8" + b"0" * (25 * 1024 * 1024)
    response = await olena.http.post("/api/photos", files={"file": ("photo.jpg", data)})
    assert response.status_code == 413 and response.json() == {"code": "photo_too_big"}


async def test_only_people_who_see_the_item_see_its_photos(
    olena: Browser, neighbour: Browser, new_browser: Any, browser: Browser
) -> None:
    photo = await upload(olena, picture())
    path = f"/api/photos/{photo['id']}/small"
    assert (await neighbour.http.get(path)).status_code == 404  # Not part of an item yet.
    await olena.add_item("Ladder", photos=[photo["id"]])
    assert (await neighbour.http.get(path)).status_code == 200
    outsider = new_browser()
    await outsider.sign_in("Outsider")
    assert (await outsider.http.get(path)).status_code == 404
    assert (await browser.http.get(path)).status_code == 401


async def test_photos_wait_apart_until_their_item_is_saved(
    olena: Browser, photos: Storage, worker: Worker, db: AsyncSession
) -> None:
    first, second, unused = [await upload(olena, picture()) for _ in range(3)]
    await days_pass(db, 29)  # They left the form open.
    await worker.clean_up()
    item = await olena.add_item("Ladder", photos=[first["id"]])
    assert [places(photos, photo) for photo in (first, second)] == [{""}, {"unsaved/"}]

    ids = [first["id"], second["id"]]
    fields = {"title": "Ladder", "category_id": "tools", "communities": [], "photos": ids}
    await olena.http.put(f"/api/items/{item['id']}", json=fields)
    assert [places(photos, photo) for photo in (first, second)] == [{""}, {""}]
    assert places(photos, unused) == {"unsaved/"}
    for photo in (first, second, unused):
        await download(olena, photo)


async def test_uploads_can_be_taken_back(
    olena: Browser, neighbour: Browser, photos: Storage, db: AsyncSession
) -> None:
    unwanted, used = await upload(olena, picture()), await upload(olena, picture())
    await olena.add_item("Ladder", photos=[used["id"]])
    for browser, photo in ((neighbour, unwanted), (olena, used)):
        assert (await browser.http.delete(f"/api/photos/{photo['id']}")).status_code == 404
    assert (await olena.http.delete(f"/api/photos/{unwanted['id']}")).status_code == 204
    assert [places(photos, photo) for photo in (unwanted, used)] == [set(), {""}]
    assert await count_photos(db) == 1


async def test_photos_keep_their_order_and_go_when_removed(olena: Browser, photos: Storage) -> None:
    a, b, c = [(await upload(olena, picture(width=width)))["id"] for width in (10, 20, 30)]
    item = await olena.add_item("Ladder", photos=[c, a, b])
    assert [photo["id"] for photo in item["photos"]] == [c, a, b]
    assert item["photo"]["id"] == c
    fields = {"title": "Ladder", "category_id": "tools", "communities": [], "photos": [b, c]}
    changed = (await olena.http.put(f"/api/items/{item['id']}", json=fields)).json()
    assert [photo["id"] for photo in changed["photos"]] == [b, c]
    assert photos.read(f"{b}-large.webp") and photos.read(f"{b}-small.webp")
    assert not photos.read(f"{a}-large.webp") and not photos.read(f"{a}-small.webp")
    await olena.http.delete(f"/api/items/{item['id']}")
    left = [f"{photo}-{size}.webp" for photo in (b, c) for size in ("small", "large")]
    assert not any(photos.read(file) for file in left)


async def test_trouble_with_the_storage_changes_nothing(
    olena: Browser, photos: Storage, monkeypatch: pytest.MonkeyPatch
) -> None:
    photo = await upload(olena, picture())
    item = await olena.add_item("Ladder", photos=[photo["id"]])

    def fail(name: str) -> None:
        raise ConnectionError

    with monkeypatch.context() as trouble:
        trouble.setattr(photos, "remove", fail)
        with pytest.raises(ConnectionError):
            await olena.http.delete(f"/api/items/{item['id']}")
    assert (await olena.get(f"/items/{item['id']}"))["photos"] == [photo]
    await download(olena, photo)


async def test_saving_can_be_tried_again_after_trouble_with_the_storage(
    olena: Browser, photos: Storage, monkeypatch: pytest.MonkeyPatch
) -> None:
    photo = await upload(olena, picture())

    def fail(name: str) -> None:
        raise ConnectionError

    with monkeypatch.context() as trouble:
        trouble.setattr(photos, "remove", fail)
        with pytest.raises(ConnectionError):
            await olena.add_item("Ladder", photos=[photo["id"]])
    assert await olena.get("/items") == []
    await download(olena, photo)
    await olena.add_item("Ladder", photos=[photo["id"]])
    assert places(photos, photo) == {""}


async def test_unsaved_photos_may_be_deleted_by_hand(
    olena: Browser, photos: Storage, settings: Settings
) -> None:
    photo = await upload(olena, picture())
    for size in ("small", "large"):
        photos.remove(f"unsaved/{photo['id']}-{size}.webp")
    if isinstance(photos, Folder):
        shutil.rmtree(settings.photo_dir / "unsaved")
    fields = {"title": "Ladder", "category_id": "tools", "communities": [], "photos": [photo["id"]]}
    assert (await olena.http.post("/api/items", json=fields)).status_code == 404
    await olena.add_item("Ladder", photos=[(await upload(olena, picture()))["id"]])


async def test_nobody_can_use_someone_elses_photo(olena: Browser, neighbour: Browser) -> None:
    free, used = await upload(olena, picture()), await upload(olena, picture())
    await olena.add_item("Ladder", photos=[used["id"]])
    for photo in (free, used):
        fields = {
            "title": "Mine",
            "category_id": "tools",
            "communities": [],
            "photos": [photo["id"]],
        }
        assert (await neighbour.http.post("/api/items", json=fields)).status_code == 404
    assert await neighbour.get("/items") == []


async def test_unsaved_photos_are_deleted_after_a_month(
    olena: Browser, worker: Worker, db: AsyncSession, photos: Storage
) -> None:
    old, used = await upload(olena, picture()), await upload(olena, picture())
    await olena.add_item("Ladder", photos=[used["id"]])
    await days_pass(db, 31)
    new = await upload(olena, picture())
    await worker.clean_up()
    assert [places(photos, photo) for photo in (old, new, used)] == [set(), {"unsaved/"}, {""}]
    assert await count_photos(db) == 2


async def test_unsaved_photos_are_deleted_by_a_command(
    olena: Browser,
    settings: Settings,
    db: AsyncSession,
    photos: Storage,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(unsaved_photos, "storage", lambda _: photos)
    old, used = await upload(olena, picture()), await upload(olena, picture())
    await olena.add_item("Ladder", photos=[used["id"]])
    await days_pass(db, 2)
    new = await upload(olena, picture())

    await unsaved_photos.main(settings, delete_them=False)
    assert "never saved with a thing: 1\nTo delete them" in capsys.readouterr().out
    assert places(photos, old) == {"unsaved/"}
    await unsaved_photos.main(settings, delete_them=True)
    assert capsys.readouterr().out.endswith("never saved with a thing: 1\n")
    assert [places(photos, photo) for photo in (old, new, used)] == [set(), {"unsaved/"}, {""}]
    assert await count_photos(db) == 2


async def test_half_an_upload_is_deleted_too(
    olena: Browser,
    settings: Settings,
    db: AsyncSession,
    photos: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(unsaved_photos, "storage", lambda _: photos)
    saved: list[str] = []
    save = photos.save

    def save_one(name: str, data: bytes) -> None:
        if saved:
            raise ConnectionError
        save(name, data)
        saved.append(name)

    monkeypatch.setattr(photos, "save", save_one)
    with pytest.raises(ConnectionError):
        await upload(olena, picture())
    assert photos.read(saved[0])
    await days_pass(db, 2)
    await unsaved_photos.main(settings, delete_them=True)
    assert not photos.read(saved[0])


def test_a_bucket_that_cannot_be_reached_is_reported(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    away = {
        "s3_bucket": "komora",
        "s3_endpoint": "http://127.0.0.1:1",
        "s3_access_key": "komora",
        "s3_secret_key": SecretStr("secret-key"),
    }
    storage(settings.model_copy(update=away)).prepare()
    assert "Photos cannot be kept in the S3 bucket komora" in caplog.text


async def test_unsaved_uploads_are_limited(olena: Browser, db: AsyncSession) -> None:
    for _ in range(20):
        await upload(olena, picture())
    response = await olena.http.post("/api/photos", files={"file": ("photo.jpg", picture())})
    assert response.status_code == 409 and response.json() == {"code": "too_many_photos"}
    await days_pass(db, 2)
    await upload(olena, picture())


def shown_to(ai: FakeAI) -> list[Image.Image]:
    """The photos in the last question to the AI service."""
    pictures: list[Image.Image] = []
    for part in ai.shown[-1]["messages"][-1]["content"][1:]:
        kind, data = part["image_url"]["url"].split(",")
        assert kind == "data:image/jpeg;base64"
        assert b"Secret" not in b64decode(data)
        pictures.append(Image.open(BytesIO(b64decode(data))))
    return pictures


async def test_form_is_filled_in_from_photos(olena: Browser, ai: FakeAI) -> None:
    photos = [await upload(olena, data) for data in (picture(2000, 1000), secret_photo())]
    question = {"photos": [photo["id"] for photo in photos], "language": "uk"}
    filled_in = await olena.post("/items/suggestion", 200, **question, title="Драбина, 5 м")
    assert filled_in == {
        "id": filled_in["id"],
        "title": "Драбина",
        "description": "Складана, з алюмінію.",
        "category_id": "tools",
        "reported": False,
    }
    [asked] = ai.shown
    assert asked["reasoning_effort"] == "none"
    wish = asked["messages"][-1]["content"][0]["text"]
    assert wish == "Write in Ukrainian. The owner calls it: Драбина, 5 м"
    assert len(shown_to(ai)) == 2

    ai.sees = IN_PHOTOS | {"name": "Драбина " * 20}
    question["photos"] = [(await upload(olena, picture()))["id"]]
    assert len((await olena.post("/items/suggestion", 200, **question))["title"]) <= 100


async def test_the_same_photos_are_described_once(olena: Browser, ai: FakeAI) -> None:
    question = {"photos": [(await upload(olena, picture()))["id"]], "language": "uk"}
    first = await olena.post("/items/suggestion", 200, **question)
    ai.sees = IN_PHOTOS | {"name": "Стрем'янка"}
    again = await olena.post("/items/suggestion", 200, **(question | {"language": "en"}))
    assert again == first and len(ai.shown) == 1


async def test_ai_gets_at_most_three_photos(olena: Browser, ai: FakeAI) -> None:
    photos = [(await upload(olena, picture()))["id"] for _ in range(5)]
    await olena.post("/items/suggestion", 200, photos=photos, language="en")
    assert len(shown_to(ai)) == 3
    # The other two were not looked at, so asking about them is a new question.
    await olena.post("/items/suggestion", 200, photos=photos[3:], language="en")
    assert len(ai.shown) == 2


async def test_ai_gets_whole_photos_on_white_squares(olena: Browser, ai: FakeAI) -> None:
    see_through = BytesIO()
    Image.new("RGBA", (40, 30), (0, 0, 0, 0)).save(see_through, "PNG")
    files = [picture(2000, 1000), picture(300, 400), see_through.getvalue()]
    photos = [(await upload(olena, data))["id"] for data in files]
    await olena.post("/items/suggestion", 200, photos=photos, language="en")
    shown = shown_to(ai)
    assert [image.size for image in shown] == [(768, 768)] * 3
    middle, top, left = (384, 384), (384, 150), (75, 384)
    white = [
        {place for place in (middle, top, left) if image.getpixel(place) == (255, 255, 255)}
        for image in shown
    ]
    assert white == [{top}, {left}, {middle, top, left}]


async def test_only_your_own_photos_are_analysed(
    olena: Browser, neighbour: Browser, ai: FakeAI
) -> None:
    photo = await upload(olena, picture())
    await olena.add_item("Драбина", photos=[photo["id"]])  # Now the neighbour sees it too.
    question = {"photos": [photo["id"]], "language": "en"}
    assert await neighbour.refused("/items/suggestion", 404, **question) == "not_found"
    assert not ai.shown
    await olena.post("/items/suggestion", 200, **question)


async def test_photos_that_the_ai_cannot_describe(olena: Browser, ai: FakeAI) -> None:
    question = {"photos": [(await upload(olena, picture()))["id"]], "language": "en"}

    async def refused() -> bool:
        reason = await olena.refused("/items/suggestion", 422, **question)
        return reason == "photos_unclear"

    ai.sees = IN_PHOTOS | {"name": "", "description": ""}
    assert await refused()
    ai.sees = IN_PHOTOS | {"category": "boats"}
    assert await refused()
    ai.nonsense = True
    assert await refused()
    ai.nonsense, ai.down = False, True
    assert await refused()


async def test_without_a_model_that_sees_photos(
    olena: Browser, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert (await olena.get("/session"))["photo_suggestions"]
    monkeypatch.setattr(app.state.live.ai, "photo_model", None)
    assert not (await olena.get("/session"))["photo_suggestions"]
    question = {"photos": [(await upload(olena, picture()))["id"]], "language": "en"}
    assert await olena.refused("/items/suggestion", 404, **question) == "not_found"


async def test_only_people_who_belong_can_ask_the_ai(
    join: Join,
    new_browser: NewBrowser,
    ai: FakeAI,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stranger = new_browser()
    await stranger.sign_in("Stranger", email="stranger@example.org", email_verified=False)
    await join("Stranger", stranger)
    question = {"photos": [(await upload(stranger, picture()))["id"]], "language": "en"}
    assert await stranger.refused("/items/suggestion", 403, **question) == "email_unconfirmed"

    loner = new_browser()
    await loner.sign_in("Loner", email="loner@example.org", email_verified=True)
    own = {"photos": [(await upload(loner, picture()))["id"]], "language": "en"}
    assert await loner.refused("/items/suggestion", 403, **own) == "community_needed"
    await join("Loner", loner)
    await loner.http.patch("/api/me", json={"contacts": {}})
    assert await loner.refused("/items/suggestion", 409, **own) == "contacts_needed"
    assert not ai.shown

    # Without a mail server, no address can be confirmed, so that is not asked for.
    live = app.state.live
    monkeypatch.setattr(live, "settings", live.settings.model_copy(update={"smtp_host": None}))
    await stranger.post("/items/suggestion", 200, **question)
