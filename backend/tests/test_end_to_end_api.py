"""End-to-end FastAPI + SQLite integration test covering the complete 20-step user journey."""

from io import BytesIO
from pathlib import Path
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy import inspect

from app.config.settings import get_settings
from app.database import session as db_session
from app.main import app


def _build_sample_cv_pdf() -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    lines = [
        "Ali Raza",
        "ali.raza@example.com | +92-300-1234567",
        "Education",
        "BS Computer Science, FAST NUCES, 2020 - 2024",
        "Skills",
        "Python, Dart, SQL, Flutter, FastAPI, Docker, Machine Learning",
        "Projects",
        "Bilingual Mock Interview Coach",
        "- Built mobile UI in Flutter and async REST APIs in FastAPI with SQLite.",
    ]
    y = 750
    for ln in lines:
        c.drawString(50, y, ln)
        y -= 18
    c.save()
    return buf.getvalue()


def test_full_end_to_end_journey_and_privacy_controls(tmp_path: Path, monkeypatch):
    # Isolate DB and storage inside tmp_path
    db_file = tmp_path / "test_coach.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    db_session.configure_engine(db_url)

    with TestClient(app) as client:
        # Verify all 16 tables exist
        import asyncio

        async def _get_tables():
            async with db_session.engine.connect() as conn:
                return await conn.run_sync(lambda sync_conn: inspect(sync_conn).get_table_names())

        tables = asyncio.run(_get_tables())
        expected_16 = {
            "users", "user_profiles", "resumes", "extracted_cv_data",
            "interview_sessions", "interview_questions", "interview_answers",
            "transcripts", "language_segments", "speech_metrics",
            "visual_observations", "answer_evaluations", "presentation_scores",
            "interview_reports", "improvement_plans", "model_usage_logs",
        }
        assert expected_16.issubset(set(tables))

        # 1. Health & Auth
        assert client.get("/api/health").status_code == 200
        reg = client.post(
            "/api/auth/register",
            json={"email": "ali@test.pk", "password": "StrongPassword123!", "full_name": "Ali Raza"},
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Register second user to verify strict ownership isolation
        reg2 = client.post(
            "/api/auth/register",
            json={"email": "other@test.pk", "password": "StrongPassword123!", "full_name": "Other User"},
        )
        other_headers = {"Authorization": f"Bearer {reg2.json()['access_token']}"}

        # 2. Upload -> Extract -> Confirm -> Analyze CV
        up = client.post(
            "/api/resumes/upload",
            headers=headers,
            files={"file": ("ali_cv.pdf", _build_sample_cv_pdf(), "application/pdf")},
        )
        assert up.status_code == 200
        resume_id = up.json()["resume_id"]

        # Ownership check: other user cannot extract Ali's CV
        assert client.post("/api/resumes/extract", headers=other_headers, json={"resume_id": resume_id}).status_code == 404

        ext = client.post("/api/resumes/extract", headers=headers, json={"resume_id": resume_id})
        assert ext.status_code == 200
        structured_cv = ext.json()["structured_cv"]
        assert "Python" in structured_cv["programming_languages"]

        conf = client.post(
            "/api/resumes/confirm",
            headers=headers,
            json={"resume_id": resume_id, "confirmed_data": structured_cv},
        )
        assert conf.status_code == 200
        assert conf.json()["user_confirmed"] is True

        ana = client.post("/api/resumes/analyze", headers=headers, json={"resume_id": resume_id})
        assert ana.status_code == 200
        assert "Python" in ana.json()["analysis"]["technical_skill_list"]

        # 3. Generate Personalized Questions & Start with Explicit Consent
        gen = client.post(
            "/api/interviews/generate",
            headers=headers,
            json={
                "resume_id": resume_id,
                "job_role": "Flutter & Python Developer",
                "experience_level": "entry",
                "interview_type": "mixed",
                "duration_minutes": 9,
                "difficulty": "adaptive",
                "language_preference": "bilingual",
            },
        )
        assert gen.status_code == 200
        session_id = gen.json()["session_id"]
        questions = gen.json()["plan"]["questions"]
        assert len(questions) == 3

        # Missing consent must be rejected
        bad_start = client.post(
            "/api/interviews/start",
            headers=headers,
            json={
                "session_id": session_id,
                "consent": {"camera_consent": False, "microphone_consent": True, "camera_analysis_enabled": True},
            },
        )
        assert bad_start.status_code == 400

        start = client.post(
            "/api/interviews/start",
            headers=headers,
            json={
                "session_id": session_id,
                "consent": {"camera_consent": True, "microphone_consent": True, "camera_analysis_enabled": True},
            },
        )
        assert start.status_code == 200

        # 4. Submit bilingual answers + visual observations + speech metrics
        q1_id = questions[0]["question_id"]
        ans1 = client.post(
            "/api/interviews/answer",
            headers=headers,
            json={
                "session_id": session_id,
                "question_id": q1_id,
                "answer_start_ms": 1000,
                "answer_end_ms": 12000,
                "transcript_text": "Mera naam Ali hai aur main Flutter aur FastAPI projects par kaam karta hoon.",
                "language_mode": "bilingual",
            },
        )
        assert ans1.status_code == 200
        ans1_id = ans1.json()["answer_id"]
        assert ans1.json()["transcript"]["is_code_switched"] is True

        # Duplicate submission returns 409 Conflict
        dup = client.post(
            "/api/interviews/answer",
            headers=headers,
            json={
                "session_id": session_id,
                "question_id": q1_id,
                "answer_start_ms": 12500,
                "answer_end_ms": 14000,
                "transcript_text": "Duplicate",
            },
        )
        assert dup.status_code == 409

        sm_res = client.post(
            "/api/interviews/speech-metrics",
            headers=headers,
            json={
                "session_id": session_id,
                "answer_id": ans1_id,
                "transcript_text": "Mera naam Ali hai aur main Flutter aur FastAPI projects par kaam karta hoon.",
                "speaking_duration_ms": 9500,
                "total_duration_ms": 11000,
            },
        )
        assert sm_res.status_code == 200

        vis_res = client.post(
            "/api/interviews/visual-observations",
            headers=headers,
            json={
                "session_id": session_id,
                "question_id": q1_id,
                "answer_id": ans1_id,
                "observations": [
                    {
                        "timestamp_ms": 2000,
                        "face_visible": True,
                        "face_count": 1,
                        "face_centered": True,
                        "face_partially_outside": False,
                        "approx_camera_gaze": "toward_camera",
                        "shoulders_visible": True,
                        "shoulder_tilt_deg": 2.0,
                        "upper_body_distance_status": "good",
                        "brightness_luma": 135.0,
                        "quality_flags": [],
                    }
                ],
            },
        )
        assert vis_res.status_code == 200
        assert vis_res.json()["saved_count"] == 1

        # 5. Evaluate -> Complete -> Generate Report (JSON + PDF + DOCX)
        assert client.post("/api/interviews/evaluate", headers=headers, json={"session_id": session_id}).status_code == 200
        comp = client.post("/api/interviews/complete", headers=headers, json={"session_id": session_id})
        assert comp.status_code == 200
        assert comp.json()["final_scores"]["visual_status"] == "Assessed"

        rep = client.post(
            "/api/interviews/report",
            headers=headers,
            json={"session_id": session_id, "report_language": "bilingual"},
        )
        assert rep.status_code == 200
        assert len(rep.json()["improvement_plan"]["days"]) == 7

        pdf_dl = client.get(f"/api/interviews/{session_id}/report?format=pdf", headers=headers)
        assert pdf_dl.status_code == 200
        assert pdf_dl.headers["content-type"] == "application/pdf"
        assert pdf_dl.content.startswith(b"%PDF")

        docx_dl = client.get(f"/api/interviews/{session_id}/report?format=docx", headers=headers)
        assert docx_dl.status_code == 200

        # 6. History & Progress Dashboard
        hist = client.get("/api/interviews/history", headers=headers)
        assert hist.status_code == 200
        assert len(hist.json()["sessions"]) == 1

        prog = client.get("/api/dashboard/progress", headers=headers)
        assert prog.status_code == 200
        assert prog.json()["completed_interviews"] == 1

        # 7. User-controlled deletion
        assert client.delete(f"/api/interviews/{session_id}", headers=headers).status_code == 200
        assert client.delete(f"/api/resumes/{resume_id}", headers=headers).status_code == 200
        assert client.get("/api/interviews/history", headers=headers).json()["sessions"] == []
