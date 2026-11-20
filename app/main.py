from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import settings
from app.database import Base, engine
from app.routers import auth, media
from app.schemas import HealthResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: initialize database tables if they do not exist."""
    async with engine.begin() as conn:
        # Ensures schema exists alongside Alembic migrations
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    description="AWS Cloud Deployment Demo App (CodePipeline, CodeBuild, CodeDeploy, S3, CloudFront CDN, RDS, ECR)",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.DEBUG else None,
    redoc_url=None,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount local uploads directory for development fallback
uploads_dir = Path("uploads")
uploads_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=uploads_dir), name="uploads")

# Mount static assets (CSS, JS, images)
static_dir = Path("static")
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Include API routers
app.include_router(auth.router)
app.include_router(media.router)


@app.get("/api/health", response_model=HealthResponse)
async def health_check():
    """
    AWS ALB / ECS health check endpoint verifying RDS database connectivity
    and S3/CDN configuration status.
    """
    db_status = "connected"
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as e:
        db_status = f"unhealthy ({type(e).__name__})"

    return HealthResponse(
        status="ok" if db_status == "connected" else "degraded",
        database=db_status,
        s3_bucket=settings.AWS_S3_BUCKET_NAME,
        cdn_enabled=bool(settings.CDN_DOMAIN),
    )


@app.get("/")
async def root():
    """Serve the main frontend dashboard."""
    index_file = Path("static/index.html")
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Welcome to FastAPI AWS Demo. static/index.html not found."}


@app.get("/login")
async def login_page():
    """Serve the login page."""
    login_file = Path("static/login.html")
    if login_file.exists():
        return FileResponse(login_file)
    return {"message": "static/login.html not found."}

