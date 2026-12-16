"""Model file integrity (.sha256 sidecar) tests."""

from pathlib import Path
from app.schemas.confidence import (
    ConfidenceFeatureVector,
    EngagementAnalysis,
    FaceGazeAnalysis,
    PostureAssessment,
)
from app.services.confidence.confidence_predictor import ConfidencePredictor


def test_tampered_or_unsigned_model_falls_back_to_rubric(tmp_path: Path):
    fake_model = tmp_path / "fake.joblib"
    fake_model.write_bytes(b"not-a-valid-pickle-or-tampered")

    # 1. Missing .sha256 sidecar -> refuses to load
    pred_missing = ConfidencePredictor(model_path=fake_model)
    assert pred_missing._artifact is None

    # 2. Wrong .sha256 sidecar -> refuses to load
    sidecar = Path(str(fake_model) + ".sha256")
    sidecar.write_text("0" * 64, encoding="utf-8")
    pred_bad = ConfidencePredictor(model_path=fake_model)
    assert pred_bad._artifact is None

    est = pred_bad.estimate(
        features=ConfidenceFeatureVector(
            sample_count=5,
            window_duration_seconds=15.0,
            face_visibility_ratio=0.9,
            face_centered_ratio=0.9,
            shoulders_visible_ratio=0.9,
            head_movement_events=0,
            body_movement_events=0,
            looking_away_streaks=0,
            posture_transitions=0,
            low_lighting_ratio=0.0,
        ),
        posture=PostureAssessment(
            primary_posture="upright_sitting",
            posture_score=90.0,
            confidence_in_classification=0.9,
            evidence=["ok"],
            model_version="v1",
        ),
        face_gaze=FaceGazeAnalysis(
            face_visibility_percentage=90.0,
            face_centered_percentage=90.0,
            eye_direction_toward_camera_pct=85.0,
            eye_direction_summary="Mostly toward camera",
            head_movement_events=0,
            head_movement_level="steady",
            facial_expression_summary="Neutral",
        ),
        engagement=EngagementAnalysis(
            excessive_body_movement_detected=False,
            excessive_body_movement_events=0,
            repeated_looking_away_detected=False,
            looking_away_streaks=0,
            posture_stability_score=90.0,
            camera_engagement_score=88.0,
            signals=["steady"],
        ),
    )
    assert est.calibrated_score_available is False
