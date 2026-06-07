"""S3 upload service.

Per design §2.6: deterministic, dedup-aligned, collision-free key scheme:
    s3_key = f"invoices/{file_hash}{ext}"

S3-FIRST policy (design §5.2): if the put fails, the pipeline must NOT create
a DB row and must NOT call OpenAI. We raise `S3UploadError` so the pipeline
can map it to a 502 response.
"""
from datetime import datetime, timezone

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings


class S3UploadError(Exception):
    """Raised when the raw file cannot be persisted to S3."""


def _build_client():
    return boto3.client(
        's3',
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_S3_REGION_NAME,
    )


def upload_to_s3(
    file_bytes: bytes,
    filename: str,
    file_hash: str,
    ext: str,
    content_type: str,
) -> str:
    """Upload raw bytes to S3 and return the deterministic object key.

    Raises `S3UploadError` on any failure — the pipeline maps this to HTTP 502
    and does NOT create an Invoice row nor call OpenAI (S3-first policy).
    """
    s3_key = f"invoices/{file_hash}{ext}"
    uploaded_at = datetime.now(timezone.utc).isoformat()

    try:
        client = _build_client()
        client.put_object(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME,
            Key=s3_key,
            Body=file_bytes,
            ContentType=content_type,
            Metadata={
                'filename': filename,
                'uploaded': uploaded_at,
            },
        )
    except (BotoCoreError, ClientError) as exc:
        raise S3UploadError(f"Failed to upload file to S3: {exc}") from exc

    return s3_key
