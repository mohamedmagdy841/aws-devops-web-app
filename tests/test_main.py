from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app, lifespan


def test_app_metadata():
    """Verify application metadata and OpenAPI config."""
    assert app.title == settings.APP_NAME
    assert app.version == "1.0.0"


def test_health_check_healthy(client: TestClient):
    """Verify /api/health returns ok status when database is reachable."""
    mock_engine = MagicMock()
    mock_conn = AsyncMock()
    mock_connect_cm = AsyncMock()
    mock_connect_cm.__aenter__.return_value = mock_conn
    mock_connect_cm.__aexit__.return_value = None
    mock_engine.connect.return_value = mock_connect_cm

    with patch("app.main.engine", mock_engine):
        response = client.get("/api/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert "s3_bucket" in data
    assert "cdn_enabled" in data


def test_health_check_unhealthy(client: TestClient):
    """Verify /api/health returns degraded status when database is unreachable."""
    mock_engine = MagicMock()
    mock_engine.connect.side_effect = ConnectionRefusedError("DB connection refused")

    with patch("app.main.engine", mock_engine):
        response = client.get("/api/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "degraded"
    assert "unhealthy (ConnectionRefusedError)" in data["database"]


def test_root_endpoint_file_exists(client: TestClient):
    """Verify / serves static/index.html when file is present."""
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")


def test_root_endpoint_file_missing(client: TestClient):
    """Verify fallback message is returned when static/index.html is missing."""
    with patch.object(Path, "exists", return_value=False):
        response = client.get("/")

    assert response.status_code == 200
    assert "static/index.html not found" in response.json()["message"]


def test_login_page_file_exists(client: TestClient):
    """Verify /login serves static/login.html when file is present."""
    response = client.get("/login")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")


def test_login_page_file_missing(client: TestClient):
    """Verify fallback message is returned when static/login.html is missing."""
    with patch.object(Path, "exists", return_value=False):
        response = client.get("/login")

    assert response.status_code == 200
    assert "static/login.html not found" in response.json()["message"]


def test_cors_headers_present(client: TestClient):
    """Verify CORS middleware responds with correct access control headers."""
    response = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_static_files_served(client: TestClient):
    """Verify static files mounted under /static are accessible."""
    response = client.get("/static/css/style.css")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_lifespan_initialization_and_cleanup():
    """Verify lifespan context manager creates tables on startup and disposes engine on shutdown."""
    mock_engine = MagicMock()
    mock_conn = AsyncMock()
    mock_begin_cm = AsyncMock()
    mock_begin_cm.__aenter__.return_value = mock_conn
    mock_begin_cm.__aexit__.return_value = None
    mock_engine.begin.return_value = mock_begin_cm
    mock_engine.dispose = AsyncMock()

    with patch("app.main.engine", mock_engine):
        async with lifespan(app):
            mock_begin_cm.__aenter__.assert_awaited_once()
            mock_conn.run_sync.assert_awaited_once()

        mock_engine.dispose.assert_awaited_once()
