from typing import Any

import pytest
from conftest import Browser
from conftest import picture

from komora.items.storage import storage
from komora.photos_to_s3 import main
from komora.settings import Settings


async def test_photos_are_copied_from_the_folder(
    olena: Browser, settings: Settings, bucket: dict[str, Any]
) -> None:
    ids = []
    for _ in range(2):
        added = await olena.http.post("/api/photos", files={"file": ("photo.jpg", picture())})
        ids.append(added.json()["id"])
    await olena.add_item("Ladder", photos=[ids[0]])
    names = [f"{ids[0]}-large.webp", f"unsaved/{ids[1]}-large.webp"]
    with_bucket = settings.model_copy(update=bucket)
    s3 = storage(with_bucket)
    s3.prepare()
    assert [s3.read(name) for name in names] == [None, None]

    main(with_bucket)
    for name in names:
        assert s3.read(name) == (settings.photo_dir / name).read_bytes()

    with pytest.raises(SystemExit, match="KOMORA_S3_BUCKET is empty"):
        main(settings)
