"""Tests for Confidence, Posture, Facial/Gaze, Engagement AI modules and training pipeline."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.config.settings import get_settings
from app.database import session as db_session
from app.main import app
from app.schemas.vision import BodyPostureFeatures, FacialExpressionFeatures, FrameObservation
from app.services.confidence.prediction_aggregator import PredictionAggregator
from app.services.confidence.training import (
    compute_classification_metrics,
    load_tabular_dataset,
    make_group_kfold_splits,
    subject_independent_split,
)


def _obs(
    ts_ms: int,
    *,
    yaw: float = 2.0,
    pitch: float = 0.0,
    sh_tilt: float = 1.5,
    sh_width: float = 0.36,
    head_sh_y: float = 0.80,
    neck_inc: float = 3.0,
    upper_inc: float = 3.5,
    gaze: str = "toward_camera",
    dist_status: str = "good",
    posture: str = "upright",
    sh_x_offset: float = 0.0,
) -> FrameObservation:
    return FrameObservation(
        timestamp_ms=ts_ms,
        face_visible=True,
        face_count=1,
        face_centered=True,
        face_partially_outside=False,
        approx_camera_gaze=gaze,  # type: ignore[arg-type]
        head_center_x=0.50 + sh_x_offset,
        head_center_y=0.40,
        head_yaw_deg=yaw,
        head_pitch_deg=pitch,
        head_roll_deg=1.0,
        shoulders_visible=True,
        shoulder_tilt_deg=sh_tilt,
        upper_body_distance_status=dist_status,  # type: ignore[arg-type]
        brightness_luma=135.0,
        quality_flags=[],
        expression_features=FacialExpressionFeatures(
            mouth_open_ratio=0.09,
            smile_ratio=0.45,
            brow_eye_distance_ratio=0.31,
            left_eye_open_prob=0.95,
            right_eye_open_prob=0.95,
        ),
        body_features=BodyPostureFeatures(
            left_shoulder_x=0.32 + sh_x_offset,
            left_shoulder_y=0.75,
            left_shoulder_visibility=0.95,
            right_shoulder_x=0.68 + sh_x_offset,
            right_shoulder_y=0.75,
            right_shoulder_visibility=0.95,
            shoulder_width_ratio=sh_width,
            neck_inclination_deg=neck_inc,
            upper_body_inclination_deg=upper_inc,
            sitting_posture_status=posture,  # type: ignore[arg-type]
            head_to_shoulder_offset_x=0.0,
            head_to_shoulder_ratio_y=head_sh_y,
            head_shoulder_aligned=True,
        ),
        capture_interval_ms=3000,
    )


def test_prediction_aggregator_good_presentation_signals():
    agg = PredictionAggregator()
    frames = [_obs(3000), _obs(6000), _obs(9000)]
    out = agg.analyze(frames)

    assert out.posture_classification.primary_posture == "upright_sitting"
    assert out.posture_classification.detected_issues == []
    assert out.engagement_signals.excessive_body_movement_detected is False
    assert out.engagement_signals.repeated_looking_away_detected is False
    assert out.face_analysis.face_visibility_percentage == 100.0
    assert out.face_analysis.eye_direction_toward_camera_pct == 100.0
    assert out.confidence_category == "Good presentation confidence signals"
    assert out.estimated_presentation_score is not None and out.estimated_presentation_score >= 75.0
    assert out.model_version != ""
    assert "not diagnose internal psychological confidence" in out.limitations_disclaimer.lower()


def test_posture_classifier_detects_all_issue_types():
    agg = PredictionAggregator()

    slouch = agg.analyze([_obs(3000, head_sh_y=0.20, neck_inc=22.0, posture="slouched")])
    assert "slouching" in slouch.posture_classification.detected_issues
    assert slouch.posture_classification.primary_posture == "slouching"

    fwd = agg.analyze([_obs(3000, sh_width=0.75, dist_status="too_close", posture="too_close")])
    assert "forward_leaning" in fwd.posture_classification.detected_issues

    back = agg.analyze([_obs(3000, sh_width=0.16, dist_status="too_far", posture="too_far")])
    assert "excessive_backward_leaning" in back.posture_classification.detected_issues

    head_dn = agg.analyze([_obs(3000, pitch=24.0)])
    assert "head_down" in head_dn.posture_classification.detected_issues

    imb = agg.analyze([_obs(3000, sh_tilt=15.0, posture="leaning")])
    assert "shoulder_imbalance" in imb.posture_classification.detected_issues


def test_engagement_analyzer_detects_looking_away_and_body_movement():
    agg = PredictionAggregator()
    frames = [
        _obs(3000, gaze="away_from_camera", yaw=28.0, sh_x_offset=0.00, posture="leaning", sh_tilt=13.0),
        _obs(6000, gaze="away_from_camera", yaw=-25.0, sh_x_offset=0.18, posture="upright", sh_tilt=2.0),
        _obs(9000, gaze="away_from_camera", yaw=26.0, sh_x_offset=-0.12, posture="slouched", head_sh_y=0.22),
        _obs(12000, gaze="away_from_camera", yaw=-24.0, sh_x_offset=0.15, posture="upright", sh_tilt=2.0),
    ]
    out = agg.analyze(frames)
    assert out.engagement_signals.repeated_looking_away_detected is True
    assert out.engagement_signals.looking_away_streaks >= 1
    assert out.engagement_signals.excessive_body_movement_detected is True
    assert out.confidence_category == "Low presentation confidence signals"


def test_empty_observations_returns_not_assessed_cleanly():
    out = PredictionAggregator().analyze([])
    assert out.posture_classification.primary_posture == "unavailable"
    assert out.confidence_category == "Not Assessed"
    assert out.estimated_presentation_score is None


def test_subject_independent_split_cv_and_metrics(tmp_path: Path):
    subjects = ["s1", "s1", "s2", "s2", "s3", "s3", "s4", "s4", "s5", "s5"]
    indices = list(range(len(subjects)))
    tr, te = subject_independent_split(indices, subjects, test_size=0.2, seed=42)

    tr_subjs = {subjects[i] for i in tr}
    te_subjs = {subjects[i] for i in te}
    assert tr_subjs.isdisjoint(te_subjs)
    assert len(te_subjs) >= 1

    folds = make_group_kfold_splits(tr, [subjects[i] for i in tr], n_splits=4)
    for f_tr, f_va in folds:
        assert {subjects[i] for i in f_tr}.isdisjoint({subjects[i] for i in f_va})

    rep = compute_classification_metrics(
        ["upright_sitting", "upright_sitting", "slouching", "slouching"],
        ["upright_sitting", "slouching", "slouching", "slouching"],
        model_name="test_clf",
    )
    assert rep.labels == ["slouching", "upright_sitting"]
    assert rep.confusion_matrix == [[2, 0], [1, 1]]
    assert rep.precision_macro > 0.0
    assert rep.recall_macro > 0.0
    assert rep.f1_macro > 0.0

    # Verify MultiPosture CSV loader maps upper-body labels cleanly
    csv_file = tmp_path / "multiposture_sample.csv"
    csv_file.write_text(
        "subject_id,label,f1,f2\n"
        "subj_1,TUP,0.1,0.2\n"
        "subj_1,TLF,0.3,0.4\n"
        "subj_2,TLB,0.5,0.6\n"
        "subj_2,TLR,0.7,0.8\n",
        encoding="utf-8",
    )
    X, y, loaded_subjs, feat_names = load_tabular_dataset(csv_file, dataset_type="multiposture")
    assert X.shape == (4, 2)
    assert y == ["upright_sitting", "forward_leaning", "excessive_backward_leaning", "shoulder_imbalance"]
    assert loaded_subjs == ["subj_1", "subj_1", "subj_2", "subj_2"]
    assert feat_names == ["f1", "f2"]


def test_confidence_analysis_api_endpoints(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_conf_api.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    db_session.configure_engine(db_url)

    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={"email": "conf@test.pk", "password": "StrongPassword123!", "full_name": "Zainab Tariq"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        gen = client.post(
            "/api/interviews/generate",
            headers=headers,
            json={"job_role": "Backend Engineer", "duration_minutes": 9, "language_preference": "en"},
        )
        session_id = gen.json()["session_id"]

        client.post(
            "/api/interviews/start",
            headers=headers,
            json={
                "session_id": session_id,
                "consent": {"camera_consent": True, "microphone_consent": True, "camera_analysis_enabled": True},
            },
        )

        client.post(
            "/api/interviews/visual-observations",
            headers=headers,
            json={
                "session_id": session_id,
                "observations": [_obs(3000).model_dump(), _obs(6000).model_dump()],
            },
        )

        get_res = client.get(f"/api/interviews/{session_id}/confidence-analysis", headers=headers)
        assert get_res.status_code == 200
        body = get_res.json()
        assert body["posture_classification"]["primary_posture"] == "upright_sitting"
        assert body["confidence_category"] == "Good presentation confidence signals"
        assert body["estimated_presentation_score"] >= 75.0
        assert len(body["feedback"]) >= 1

        post_res = client.post(
            "/api/interviews/confidence-analysis",
            headers=headers,
            json={"session_id": session_id},
        )
        assert post_res.status_code == 200
        assert post_res.json()["face_analysis"]["face_visibility_percentage"] == 100.0
