-- Backward-compatible migration adding confidence_records table for 3-second feature capture.
-- Never drops or resets existing tables in SQLite or PostgreSQL.

CREATE TABLE IF NOT EXISTS confidence_records (
    id VARCHAR(36) PRIMARY KEY,
    interview_session_id VARCHAR(36) NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    question_id VARCHAR(36),
    answer_id VARCHAR(36) REFERENCES interview_answers(id) ON DELETE CASCADE,
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    timestamp_ms INTEGER NOT NULL,
    posture_features JSON NOT NULL,
    facial_features JSON NOT NULL,
    engagement_features JSON NOT NULL,
    posture_label VARCHAR(48) NOT NULL DEFAULT 'unavailable',
    engagement_label VARCHAR(64) NOT NULL DEFAULT 'Not Assessed',
    estimated_presentation_score FLOAT,
    model_version VARCHAR(64) NOT NULL DEFAULT 'observable-delivery-v1.0.0',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT uq_conf_record_session_ts UNIQUE (interview_session_id, timestamp_ms)
);

CREATE INDEX IF NOT EXISTS ix_conf_record_session_ts
    ON confidence_records (interview_session_id, timestamp_ms);
