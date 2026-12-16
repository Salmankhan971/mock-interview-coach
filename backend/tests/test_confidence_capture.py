"""Tests for 3-second numerical feature capture, MediaPipe landmark extraction, and persistence."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config.settings import get_settings
from app.database import session as db_session
from app.main import app
from app.models.entities import VisualObservation
from app.schemas.vision import LandmarkPayload, LandmarkPoint
from app.services.computer_vision.feature_extractor import (
    extract_features_from_landmark_payload,
    extract_observation_from_mediapipe,
)


def _mp_point(x: float, y: float, z: float = 0.0, visibility: float = 0.95):
    return SimpleNamespace(x=x, y=y, z=z, visibility=visibility)


def _mock_mediapipe_face():
    # Build 474 landmarks centered around (0.5, 0.42)
    pts = [_mp_point(0.5, 0.42) for _ in range(474)]
    pts[1] = _mp_point(0.50, 0.42)    # nose
    pts[33] = _mp_point(0.42, 0.38)   # left eye outer
    pts[133] = _mp_point(0.46, 0.38)  # left eye inner
    pts[263] = _mp_point(0.58, 0.38)  # right eye outer
    pts[362] = _mp_point(0.54, 0.38)  # right eye inner
    pts[468] = _mp_point(0.44, 0.38)  # left iris centered
    pts[473] = _mp_point(0.56, 0.38)  # right iris centered
    pts[10] = _mp_point(0.50, 0.28)   # forehead
    pts[152] = _mp_point(0.50, 0.56)  # chin
    pts[61] = _mp_point(0.45, 0.48)   # mouth left
    pts[291] = _mp_point(0.55, 0.48)  # mouth right
    pts[13] = _mp_point(0.50, 0.475)  # upper lip
    pts[14] = _mp_point(0.50, 0.485)  # lower lip
    return SimpleNamespace(landmark=pts)


def _mock_mediapipe_pose(upright: bool = True):
    pts = [_mp_point(0.5, 0.5, visibility=0.1) for _ in range(33)]
    if upright:
        pts[11] = _mp_point(0.32, 0.72, visibility=0.95)  # left shoulder
        pts[12] = _mp_point(0.68, 0.72, visibility=0.95)  # right shoulder
        pts[23] = _mp_point(0.36, 0.96, visibility=0.90)  # left hip
        pts[24] = _mp_point(0.64, 0.96, visibility=0.90)  # right hip
    else:
        # Slouched: shoulders very high near head center y=0.42
        pts[11] = _mp_point(0.32, 0.49, visibility=0.95)
        pts[12] = _mp_point(0.68, 0.50, visibility=0.95)
    return SimpleNamespace(landmark=pts)


def test_feature_extractor_extracts_all_face_and_body_features_from_mediapipe():
    obs = extract_observation_from_mediapipe(
        timestamp_ms=3000,
        face_landmarks_list=[_mock_mediapipe_face()],
        pose_landmarks=_mock_mediapipe_pose(upright=True),
        brightness_luma=132.0,
        luma_std=28.0,
        sample_fps=2.0,
        capture_interval_ms=3000,
    )

    # Face features
    assert obs.face_visible is True
    assert obs.face_centered is True
    assert obs.head_center_x is not None and 0.45 <= obs.head_center_x <= 0.55
    assert obs.head_center_y is not None and 0.35 <= obs.head_center_y <= 0.50
    assert obs.head_yaw_deg is not None and abs(obs.head_yaw_deg) <= 5.0
    assert obs.head_roll_deg is not None and abs(obs.head_roll_deg) <= 2.0
    assert obs.approx_camera_gaze == "toward_camera"
    assert obs.gaze_horizontal_offset is not None
    assert obs.expression_features is not None
    assert obs.expression_features.smile_ratio is not None
    assert obs.expression_features.mouth_open_ratio is not None

    # Body features
    assert obs.shoulders_visible is True
    assert obs.upper_body_distance_status == "good"
    assert obs.body_features is not None
    assert obs.body_features.left_shoulder_x == 0.32
    assert obs.body_features.right_shoulder_x == 0.68
    assert obs.body_features.neck_inclination_deg is not None
    assert obs.body_features.upper_body_inclination_deg is not None
    assert obs.body_features.sitting_posture_status == "upright"
    assert obs.body_features.head_shoulder_aligned is True

    # Prediction metadata
    assert obs.capture_interval_ms == 3000
    assert obs.prediction_metadata["capture_interval_ms"] == 3000
    assert obs.prediction_metadata["landmark_completeness"] == 1.0
    assert obs.prediction_metadata["missing_landmarks"] == []


def test_feature_extractor_handles_slouched_and_missing_landmarks_and_low_light():
    # Low-light + missing body landmarks
    obs_missing = extract_observation_from_mediapipe(
        timestamp_ms=6000,
        face_landmarks_list=[],
        pose_landmarks=None,
        brightness_luma=22.0,
        luma_std=4.0,
        capture_interval_ms=3000,
    )
    assert obs_missing.face_visible is False
    assert obs_missing.shoulders_visible is False
    assert "low_lighting" in obs_missing.quality_flags
    assert "camera_obstructed" in obs_missing.quality_flags
    assert obs_missing.prediction_metadata["low_light_detected"] is True
    assert obs_missing.prediction_metadata["landmark_completeness"] == 0.0

    # Slouched posture
    obs_slouch = extract_observation_from_mediapipe(
        timestamp_ms=9000,
        face_landmarks_list=[_mock_mediapipe_face()],
        pose_landmarks=_mock_mediapipe_pose(upright=False),
        brightness_luma=120.0,
        luma_std=25.0,
    )
    assert obs_slouch.body_features is not None
    assert obs_slouch.body_features.sitting_posture_status == "slouched"


def test_extract_features_from_client_landmark_payload():
    payload = LandmarkPayload(
        nose=LandmarkPoint(x=0.5, y=0.42),
        left_eye_outer=LandmarkPoint(x=0.42, y=0.38),
        left_eye_inner=LandmarkPoint(x=0.46, y=0.38),
        right_eye_outer=LandmarkPoint(x=0.58, y=0.38),
        right_eye_inner=LandmarkPoint(x=0.54, y=0.38),
        left_iris=LandmarkPoint(x=0.44, y=0.38),
        forehead=LandmarkPoint(x=0.5, y=0.28),
        chin=LandmarkPoint(x=0.5, y=0.56),
        mouth_left=LandmarkPoint(x=0.45, y=0.48),
        mouth_right=LandmarkPoint(x=0.55, y=0.48),
        left_shoulder=LandmarkPoint(x=0.30, y=0.75, visibility=0.92),
        right_shoulder=LandmarkPoint(x=0.70, y=0.75, visibility=0.92),
        brightness_luma=135.0,
    )
    obs = extract_features_from_landmark_payload(payload, timestamp_ms=3000)
    assert obs.face_visible is True
    assert obs.shoulders_visible is True
    assert obs.body_features is not None
    assert obs.body_features.sitting_posture_status == "upright"
    assert obs.prediction_metadata["detector"] == "on_device_mediapipe_landmarks"


def test_three_second_visual_capture_deduplication_and_posture_persistence(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_3s_capture.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    db_session.configure_engine(db_url)

    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={"email": "capture@test.pk", "password": "StrongPassword123!", "full_name": "Sara Khan"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        gen = client.post(
            "/api/interviews/generate",
            headers=headers,
            json={"job_role": "Flutter Developer", "duration_minutes": 9, "language_preference": "en"},
        )
        session_id = gen.json()["session_id"]
        q1_id = gen.json()["plan"]["questions"][0]["question_id"]

        client.post(
            "/api/interviews/start",
            headers=headers,
            json={
                "session_id": session_id,
                "consent": {"camera_consent": True, "microphone_consent": True, "camera_analysis_enabled": True},
            },
        )

        # Send 3-second feature capture using lightweight landmarks (no raw video frames!)
        capture_payload = {
            "session_id": session_id,
            "question_id": q1_id,
            "observations": [
                {
                    "timestamp_ms": 3000,
                    "capture_interval_ms": 3000,
                    "face_visible": True,
                    "face_count": 1,
                    "face_centered": True,
                    "approx_camera_gaze": "toward_camera",
                    "brightness_luma": 130.0,
                    "landmarks": {
                        "nose": {"x": 0.5, "y": 0.42},
                        "left_eye_outer": {"x": 0.42, "y": 0.38},
                        "left_eye_inner": {"x": 0.46, "y": 0.38},
                        "right_eye_outer": {"x": 0.58, "y": 0.38},
                        "right_eye_inner": {"x": 0.54, "y": 0.38},
                        "left_iris": {"x": 0.44, "y": 0.38},
                        "forehead": {"x": 0.5, "y": 0.28},
                        "chin": {"x": 0.5, "y": 0.56},
                        "left_shoulder": {"x": 0.32, "y": 0.75, "visibility": 0.95},
                        "right_shoulder": {"x": 0.68, "y": 0.75, "visibility": 0.95},
                        "brightness_luma": 130.0,
                    },
                },
                {
                    "timestamp_ms": 6000,
                    "capture_interval_ms": 3000,
                    "face_visible": True,
                    "face_count": 1,
                    "face_centered": True,
                    "face_partially_outside": False,
                    "approx_camera_gaze": "toward_camera",
                    "shoulders_visible": True,
                    "shoulder_tilt_deg": 2.0,
                    "upper_body_distance_status": "good",
                    "brightness_luma": 132.0,
                    "body_features": {
                        "left_shoulder_x": 0.32,
                        "left_shoulder_y": 0.75,
                        "right_shoulder_x": 0.68,
                        "right_shoulder_y": 0.76,
                        "sitting_posture_status": "upright",
                    },
                },
            ],
        }

        res1 = client.post("/api/interviews/visual-observations", headers=headers, json=capture_payload)
        assert res1.status_code == 200
        assert res1.json()["saved_count"] == 2
        assert res1.json()["skipped_duplicates"] == 0
        assert res1.json()["capture_interval_ms"] == 3000

        # Duplicate 3-second tick must be skipped safely
        res_dup = client.post("/api/interviews/visual-observations", headers=headers, json=capture_payload)
        assert res_dup.status_code == 200
        assert res_dup.json()["saved_count"] == 0
        assert res_dup.json()["skipped_duplicates"] == 2

        # Verify prediction_metadata and upper_body_distance_status persisted in DB
        async def _check_rows():
            async with db_session.AsyncSessionLocal() as s:
                rows = (
                    await s.execute(select(VisualObservation).where(VisualObservation.session_id == session_id))
                ).scalars().all()
                return rows

        rows = asyncio.run(_check_rows())
        assert len(rows) == 2
        assert all(r.capture_interval_ms == 3000 for r in rows)
        assert all(r.upper_body_distance_status == "good" for r in rows)
        assert all(bool(r.prediction_metadata_json) for r in rows)

        # Complete session and verify posture alignment score is preserved (not 0.0)
        client.post(
            "/api/interviews/answer",
            headers=headers,
            json={
                "session_id": session_id,
                "question_id": q1_id,
                "answer_start_ms": 0,
                "answer_end_ms": 7000,
                "transcript_text": "I built Flutter apps with clean Riverpod state management.",
            },
        )
        client.post("/api/interviews/evaluate", headers=headers, json={"session_id": session_id})
        comp = client.post("/api/interviews/complete", headers=headers, json={"session_id": session_id})
        assert comp.status_code == 200
        comps = {c["name"]: c for c in comp.json()["presentation_delivery"]["components"]}
        assert comps["Upper-Body Framing & Alignment"]["score"] == 100.0
