import os
import uuid
from pathlib import Path
from typing import Tuple
import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings

# Directory for local fallback when AWS S3 is not yet configured
LOCAL_UPLOADS_DIR = Path("uploads")
LOCAL_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


def get_s3_client():
    """Initializes and returns a boto3 S3 client with configured credentials if present."""
    kwargs = {"region_name": settings.AWS_REGION}
    if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
        kwargs["aws_access_key_id"] = settings.AWS_ACCESS_KEY_ID
        kwargs["aws_secret_access_key"] = settings.AWS_SECRET_ACCESS_KEY
    return boto3.client("s3", **kwargs)


def generate_unique_key(filename: str) -> Tuple[str, str]:
    """Generate a collision-resistant filename and S3 key."""
    ext = Path(filename).suffix.lower()
    random_id = uuid.uuid4().hex
    safe_filename = f"{random_id}{ext}"
    s3_key = f"media/{safe_filename}"
    return safe_filename, s3_key


async def upload_file_to_storage(file_bytes: bytes, filename: str, content_type: str) -> Tuple[str, str, str, str]:
    """
    Uploads file to AWS S3 (or falls back to local storage if AWS credentials/bucket are not set),
    and computes the S3 direct URL and the CloudFront CDN URL.

    Returns:
        (saved_filename, s3_key, s3_url, cdn_url)
    """
    saved_filename, s3_key = generate_unique_key(filename)

    bucket = settings.AWS_S3_BUCKET_NAME
    has_aws_config = bool(bucket and (settings.AWS_ACCESS_KEY_ID or os.getenv("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI") or os.getenv("AWS_ROLE_ARN")))

    if has_aws_config:
        try:
            s3 = get_s3_client()
            s3.put_object(
                Bucket=bucket,
                Key=s3_key,
                Body=file_bytes,
                ContentType=content_type,
            )
            # S3 direct URL
            s3_url = f"https://{bucket}.s3.{settings.AWS_REGION}.amazonaws.com/{s3_key}"

            # CloudFront CDN URL (if configured, fallback to S3 URL)
            if settings.formatted_cdn_domain:
                cdn_url = f"{settings.formatted_cdn_domain}/{s3_key}"
            else:
                cdn_url = s3_url

            return saved_filename, s3_key, s3_url, cdn_url
        except (BotoCoreError, ClientError) as e:
            # If S3 fails or is not accessible during local testing, fall back to local disk
            print(f"[Storage Warning] S3 upload failed ({e}), falling back to local storage for local test.")

    # Local fallback for immediate testing before AWS S3 is provisioned
    local_path = LOCAL_UPLOADS_DIR / saved_filename
    with open(local_path, "wb") as f:
        f.write(file_bytes)

    # In local mode, represent S3 URL and CDN URL
    s3_url = f"/uploads/{saved_filename}"
    if settings.formatted_cdn_domain:
        cdn_url = f"{settings.formatted_cdn_domain}/{s3_key}"
    else:
        cdn_url = f"/uploads/{saved_filename}"

    return saved_filename, s3_key, s3_url, cdn_url


async def delete_file_from_storage(s3_key: str) -> None:
    """Delete an object from AWS S3 or local fallback."""
    if settings.AWS_S3_BUCKET_NAME:
        try:
            s3 = get_s3_client()
            s3.delete_object(Bucket=settings.AWS_S3_BUCKET_NAME, Key=s3_key)
            return
        except Exception as e:
            print(f"[Storage Warning] S3 delete failed ({e})")

    # Local fallback delete
    filename = Path(s3_key).name
    local_path = LOCAL_UPLOADS_DIR / filename
    if local_path.exists():
        try:
            local_path.unlink()
        except OSError:
            pass

