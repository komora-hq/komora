from typing import Any

import pytest
from conftest import Browser, picture

from komora.items.storage import storage
from komora.photos_to_s3 import main
from komora.settings import Settings


async def test_photos_are_copied_from_the_folder(
    olena: Browser, settings: Settings, bucket: dict[str, Any]
) -> None:
    added = await olena.http.post("/api/photos", files={"file": ("photo.jpg", picture())})
    name = f"{added.json()['id']}-large.webp"
    with_bucket = settings.model_copy(update=bucket)
    s3 = storage(with_bucket)
    s3.prepare()
    assert s3.read(name) is None

    main(with_bucket)
    assert s3.read(name) == (settings.photo_dir / name).read_bytes()

    with pytest.raises(SystemExit, match="KOMORA_S3_BUCKET is empty"):
        main(settings)
