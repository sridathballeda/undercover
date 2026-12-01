import pytest
from fastapi.testclient import TestClient

from agent import api
from backend import db
from backend.main import app


@pytest.fixture(autouse=True)
def fresh_backend(tmp_path, monkeypatch):
    """Point the agent at the real backend in this process, on its own database."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "undercover.db"))
    db.seed()
    monkeypatch.setattr(api, "backend", lambda: TestClient(app))
    monkeypatch.setattr(api, "RETRY_DELAY", 0)


@pytest.fixture
def client():
    return TestClient(app)
