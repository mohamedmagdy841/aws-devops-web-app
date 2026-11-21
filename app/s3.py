from pathlib import Path
from typing import Tuple
import uuid
import boto3

from app.config import settings


def get_s3_client():
    """
    Returns boto3 S3 client using the standard AWS credential chain
    (EC2 IAM Role / ECS Task Role). No static credentials needed.
    """
    return boto3.client("s3", region_name=settings.AWS_REGION)


def generate_unique_key(filename: str) -> Tuple[str, str]:
    """Generate collision-resistant filename and S3 key."""
    ext = Path(filename).suffix.lower()
    random_id = uuid.uuid4().hex
    safe_filename = f"{random_id}{ext}"
    s3_key = f"media/{safe_filename}"
    return safe_filename, s3_key


async def upload_file_to_storage(file_bytes: bytes, filename: str, content_type: str) -> Tuple[str, str, str, str]:
    """
    Uploads file directly to Amazon S3 via the instance's IAM Role,
    and returns origin S3 and CloudFront CDN URLs.
    """
    saved_filename, s3_key = generate_unique_key(filename)
    bucket = settings.AWS_S3_BUCKET_NAME

    if not bucket:
        raise ValueError("AWS_S3_BUCKET_NAME is not configured. Create an S3 bucket and set the parameter to enable media uploads.")

    s3 = get_s3_client()
    s3.put_object(
        Bucket=bucket,
        Key=s3_key,
        Body=file_bytes,
        ContentType=content_type,
    )

    # Origin S3 URL
    s3_url = f"https://{bucket}.s3.{settings.AWS_REGION}.amazonaws.com/{s3_key}"

    # CloudFront CDN URL (if configured; fallback to S3 URL)
    if settings.formatted_cdn_domain:
        cdn_url = f"{settings.formatted_cdn_domain}/{s3_key}"
    else:
        cdn_url = s3_url

    return saved_filename, s3_key, s3_url, cdn_url


async def delete_file_from_storage(s3_key: str) -> None:
    """Deletes an object from Amazon S3."""
    s3 = get_s3_client()
    s3.delete_object(Bucket=settings.AWS_S3_BUCKET_NAME, Key=s3_key)
