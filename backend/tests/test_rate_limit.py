"""Rate-limiting tests for auth endpoints."""

from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from app.config.settings import get_settings
from app.core.rate_limit import (
    login_ip_limiter,
    login_limiter,
    register_ip_limiter,
    register_limiter,
)
from app.database import session as db_session
from app.main import app


@pytest.fixture(autouse=True)
def _reset_limiters():
    login_limiter.reset()
    login_ip_limiter.reset()
    register_limiter.reset()
    register_ip_limiter.reset()
    yield
    login_limiter.reset()
    login_ip_limiter.reset()
    register_limiter.reset()
    register_ip_limiter.reset()


def test_login_rate_limit_429_and_isolation(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_rl.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    db_session.configure_engine(db_url)

    with TestClient(app) as client:
        reg1 = client.post(
            "/api/auth/register",
            json={"email": "rl1@test.pk", "password": "StrongPassword123!", "full_name": "RL One"},
        )
        assert reg1.status_code == 201
        reg2 = client.post(
            "/api/auth/register",
            json={"email": "rl2@test.pk", "password": "StrongPassword123!", "full_name": "RL Two"},
        )
        assert reg2.status_code == 201

        for _ in range(8):
            bad = client.post("/api/auth/login", json={"email": "rl1@test.pk", "password": "WrongPassword!"})
            assert bad.status_code == 401

        blocked = client.post("/api/auth/login", json={"email": "rl1@test.pk", "password": "WrongPassword!"})
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers

        # Different email still succeeds
        ok = client.post("/api/auth/login", json={"email": "rl2@test.pk", "password": "StrongPassword123!"})
        assert ok.status_code == 200
