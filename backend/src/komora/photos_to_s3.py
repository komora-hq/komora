"""Copy the photos in the folder to the S3 bucket, after it was added to the settings.

Run it with: python -m komora.photos_to_s3
"""

import sys

from komora.items.storage import Bucket
from komora.items.storage import Folder
from komora.items.storage import storage
from komora.settings import Settings


def main(settings: Settings) -> None:
    bucket = storage(settings)
    if not isinstance(bucket, Bucket):
        sys.exit("KOMORA_S3_BUCKET is empty, so there is nowhere to copy them to.")
    folder = Folder(settings.photo_dir)
    files = settings.photo_dir.rglob("*.webp")
    names = sorted(file.relative_to(settings.photo_dir).as_posix() for file in files)
    for name in names:
        data = folder.read(name)
        if data:  # Otherwise someone has just removed it.
            bucket.save(name, data)
    print(f"Copied {len(names)} files. The ones in the folder are no longer used.")


if __name__ == "__main__":
    main(Settings())
