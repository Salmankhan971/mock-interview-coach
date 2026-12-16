"""WebSocket authentication and session-ownership tests."""

import asyncio
from pathlib import Path
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
import pytest

from app.config.settings import get_settings
from app.core.security import decode_access_token
from app.database import session as db_session
from app.main import app
from app.models.entities import InterviewSession


def test_websocket_authentication_and_ownership(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_ws.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    db_session.configure_engine(db_url)

    with TestClient(app) as client:
        reg_a = client.post(
            "/api/auth/register",
            json={"email": "wsa@test.pk", "password": "StrongPassword123!", "full_name": "User A"},
        )
        assert reg_a.status_code == 201
        token_a = reg_a.json()["access_token"]
        user_a_id = decode_access_token(token_a)["sub"]

        reg_b = client.post(
            "/api/auth/register",
            json={"email": "wsb@test.pk", "password": "StrongPassword123!", "full_name": "User B"},
        )
        assert reg_b.status_code == 201
        token_b = reg_b.json()["access_token"]

        async def _create_session() -> str:
            async with db_session.AsyncSessionLocal() as db:
                sess = InterviewSession(
                    user_id=user_a_id,
                    job_role="Backend Engineer",
                    interview_type="mixed",
                    difficulty="medium",
                    language_preference="bilingual",
                )
                db.add(sess)
                await db.commit()
                await db.refresh(sess)
                return sess.id

        session_id = asyncio.run(_create_session())

        # 1. No token -> rejected
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/ws/interviews/{session_id}") as ws:
                ws.receive_json()

        # 2. Invalid token -> rejected
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(
                f"/ws/interviews/{session_id}",
                headers={"Authorization": "Bearer not-a-valid-token"},
            ) as ws:
                ws.receive_json()

        # 3. Valid token of User B on User A's session -> rejected
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(
                f"/ws/interviews/{session_id}",
                headers={"Authorization": f"Bearer {token_b}"},
            ) as ws:
                ws.receive_json()

        # 4. Valid token of owner -> connected + ping/pong
        with client.websocket_connect(
            f"/ws/interviews/{session_id}",
            headers={"Authorization": f"Bearer {token_a}"},
        ) as ws:
            msg = ws.receive_json()
            assert msg == {"type": "connected", "session_id": session_id}
            ws.send_json({"type": "ping"})
            pong = ws.receive_json()
            assert pong == {"type": "pong", "session_id": session_id}
