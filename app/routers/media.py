from typing import List
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Media, User
from app.schemas import MediaResponse
from app.s3 import delete_file_from_storage, upload_file_to_storage

router = APIRouter(prefix="/api/media", tags=["Media"])

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
    "image/svg+xml",
}
MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB


@router.post("/upload", response_model=MediaResponse, status_code=status.HTTP_201_CREATED)
async def upload_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Upload an image to AWS S3 (or local mock), compute CloudFront CDN URL,
    and persist metadata in AWS RDS PostgreSQL.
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

    saved_filename, s3_key, s3_url, cdn_url = await upload_file_to_storage(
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
        s3_url=s3_url,
        cdn_url=cdn_url,
        uploaded_by=current_user.id
    )

    db.add(media_record)
    await db.flush()
    await db.refresh(media_record)

    return media_record


@router.get("", response_model=List[MediaResponse])
async def list_media(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List all media stored in RDS with their S3 and CDN links.
    """
    stmt = select(Media).order_by(Media.created_at.desc())
    result = await db.execute(stmt)
    return result.scalars().all()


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

