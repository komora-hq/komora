"""Where the files of photos are kept: in a folder on this server, or in an S3 bucket.

The files have the same names in both, so they can be moved from one to the other.
"""

import logging
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError
from botocore.exceptions import ClientError

from komora.settings import Settings

log = logging.getLogger(__name__)

type Storage = Folder | Bucket


class Folder:
    def __init__(self, path: Path) -> None:
        self._path = path

    def prepare(self) -> None:
        self._path.mkdir(parents=True, exist_ok=True)

    def save(self, name: str, data: bytes) -> None:
        file = self._path / name
        file.parent.mkdir(exist_ok=True)  # Someone may have deleted the folder to tidy up.
        file.write_bytes(data)

    def read(self, name: str) -> bytes | None:
        try:
            return (self._path / name).read_bytes()
        except FileNotFoundError:
            return None

    def remove(self, name: str) -> None:
        (self._path / name).unlink(missing_ok=True)


class Bucket:
    """In Amazon S3, MinIO or anything else that speaks S3. People never connect to it directly."""

    def __init__(self, bucket: str, settings: Settings) -> None:
        self._bucket = bucket
        secret = settings.s3_secret_key
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=secret.get_secret_value() if secret else None,
            config=Config(
                connect_timeout=5,
                read_timeout=20,
                retries={"mode": "standard"},
                # Not every S3-compatible storage has names like komora.storage.example.org.
                s3={"addressing_style": "path" if settings.s3_endpoint else "auto"},
                # Nor does every one know the newer checksums that Amazon's library adds.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )

    def prepare(self) -> None:
        """Create the bucket if it is missing. If that fails, everything but photos still works."""
        try:
            try:
                self._client.head_bucket(Bucket=self._bucket)
            except ClientError as error:
                if error.response["Error"]["Code"] != "404":
                    raise
                self._client.create_bucket(Bucket=self._bucket)
        except (BotoCoreError, ClientError) as error:
            log.error("Photos cannot be kept in the S3 bucket %s: %s", self._bucket, error)

    def save(self, name: str, data: bytes) -> None:
        self._client.put_object(Bucket=self._bucket, Key=name, Body=data, ContentType="image/webp")

    def read(self, name: str) -> bytes | None:
        try:
            data: bytes = self._client.get_object(Bucket=self._bucket, Key=name)["Body"].read()
        except self._client.exceptions.NoSuchKey:
            return None
        return data

    def remove(self, name: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=name)


def storage(settings: Settings) -> Storage:
    if settings.s3_bucket:
        return Bucket(settings.s3_bucket, settings)
    return Folder(settings.photo_dir)
