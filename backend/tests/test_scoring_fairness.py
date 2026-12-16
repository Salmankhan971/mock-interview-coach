"""Tests for Step 7: no hidden 70 communication score, generic re-normalization, and language-aware pace."""

from app.schemas.evaluation import AnswerEvaluationResult
from app.schemas.vision import VisualPresentationSummary
from app.services.scoring.scoring_engine import (
    compute_final_scores,
    compute_presentation_delivery_score,
    pace_score,
)


def _sample_eval() -> AnswerEvaluationResult:
    return AnswerEvaluationResult(
        question_id="q1",
        answer_id="a1",
        rubric_applied="technical",
        language_detected="en",
        relevance=80.0,
        technical_accuracy=80.0,
        completeness=80.0,
        clarity=80.0,
        structure=80.0,
        evaluation_source="deterministic_fallback",
    )


def test_no_speech_with_camera_renormalizes_weights():
    vis = VisualPresentationSummary(
        total_frames_analyzed=10,
        face_visibility_percentage=90.0,
        face_centered_percentage=85.0,
        approx_camera_gaze_percentage=80.0,
        camera_gaze_duration_seconds=8.0,
        off_camera_gaze_duration_seconds=2.0,
        excessive_head_movement_events=0,
        upper_body_visible_percentage=90.0,
        posture_alignment_ok_percentage=85.0,
    )
    pres = compute_presentation_delivery_score([], vis)
    assert pres.communication_score is None
    assert pres.visual_score is not None

    final = compute_final_scores([_sample_eval()], pres, interview_type="mixed")
    assert final.communication_delivery_score is None
    assert final.communication_status == "Not Assessed"
    assert final.weights_applied["communication_delivery"] == 0.0
    assert abs(sum(final.weights_applied.values()) - 1.0) < 1e-3


def test_no_speech_and_no_visual_uses_answer_and_tech_only():
    pres = compute_presentation_delivery_score([], None)
    assert pres.communication_score is None
    assert pres.visual_score is None
    assert pres.overall_score is None

    final = compute_final_scores([_sample_eval()], pres, interview_type="mixed")
    assert final.communication_delivery_score is None
    assert final.visual_presentation_score is None
    assert final.communication_status == "Not Assessed"
    assert final.visual_status == "Not Assessed"
    assert final.weights_applied["communication_delivery"] == 0.0
    assert final.weights_applied["visual_presentation"] == 0.0
    assert abs(sum(final.weights_applied.values()) - 1.0) < 1e-3
    assert final.overall_coaching_score == 80.0


def test_language_aware_pace_targets():
    score_ur, _, _ = pace_score(100.0, "ur_script")
    score_en, _, _ = pace_score(100.0, "en")
    assert score_ur > score_en
