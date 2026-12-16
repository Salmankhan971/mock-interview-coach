"""All 16 normalized SQLAlchemy ORM models compatible with SQLite and PostgreSQL."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def _uuid() -> str:
    return str(uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    profile: Mapped["UserProfile | None"] = relationship(back_populates="user", cascade="all, delete-orphan", uselist=False)
    resumes: Mapped[list["Resume"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    sessions: Mapped[list["InterviewSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    target_role: Mapped[str | None] = mapped_column(String(120))
    experience_level: Mapped[str] = mapped_column(String(32), default="entry")
    preferred_language: Mapped[str] = mapped_column(String(24), default="bilingual")
    data_retention_days: Mapped[int] = mapped_column(Integer, default=30)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    user: Mapped["User"] = relationship(back_populates="profile")


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    extraction_status: Mapped[str] = mapped_column(String(32), default="uploaded")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    user: Mapped["User"] = relationship(back_populates="resumes")
    extracted_data: Mapped["ExtractedCVData | None"] = relationship(back_populates="resume", cascade="all, delete-orphan", uselist=False)


class ExtractedCVData(Base):
    __tablename__ = "extracted_cv_data"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    resume_id: Mapped[str] = mapped_column(String(36), ForeignKey("resumes.id", ondelete="CASCADE"), unique=True, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    structured_json: Mapped[dict] = mapped_column(JSON, default=dict)
    analysis_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    used_ocr: Mapped[bool] = mapped_column(Boolean, default=False)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    user_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    resume: Mapped["Resume"] = relationship(back_populates="extracted_data")


class InterviewSession(Base):
    __tablename__ = "interview_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    resume_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    job_role: Mapped[str] = mapped_column(String(120), nullable=False)
    experience_level: Mapped[str] = mapped_column(String(32), default="entry")
    interview_type: Mapped[str] = mapped_column(String(32), default="mixed")
    difficulty: Mapped[str] = mapped_column(String(32), default="adaptive")
    language_preference: Mapped[str] = mapped_column(String(24), default="bilingual")
    duration_minutes: Mapped[int] = mapped_column(Integer, default=15)
    status: Mapped[str] = mapped_column(String(32), default="created", index=True)
    camera_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    microphone_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    camera_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    text_only_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    opening_prompt: Mapped[str] = mapped_column(Text, default="")
    overall_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="sessions")
    questions: Mapped[list["InterviewQuestion"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    answers: Mapped[list["InterviewAnswer"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    presentation_score: Mapped["PresentationScore | None"] = relationship(back_populates="session", cascade="all, delete-orphan", uselist=False)
    confidence_records: Mapped[list["ConfidenceRecord"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    report: Mapped["InterviewReport | None"] = relationship(back_populates="session", cascade="all, delete-orphan", uselist=False)
    improvement_plan: Mapped["ImprovementPlan | None"] = relationship(back_populates="session", cascade="all, delete-orphan", uselist=False)


class InterviewQuestion(Base):
    __tablename__ = "interview_questions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    question_ur: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(24), nullable=False)
    expected_concepts: Mapped[list] = mapped_column(JSON, default=list)
    evaluation_rubric: Mapped[dict] = mapped_column(JSON, default=dict)
    related_cv_skills: Mapped[list] = mapped_column(JSON, default=list)
    follow_up_instructions: Mapped[str] = mapped_column(Text, default="")

    session: Mapped["InterviewSession"] = relationship(back_populates="questions")


class InterviewAnswer(Base):
    __tablename__ = "interview_answers"
    __table_args__ = (
        Index("ix_answer_session_question", "session_id", "question_id", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("interview_questions.id", ondelete="CASCADE"), nullable=False)
    started_at_ms: Mapped[int] = mapped_column(Integer, default=0)
    ended_at_ms: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[bool] = mapped_column(Boolean, default=False)
    timeline_events: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    session: Mapped["InterviewSession"] = relationship(back_populates="answers")
    transcript: Mapped["Transcript | None"] = relationship(back_populates="answer", cascade="all, delete-orphan", uselist=False)
    speech_metric: Mapped["SpeechMetric | None"] = relationship(back_populates="answer", cascade="all, delete-orphan", uselist=False)
    evaluation: Mapped["AnswerEvaluation | None"] = relationship(back_populates="answer", cascade="all, delete-orphan", uselist=False)


class Transcript(Base):
    __tablename__ = "transcripts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    answer_id: Mapped[str] = mapped_column(String(36), ForeignKey("interview_answers.id", ondelete="CASCADE"), unique=True, nullable=False)
    original_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    english_translation: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_language: Mapped[str] = mapped_column(String(24), default="unknown")
    is_code_switched: Mapped[bool] = mapped_column(Boolean, default=False)
    preserved_technical_terms: Mapped[list] = mapped_column(JSON, default=list)
    flagged_for_review: Mapped[bool] = mapped_column(Boolean, default=False)

    answer: Mapped["InterviewAnswer"] = relationship(back_populates="transcript")
    segments: Mapped[list["LanguageSegmentRow"]] = relationship(back_populates="transcript", cascade="all, delete-orphan")


class LanguageSegmentRow(Base):
    __tablename__ = "language_segments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    transcript_id: Mapped[str] = mapped_column(String(36), ForeignKey("transcripts.id", ondelete="CASCADE"), index=True, nullable=False)
    segment_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer, default=0)
    end_ms: Mapped[int] = mapped_column(Integer, default=0)
    detected_language: Mapped[str] = mapped_column(String(24), nullable=False)
    technical_terms: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=0.85)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)

    transcript: Mapped["Transcript"] = relationship(back_populates="segments")


class SpeechMetric(Base):
    __tablename__ = "speech_metrics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    answer_id: Mapped[str] = mapped_column(String(36), ForeignKey("interview_answers.id", ondelete="CASCADE"), unique=True, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    speaking_duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    total_response_duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    words_per_minute: Mapped[float] = mapped_column(Float, default=0.0)
    speech_activity_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    long_pause_count: Mapped[int] = mapped_column(Integer, default=0)
    filler_counts: Mapped[dict] = mapped_column(JSON, default=dict)
    total_filler_words: Mapped[int] = mapped_column(Integer, default=0)
    repeated_phrases: Mapped[list] = mapped_column(JSON, default=list)
    suggestions: Mapped[list] = mapped_column(JSON, default=list)

    answer: Mapped["InterviewAnswer"] = relationship(back_populates="speech_metric")


class VisualObservation(Base):
    """Stores strictly non-biometric observable framing metrics — never raw video or embeddings."""

    __tablename__ = "visual_observations"
    __table_args__ = (
        Index("ix_visual_obs_session_ts", "session_id", "timestamp_ms"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    question_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    answer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("interview_answers.id", ondelete="CASCADE"), nullable=True)
    timestamp_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    face_visible: Mapped[bool] = mapped_column(Boolean, default=False)
    face_count: Mapped[int] = mapped_column(Integer, default=0)
    face_centered: Mapped[bool] = mapped_column(Boolean, default=False)
    face_partially_outside: Mapped[bool] = mapped_column(Boolean, default=False)
    approx_camera_gaze: Mapped[str] = mapped_column(String(32), default="unavailable")
    head_yaw_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    head_pitch_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    head_roll_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    shoulders_visible: Mapped[bool] = mapped_column(Boolean, default=False)
    shoulder_tilt_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    upper_body_distance_status: Mapped[str] = mapped_column(String(24), default="unavailable")
    brightness_luma: Mapped[float] = mapped_column(Float, default=0.0)
    quality_flags: Mapped[list] = mapped_column(JSON, default=list)
    capture_interval_ms: Mapped[int] = mapped_column(Integer, default=3000)
    face_features_json: Mapped[dict] = mapped_column(JSON, default=dict)
    body_features_json: Mapped[dict] = mapped_column(JSON, default=dict)
    prediction_metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class AnswerEvaluation(Base):
    __tablename__ = "answer_evaluations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    answer_id: Mapped[str] = mapped_column(String(36), ForeignKey("interview_answers.id", ondelete="CASCADE"), unique=True, nullable=False)
    rubric_applied: Mapped[str] = mapped_column(String(32), nullable=False)
    relevance: Mapped[float] = mapped_column(Float, nullable=False)
    technical_accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    completeness: Mapped[float] = mapped_column(Float, nullable=False)
    clarity: Mapped[float] = mapped_column(Float, nullable=False)
    structure: Mapped[float] = mapped_column(Float, nullable=False)
    feedback_json: Mapped[dict] = mapped_column(JSON, default=dict)
    evaluation_source: Mapped[str] = mapped_column(String(32), nullable=False)

    answer: Mapped["InterviewAnswer"] = relationship(back_populates="evaluation")


class PresentationScore(Base):
    __tablename__ = "presentation_scores"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("interview_sessions.id", ondelete="CASCADE"), unique=True, nullable=False)
    overall_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    visual_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    communication_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    components_json: Mapped[list] = mapped_column(JSON, default=list)
    final_breakdown_json: Mapped[dict] = mapped_column(JSON, default=dict)

    session: Mapped["InterviewSession"] = relationship(back_populates="presentation_score")


class ConfidenceRecord(Base):
    """Stores 3-second numerical posture, facial/gaze, and engagement feature records (never raw video or biometrics)."""

    __tablename__ = "confidence_records"
    __table_args__ = (
        UniqueConstraint("interview_session_id", "timestamp_ms", name="uq_conf_record_session_ts"),
        Index("ix_conf_record_session_ts", "interview_session_id", "timestamp_ms"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    interview_session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    question_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    answer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("interview_answers.id", ondelete="CASCADE"), nullable=True
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    timestamp_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    posture_features: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    facial_features: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    engagement_features: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    posture_label: Mapped[str] = mapped_column(String(48), default="unavailable", nullable=False)
    engagement_label: Mapped[str] = mapped_column(String(64), default="Not Assessed", nullable=False)
    estimated_presentation_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_version: Mapped[str] = mapped_column(String(64), default="observable-delivery-v1.0.0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    session: Mapped["InterviewSession"] = relationship(back_populates="confidence_records")


class InterviewReport(Base):
    __tablename__ = "interview_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("interview_sessions.id", ondelete="CASCADE"), unique=True, nullable=False)
    report_language: Mapped[str] = mapped_column(String(24), default="bilingual")
    report_json: Mapped[dict] = mapped_column(JSON, default=dict)
    pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    docx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    session: Mapped["InterviewSession"] = relationship(back_populates="report")


class ImprovementPlan(Base):
    __tablename__ = "improvement_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("interview_sessions.id", ondelete="CASCADE"), unique=True, nullable=False)
    strongest_areas: Mapped[list] = mapped_column(JSON, default=list)
    weakest_areas: Mapped[list] = mapped_column(JSON, default=list)
    days_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    session: Mapped["InterviewSession"] = relationship(back_populates="improvement_plan")


class ModelUsageLog(Base):
    __tablename__ = "model_usage_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("interview_sessions.id", ondelete="SET NULL"), nullable=True)
    task_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    source: Mapped[str] = mapped_column(String(48), nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
