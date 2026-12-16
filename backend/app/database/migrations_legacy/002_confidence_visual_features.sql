-- Incremental migration for 3-second confidence & visual feature capture.
-- Safe additive columns on visual_observations for PostgreSQL / SQLite.

ALTER TABLE visual_observations ADD COLUMN IF NOT EXISTS face_partially_outside BOOLEAN DEFAULT FALSE;
ALTER TABLE visual_observations ADD COLUMN IF NOT EXISTS upper_body_distance_status VARCHAR(24) DEFAULT 'unavailable';
ALTER TABLE visual_observations ADD COLUMN IF NOT EXISTS capture_interval_ms INTEGER DEFAULT 3000;
ALTER TABLE visual_observations ADD COLUMN IF NOT EXISTS face_features_json JSON DEFAULT '{}';
ALTER TABLE visual_observations ADD COLUMN IF NOT EXISTS body_features_json JSON DEFAULT '{}';
ALTER TABLE visual_observations ADD COLUMN IF NOT EXISTS prediction_metadata_json JSON DEFAULT '{}';
CREATE INDEX IF NOT EXISTS ix_visual_obs_session_ts ON visual_observations (session_id, timestamp_ms);
