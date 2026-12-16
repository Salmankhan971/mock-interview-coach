-- Initial schema reference (SQLite / PostgreSQL compatible) for all 16 Mock Interview Coach tables.
-- Note: SQLAlchemy Base.metadata.create_all() creates these tables automatically on startup;
-- this migration file documents the canonical DDL for PostgreSQL / Alembic deployment.

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS user_profiles (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    target_role VARCHAR(120),
    experience_level VARCHAR(32) DEFAULT 'entry',
    preferred_language VARCHAR(24) DEFAULT 'bilingual',
    data_retention_days INTEGER DEFAULT 30,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS resumes (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    filename VARCHAR(255) NOT NULL,
    storage_path VARCHAR(500) NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    page_count INTEGER NOT NULL,
    extraction_status VARCHAR(32) DEFAULT 'uploaded',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS extracted_cv_data (
    id VARCHAR(36) PRIMARY KEY,
    resume_id VARCHAR(36) NOT NULL UNIQUE REFERENCES resumes(id) ON DELETE CASCADE,
    raw_text TEXT NOT NULL,
    structured_json JSON NOT NULL,
    analysis_json JSON,
    used_ocr BOOLEAN DEFAULT FALSE,
    ocr_confidence FLOAT,
    user_confirmed BOOLEAN DEFAULT FALSE,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS interview_sessions (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    resume_id VARCHAR(36) REFERENCES resumes(id) ON DELETE SET NULL,
    job_role VARCHAR(120) NOT NULL,
    experience_level VARCHAR(32) DEFAULT 'entry',
    interview_type VARCHAR(32) DEFAULT 'mixed',
    difficulty VARCHAR(32) DEFAULT 'adaptive',
    language_preference VARCHAR(24) DEFAULT 'bilingual',
    duration_minutes INTEGER DEFAULT 15,
    status VARCHAR(32) DEFAULT 'created',
    camera_consent BOOLEAN DEFAULT FALSE,
    microphone_consent BOOLEAN DEFAULT FALSE,
    camera_enabled BOOLEAN DEFAULT FALSE,
    text_only_mode BOOLEAN DEFAULT FALSE,
    opening_prompt TEXT NOT NULL,
    overall_score FLOAT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE TABLE IF NOT EXISTS interview_questions (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    order_index INTEGER DEFAULT 0,
    question_text TEXT NOT NULL,
    question_ur TEXT,
    category VARCHAR(48) NOT NULL,
    difficulty VARCHAR(24) NOT NULL,
    expected_concepts JSON NOT NULL,
    evaluation_rubric JSON NOT NULL,
    related_cv_skills JSON NOT NULL,
    follow_up_instructions TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interview_answers (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    question_id VARCHAR(36) NOT NULL REFERENCES interview_questions(id) ON DELETE CASCADE,
    started_at_ms INTEGER DEFAULT 0,
    ended_at_ms INTEGER DEFAULT 0,
    skipped BOOLEAN DEFAULT FALSE,
    timeline_events JSON NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    UNIQUE(session_id, question_id)
);

CREATE TABLE IF NOT EXISTS transcripts (
    id VARCHAR(36) PRIMARY KEY,
    answer_id VARCHAR(36) NOT NULL UNIQUE REFERENCES interview_answers(id) ON DELETE CASCADE,
    original_transcript TEXT NOT NULL,
    normalized_transcript TEXT NOT NULL,
    english_translation TEXT,
    primary_language VARCHAR(24) DEFAULT 'unknown',
    is_code_switched BOOLEAN DEFAULT FALSE,
    preserved_technical_terms JSON NOT NULL,
    flagged_for_review BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS language_segments (
    id VARCHAR(36) PRIMARY KEY,
    transcript_id VARCHAR(36) NOT NULL REFERENCES transcripts(id) ON DELETE CASCADE,
    segment_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    start_ms INTEGER DEFAULT 0,
    end_ms INTEGER DEFAULT 0,
    detected_language VARCHAR(24) NOT NULL,
    technical_terms JSON NOT NULL,
    confidence FLOAT DEFAULT 0.85,
    needs_review BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS speech_metrics (
    id VARCHAR(36) PRIMARY KEY,
    answer_id VARCHAR(36) NOT NULL UNIQUE REFERENCES interview_answers(id) ON DELETE CASCADE,
    word_count INTEGER DEFAULT 0,
    speaking_duration_seconds FLOAT DEFAULT 0.0,
    total_response_duration_seconds FLOAT DEFAULT 0.0,
    words_per_minute FLOAT DEFAULT 0.0,
    speech_activity_percentage FLOAT DEFAULT 0.0,
    long_pause_count INTEGER DEFAULT 0,
    filler_counts JSON NOT NULL,
    total_filler_words INTEGER DEFAULT 0,
    repeated_phrases JSON NOT NULL,
    suggestions JSON NOT NULL
);

CREATE TABLE IF NOT EXISTS visual_observations (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    question_id VARCHAR(36),
    answer_id VARCHAR(36) REFERENCES interview_answers(id) ON DELETE CASCADE,
    timestamp_ms INTEGER NOT NULL,
    face_visible BOOLEAN DEFAULT FALSE,
    face_count INTEGER DEFAULT 0,
    face_centered BOOLEAN DEFAULT FALSE,
    approx_camera_gaze VARCHAR(32) DEFAULT 'unavailable',
    head_yaw_deg FLOAT,
    head_pitch_deg FLOAT,
    head_roll_deg FLOAT,
    shoulders_visible BOOLEAN DEFAULT FALSE,
    shoulder_tilt_deg FLOAT,
    brightness_luma FLOAT DEFAULT 0.0,
    quality_flags JSON NOT NULL
);

CREATE TABLE IF NOT EXISTS answer_evaluations (
    id VARCHAR(36) PRIMARY KEY,
    answer_id VARCHAR(36) NOT NULL UNIQUE REFERENCES interview_answers(id) ON DELETE CASCADE,
    rubric_applied VARCHAR(32) NOT NULL,
    relevance FLOAT NOT NULL,
    technical_accuracy FLOAT NOT NULL,
    completeness FLOAT NOT NULL,
    clarity FLOAT NOT NULL,
    structure FLOAT NOT NULL,
    feedback_json JSON NOT NULL,
    evaluation_source VARCHAR(32) NOT NULL
);

CREATE TABLE IF NOT EXISTS presentation_scores (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL UNIQUE REFERENCES interview_sessions(id) ON DELETE CASCADE,
    overall_score FLOAT,
    visual_score FLOAT,
    communication_score FLOAT NOT NULL,
    components_json JSON NOT NULL,
    final_breakdown_json JSON NOT NULL
);

CREATE TABLE IF NOT EXISTS interview_reports (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL UNIQUE REFERENCES interview_sessions(id) ON DELETE CASCADE,
    report_language VARCHAR(24) DEFAULT 'bilingual',
    report_json JSON NOT NULL,
    pdf_path VARCHAR(500),
    docx_path VARCHAR(500),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS improvement_plans (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL UNIQUE REFERENCES interview_sessions(id) ON DELETE CASCADE,
    strongest_areas JSON NOT NULL,
    weakest_areas JSON NOT NULL,
    days_json JSON NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS model_usage_logs (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    session_id VARCHAR(36) REFERENCES interview_sessions(id) ON DELETE SET NULL,
    task_name VARCHAR(64) NOT NULL,
    model_name VARCHAR(120) NOT NULL,
    source VARCHAR(48) NOT NULL,
    latency_ms INTEGER DEFAULT 0,
    success BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);
