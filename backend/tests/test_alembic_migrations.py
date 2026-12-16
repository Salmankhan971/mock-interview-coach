"""Alembic baseline migration verification test."""

from pathlib import Path
import sqlite3
from alembic import command
from alembic.config import Config

from app.config.settings import get_settings


def test_alembic_upgrade_head_creates_all_tables(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()

    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(cfg, "head")

    conn = sqlite3.connect(db_file)
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    finally:
        conn.close()

    expected = {
        "users",
        "user_profiles",
        "resumes",
        "extracted_cv_data",
        "interview_sessions",
        "interview_questions",
        "interview_answers",
        "transcripts",
        "language_segments",
        "speech_metrics",
        "visual_observations",
        "answer_evaluations",
        "presentation_scores",
        "interview_reports",
        "improvement_plans",
        "model_usage_logs",
        "confidence_records",
    }
    assert expected.issubset(tables)
