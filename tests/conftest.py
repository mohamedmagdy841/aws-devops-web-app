import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> TestClient:
    """Synchronous test client for sending HTTP requests."""
    return TestClient(app, raise_server_exceptions=False)
