from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class UserLogin(BaseModel):
    username: str
    password: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    is_admin: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MediaResponse(BaseModel):
    id: int
    filename: str
    original_filename: str
    content_type: str
    file_size: int
    s3_key: str
    s3_url: str  # Presigned GET URL (secure, time-limited viewing/downloading)
    canonical_s3_url: Optional[str] = None  # Permanent S3 origin reference
    cdn_url: str  # CloudFront CDN edge URL (or presigned URL fallback)
    uploaded_by: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PresignedUploadRequest(BaseModel):
    filename: str
    content_type: str
    file_size: Optional[int] = None


class PresignedUploadResponse(BaseModel):
    upload_url: str
    s3_key: str
    filename: str
    expires_in: int


class PresignedCompleteRequest(BaseModel):
    filename: str
    original_filename: str
    content_type: str
    file_size: int
    s3_key: str


class PresignedUrlResponse(BaseModel):
    media_id: int
    s3_key: str
    presigned_url: str
    expires_in: int


class HealthResponse(BaseModel):
    status: str
    database: str
    s3_bucket: Optional[str]
    cdn_enabled: bool
