"""Upload size limit and audio format validation tests."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.config.settings import get_settings
from app.database import session as db_session
from app.main import app


def test_upload_size_limits_and_wav_validation(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_limits.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("MAX_CV_SIZE_MB", "1")
    monkeypatch.setenv("MAX_AUDIO_MB", "1")
    get_settings.cache_clear()
    db_session.configure_engine(db_url)

    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={"email": "limits@test.pk", "password": "StrongPassword123!", "full_name": "Limit User"},
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 1. Oversized CV (> 1 MB) -> 413
        big_pdf = b"%PDF-1.4\n" + (b"0" * (1024 * 1024 + 100))
        res_cv = client.post(
            "/api/resumes/upload",
            headers=headers,
            files={"file": ("big.pdf", big_pdf, "application/pdf")},
        )
        assert res_cv.status_code == 413

        # Create a session for audio tests
        sess_res = client.post(
            "/api/interviews/generate",
            headers=headers,
            json={
                "job_role": "Backend Engineer",
                "experience_level": "entry",
                "interview_type": "technical",
                "difficulty": "easy",
                "language_preference": "en",
                "duration_minutes": 10,
                "num_questions": 2,
                "text_only_mode": True,
            },
        )
        assert sess_res.status_code == 200
        session_id = sess_res.json()["session_id"]

        # 2. Oversized audio (> 1 MB) -> 413
        big_audio = b"RIFF" + (b"\x00" * (1024 * 1024 + 100))
        res_audio_big = client.post(
            "/api/interviews/transcribe",
            headers=headers,
            data={"session_id": session_id, "language_mode": "en"},
            files={"audio": ("big.wav", big_audio, "audio/wav")},
        )
        assert res_audio_big.status_code == 413

        # 3. Non-WAV bytes -> 415
        res_non_wav = client.post(
            "/api/interviews/transcribe",
            headers=headers,
            data={"session_id": session_id, "language_mode": "en"},
            files={"audio": ("fake.wav", b"NOT_A_WAV_FILE_BYTES", "audio/wav")},
        )
        assert res_non_wav.status_code == 415
