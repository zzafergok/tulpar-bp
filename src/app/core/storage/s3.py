import aioboto3

from app.core.config import S3Settings


class S3Storage:
    """Async S3-compatible presigned URL generator via aioboto3."""

    def __init__(self, settings: S3Settings) -> None:
        self._settings = settings
        self._session = aioboto3.Session()

    async def presign_upload(self, key: str, content_type: str, expires_in: int = 300) -> str:
        """Issue a short-lived presigned PUT URL for uploading object key."""
        async with self._session.client(
            "s3",
            endpoint_url=self._settings.endpoint_url,
            region_name=self._settings.region,
            aws_access_key_id=self._settings.access_key.get_secret_value(),
            aws_secret_access_key=self._settings.secret_key.get_secret_value(),
        ) as client:
            url: str = await client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self._settings.bucket,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=expires_in,
            )
            return url

    async def presign_download(self, key: str, expires_in: int = 300) -> str:
        """Issue a short-lived presigned GET URL for downloading object key."""
        async with self._session.client(
            "s3",
            endpoint_url=self._settings.endpoint_url,
            region_name=self._settings.region,
            aws_access_key_id=self._settings.access_key.get_secret_value(),
            aws_secret_access_key=self._settings.secret_key.get_secret_value(),
        ) as client:
            url: str = await client.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self._settings.bucket,
                    "Key": key,
                },
                ExpiresIn=expires_in,
            )
            return url
