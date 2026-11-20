from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # App
    APP_NAME: str = "FastAPI AWS Cloud Demo"
    APP_ENV: str = "production"
    DEBUG: bool = False
    PORT: int = 8000
    SECRET_KEY: str = "temporary-secret-key-replace-in-env"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 1 day

    # AWS RDS PostgreSQL
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/app_db"

    # AWS S3 & CloudFront CDN (Authentication uses EC2 IAM Role automatically)
    AWS_REGION: str = "us-east-1"
    AWS_S3_BUCKET_NAME: str = "demo-media-bucket"
    CDN_DOMAIN: Optional[str] = None  # e.g. https://d111111abcdef8.cloudfront.net

    @property
    def formatted_cdn_domain(self) -> Optional[str]:
        if not self.CDN_DOMAIN:
            return None
        domain = self.CDN_DOMAIN.strip().rstrip("/")
        if not domain.startswith("http://") and not domain.startswith("https://"):
            domain = f"https://{domain}"
        return domain

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
