"""Aggregates posture, facial/gaze, engagement, and presentation estimators into final JSON."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from app.schemas.confidence import ConfidenceAnalysisOutput
from app.schemas.speech import SpeechMetricsResult
from app.schemas.vision import FrameObservation
from app.services.confidence.confidence_predictor import ConfidencePredictor
from app.services.confidence.engagement_analyzer import EngagementAnalyzer
from app.services.confidence.feature_extractor import ConfidenceFeatureExtractor
from app.services.confidence.posture_classifier import PostureClassifier


class PredictionAggregator:
    """Orchestrates feature extraction, posture, facial/gaze, engagement, and confidence prediction."""

    def __init__(
        self,
        posture_model_path: Path | None = None,
        confidence_model_path: Path | None = None,
    ) -> None:
        self.feature_extractor = ConfidenceFeatureExtractor()
        self.posture_classifier = PostureClassifier(model_path=posture_model_path)
        self.engagement_analyzer = EngagementAnalyzer()
        self.confidence_predictor = ConfidencePredictor(model_path=confidence_model_path)

    def analyze(
        self,
        observations: Sequence[FrameObservation],
        *,
        speech_metrics: SpeechMetricsResult | None = None,
        timestamp_ms: int | None = None,
    ) -> ConfidenceAnalysisOutput:
        features = self.feature_extractor.extract_window_features(observations)
        posture = self.posture_classifier.classify(observations, features)
        face_gaze = self.engagement_analyzer.analyze_face_and_gaze(features)
        engagement = self.engagement_analyzer.analyze_engagement(features)
        estimate = self.confidence_predictor.estimate(
            features=features,
            posture=posture,
            face_gaze=face_gaze,
            engagement=engagement,
            speech_metrics=speech_metrics,
        )

        feedback = self._build_feedback(posture, face_gaze, engagement, features)
        resolved_ts_ms = (
            timestamp_ms
            if timestamp_ms is not None
            else (max((o.timestamp_ms for o in observations), default=0))
        )

        return ConfidenceAnalysisOutput(
            timestamp=datetime.now(timezone.utc).isoformat(),
            timestamp_ms=resolved_ts_ms,
            posture_classification=posture,
            engagement_signals=engagement,
            face_analysis=face_gaze,
            confidence_category=estimate.category,
            estimated_presentation_score=estimate.estimated_presentation_score,
            feedback=feedback,
            model_version=f"{posture.model_version}+{estimate.model_version}",
            metadata={
                "sample_count": features.sample_count,
                "window_duration_seconds": features.window_duration_seconds,
                "calibrated_score_available": estimate.calibrated_score_available,
                "calibration_method": estimate.calibration_method,
                "component_scores": estimate.component_scores,
            },
        )

    @staticmethod
    def _build_feedback(posture, face_gaze, engagement, features) -> list[str]:
        tips: list[str] = []
        if posture.primary_posture == "unavailable":
            return ["Camera framing was unavailable; enable camera in good lighting for posture and gaze feedback."]

        if "slouching" in posture.detected_issues:
            tips.append("Sit upright and keep your screen at eye height to avoid forward neck slouching.")
        if "shoulder_imbalance" in posture.detected_issues:
            tips.append("Keep both shoulders level and centered in the camera frame.")
        if "forward_leaning" in posture.detected_issues:
            tips.append("Move slightly back so your head and upper shoulders stay comfortably framed.")
        if "excessive_backward_leaning" in posture.detected_issues:
            tips.append("Lean slightly toward a neutral upright position so your posture stays engaged.")
        if "head_down" in posture.detected_issues:
            tips.append("Raise your gaze toward the camera lens instead of looking down at notes.")
        if engagement.repeated_looking_away_detected:
            tips.append("Place reference bullet points close to your camera lens to reduce looking-away streaks.")
        if engagement.excessive_body_movement_detected:
            tips.append("Minimize frequent upper-body swaying to keep camera framing steady.")
        if features.low_lighting_ratio >= 0.4:
            tips.append("Add front-facing lighting so facial and posture landmarks remain reliable.")
        if not tips:
            tips.append("Strong visual presentation: upright posture, steady framing, and consistent camera engagement.")
        return tips
