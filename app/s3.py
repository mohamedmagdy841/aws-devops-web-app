from pathlib import Path
from typing import Optional, Tuple
import uuid
import boto3
from botocore.client import Config

from app.config import settings


def get_s3_client():
    """
    Returns boto3 S3 client configured with SigV4 signature version.
    Uses the standard AWS credential chain (EC2 IAM Role, ECS Task Role,
    or AWS CLI credentials). No static credentials in code.
    """
    return boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        config=Config(signature_version="s3v4")
    )


def generate_unique_key(filename: str) -> Tuple[str, str]:
    """Generate collision-resistant filename and S3 key."""
    ext = Path(filename).suffix.lower()
    random_id = uuid.uuid4().hex
    safe_filename = f"{random_id}{ext}"
    s3_key = f"media/{safe_filename}"
    return safe_filename, s3_key


def get_canonical_s3_url(s3_key: str) -> str:
    """Return the permanent canonical S3 URL."""
    bucket = settings.AWS_S3_BUCKET_NAME
    if not bucket:
        return f"/uploads/{Path(s3_key).name}"
    return f"https://{bucket}.s3.{settings.AWS_REGION}.amazonaws.com/{s3_key}"


def generate_presigned_url(
    s3_key: str,
    expiration: int = 3600,
    http_method: str = "get_object",
    content_type: Optional[str] = None
) -> str:
    """
    Generate an AWS SigV4 presigned URL for secure, time-limited access.
    Default method is 'get_object' (read/download) with 1 hour expiration.
    Allows private S3 buckets (Block Public Access enabled) to be accessed securely.
    """
    bucket = settings.AWS_S3_BUCKET_NAME
    if not bucket:
        return f"/uploads/{Path(s3_key).name}"

    s3 = get_s3_client()
    params = {"Bucket": bucket, "Key": s3_key}
    if content_type and http_method == "put_object":
        params["ContentType"] = content_type

    try:
        url = s3.generate_presigned_url(
            ClientMethod=http_method,
            Params=params,
            ExpiresIn=expiration
        )
        return url
    except Exception:
        # Fallback to canonical URL if presigning cannot be computed
        return get_canonical_s3_url(s3_key)


def generate_presigned_upload_url(
    filename: str,
    content_type: str,
    expiration: int = 900
) -> Tuple[str, str, str]:
    """
    Generate an S3 presigned PUT URL for direct client-to-S3 uploads.
    Reduces EC2 CPU/RAM and bandwidth usage by bypassing the web server.

    Returns:
        (saved_filename, s3_key, presigned_put_url)
    """
    saved_filename, s3_key = generate_unique_key(filename)
    bucket = settings.AWS_S3_BUCKET_NAME
    if not bucket:
        raise ValueError("AWS_S3_BUCKET_NAME is not configured.")

    s3 = get_s3_client()
    presigned_put_url = s3.generate_presigned_url(
        ClientMethod="put_object",
        Params={
            "Bucket": bucket,
            "Key": s3_key,
            "ContentType": content_type
        },
        ExpiresIn=expiration
    )
    return saved_filename, s3_key, presigned_put_url


async def upload_file_to_storage(
    file_bytes: bytes,
    filename: str,
    content_type: str
) -> Tuple[str, str, str, str, str]:
    """
    Uploads file directly to Amazon S3 via the instance's IAM Role,
    generates a time-limited presigned GET URL and CloudFront CDN URL.

    Returns:
        (saved_filename, s3_key, presigned_url, canonical_s3_url, cdn_url)
    """
    saved_filename, s3_key = generate_unique_key(filename)
    bucket = settings.AWS_S3_BUCKET_NAME

    if not bucket:
        raise ValueError(
            "AWS_S3_BUCKET_NAME is not configured. Create an S3 bucket and set the parameter to enable media uploads."
        )

    s3 = get_s3_client()
    s3.put_object(
        Bucket=bucket,
        Key=s3_key,
        Body=file_bytes,
        ContentType=content_type,
    )

    # Canonical permanent S3 URL (for database storage)
    canonical_s3_url = get_canonical_s3_url(s3_key)

    # Time-limited SigV4 presigned GET URL (1 hour)
    presigned_url = generate_presigned_url(s3_key=s3_key, expiration=3600)

    # CloudFront CDN URL (if configured; fallback to presigned S3 URL)
    if settings.formatted_cdn_domain:
        cdn_url = f"{settings.formatted_cdn_domain}/{s3_key}"
    else:
        cdn_url = presigned_url

    return saved_filename, s3_key, presigned_url, canonical_s3_url, cdn_url


async def delete_file_from_storage(s3_key: str) -> None:
    """Deletes an object from Amazon S3."""
    bucket = settings.AWS_S3_BUCKET_NAME
    if not bucket:
        return
    s3 = get_s3_client()
    s3.delete_object(Bucket=bucket, Key=s3_key)
