from typing import List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models import Media, User
from app.schemas import (
    MediaResponse,
    PresignedCompleteRequest,
    PresignedUploadRequest,
    PresignedUploadResponse,
    PresignedUrlResponse,
)
from app.s3 import (
    delete_file_from_storage,
    generate_presigned_upload_url,
    generate_presigned_url,
    get_canonical_s3_url,
    upload_file_to_storage,
)

router = APIRouter(prefix="/api/media", tags=["Media"])

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
    "image/svg+xml",
}
MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB


def to_media_response(item: Media, presigned_url: Optional[str] = None) -> MediaResponse:
    """
    Format a database Media entity into a MediaResponse schema with fresh
    presigned S3 GET URL and CloudFront CDN URL.
    """
    if not presigned_url:
        presigned_url = generate_presigned_url(item.s3_key, expiration=3600)

    # CloudFront CDN edge URL (if CDN is active, otherwise fallback to presigned S3 URL)
    if settings.formatted_cdn_domain:
        cdn_url = f"{settings.formatted_cdn_domain}/{item.s3_key}"
    else:
        cdn_url = presigned_url

    canonical_s3_url = item.s3_url
    if not canonical_s3_url or "?" in canonical_s3_url:
        canonical_s3_url = get_canonical_s3_url(item.s3_key)

    return MediaResponse(
        id=item.id,
        filename=item.filename,
        original_filename=item.original_filename,
        content_type=item.content_type,
        file_size=item.file_size,
        s3_key=item.s3_key,
        s3_url=presigned_url,
        canonical_s3_url=canonical_s3_url,
        cdn_url=cdn_url,
        uploaded_by=item.uploaded_by,
        created_at=item.created_at,
    )


@router.post("/upload", response_model=MediaResponse, status_code=status.HTTP_201_CREATED)
async def upload_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Upload an image to Amazon S3, compute CloudFront CDN URL,
    and persist metadata in AWS RDS PostgreSQL. Returns the item with an S3 presigned URL.
    """
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{file.content_type}'. Supported formats: JPEG, PNG, GIF, WebP, SVG."
        )

    file_bytes = await file.read()
    file_size = len(file_bytes)

    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty."
        )

    if file_size > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File exceeds maximum allowed size of {MAX_FILE_SIZE_BYTES // (1024 * 1024)}MB."
        )

    saved_filename, s3_key, presigned_url, canonical_s3_url, cdn_url = await upload_file_to_storage(
        file_bytes=file_bytes,
        filename=file.filename or "image.jpg",
        content_type=file.content_type,
    )

    media_record = Media(
        filename=saved_filename,
        original_filename=file.filename or "image.jpg",
        content_type=file.content_type,
        file_size=file_size,
        s3_key=s3_key,
        s3_url=canonical_s3_url,
        cdn_url=cdn_url,
        uploaded_by=current_user.id
    )

    db.add(media_record)
    await db.flush()
    await db.refresh(media_record)

    return to_media_response(media_record, presigned_url=presigned_url)


@router.get("", response_model=List[MediaResponse])
async def list_media(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List all media records stored in RDS, each dynamically decorated with a
    fresh, authenticated S3 presigned GET URL and CloudFront CDN URL.
    """
    stmt = select(Media).order_by(Media.created_at.desc())
    result = await db.execute(stmt)
    items = result.scalars().all()
    return [to_media_response(item) for item in items]


@router.get("/{media_id}/presigned-url", response_model=PresignedUrlResponse)
async def get_presigned_url_for_media(
    media_id: int,
    expires_in: int = Query(3600, ge=60, le=86400, description="URL expiration time in seconds (1 min to 24 hours)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Generate an on-demand fresh S3 presigned GET URL for a specific media item.
    """
    stmt = select(Media).where(Media.id == media_id)
    result = await db.execute(stmt)
    media_item = result.scalar_one_or_none()

    if not media_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media item not found."
        )

    url = generate_presigned_url(media_item.s3_key, expiration=expires_in)
    return PresignedUrlResponse(
        media_id=media_id,
        s3_key=media_item.s3_key,
        presigned_url=url,
        expires_in=expires_in,
    )


@router.post("/presigned-upload-url", response_model=PresignedUploadResponse)
async def create_presigned_upload_url(
    payload: PresignedUploadRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Generate an S3 presigned PUT URL allowing clients to upload large assets directly
    to Amazon S3 without routing traffic through the FastAPI server.
    """
    if payload.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{payload.content_type}'."
        )

    try:
        saved_filename, s3_key, upload_url = generate_presigned_upload_url(
            filename=payload.filename,
            content_type=payload.content_type,
            expiration=900  # 15 minutes to complete upload
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Could not generate presigned upload URL: {str(e)}"
        )

    return PresignedUploadResponse(
        upload_url=upload_url,
        s3_key=s3_key,
        filename=saved_filename,
        expires_in=900,
    )


@router.post("/presigned-complete", response_model=MediaResponse, status_code=status.HTTP_201_CREATED)
async def complete_presigned_upload(
    payload: PresignedCompleteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Confirm and register a media record in RDS after direct client-to-S3 upload.
    """
    canonical_s3_url = get_canonical_s3_url(payload.s3_key)
    presigned_url = generate_presigned_url(payload.s3_key, expiration=3600)

    if settings.formatted_cdn_domain:
        cdn_url = f"{settings.formatted_cdn_domain}/{payload.s3_key}"
    else:
        cdn_url = presigned_url

    media_record = Media(
        filename=payload.filename,
        original_filename=payload.original_filename,
        content_type=payload.content_type,
        file_size=payload.file_size,
        s3_key=payload.s3_key,
        s3_url=canonical_s3_url,
        cdn_url=cdn_url,
        uploaded_by=current_user.id
    )

    db.add(media_record)
    await db.flush()
    await db.refresh(media_record)

    return to_media_response(media_record, presigned_url=presigned_url)


@router.delete("/{media_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_media(
    media_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Delete a media item from RDS and from AWS S3 storage.
    """
    stmt = select(Media).where(Media.id == media_id)
    result = await db.execute(stmt)
    media_item = result.scalar_one_or_none()

    if not media_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media item not found."
        )

    # Delete from S3 storage
    await delete_file_from_storage(media_item.s3_key)

    # Delete record from database
    await db.delete(media_item)
    return None
