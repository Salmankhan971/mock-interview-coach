"""Observable presentation signal estimator combining posture, gaze/face, engagement, and speech cues."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

from app.schemas.confidence import (
    ConfidenceCategory,
    ConfidenceEstimate,
    ConfidenceFeatureVector,
    EngagementAnalysis,
    FaceGazeAnalysis,
    PostureAssessment,
)
from app.schemas.speech import SpeechMetricsResult

logger = logging.getLogger(__name__)


def compute_file_sha256(path: Path) -> str:
    """Compute hex SHA-256 digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


class ConfidencePredictor:
    """Combines validated posture, face/gaze, engagement, and optional speech features.

    Ethical constraint:
    - Outputs observable presentation confidence *signals* ('Low presentation confidence signals',
      'Neutral presentation signals', 'Good presentation confidence signals'), never internal
      psychological claims.
    - Returns calibrated probabilities/scores only when a trained calibrated ML artifact is loaded;
      otherwise uses a transparent weighted heuristic and documents calibration_method accordingly.
    """

    DEFAULT_MODEL_VERSION = "observable-delivery-v1.0.0"

    def __init__(self, model_path: Path | None = None) -> None:
        self._artifact: dict[str, Any] | None = None
        self.model_version = self.DEFAULT_MODEL_VERSION
        if model_path is not None and model_path.exists():
            sidecar = Path(str(model_path) + ".sha256")
            if not sidecar.exists() or sidecar.read_text(encoding="utf-8").strip() != compute_file_sha256(model_path):
                logger.warning("Model file missing/invalid checksum; using deterministic rubric instead.")
                self._artifact = None
                return
            try:
                import joblib

                loaded = joblib.load(model_path)
                if isinstance(loaded, dict) and "model" in loaded:
                    self._artifact = loaded
                    self.model_version = str(loaded.get("model_version", "confidence-ml-calibrated-v1"))
            except Exception:
                self._artifact = None

    def estimate(
        self,
        *,
        features: ConfidenceFeatureVector,
        posture: PostureAssessment,
        face_gaze: FaceGazeAnalysis,
        engagement: EngagementAnalysis,
        speech_metrics: SpeechMetricsResult | None = None,
    ) -> ConfidenceEstimate:
        if features.sample_count == 0 or posture.primary_posture == "unavailable":
            return ConfidenceEstimate(
                category="Not Assessed",
                estimated_presentation_score=None,
                calibrated_score_available=False,
                calibration_method="unavailable_no_visual_samples",
                component_scores={},
                model_version=self.model_version,
            )

        posture_score = posture.posture_score if posture.posture_score is not None else 60.0
        engagement_score = engagement.camera_engagement_score if engagement.camera_engagement_score is not None else 60.0
        stability_score = engagement.posture_stability_score if engagement.posture_stability_score is not None else 70.0
        gaze_score = (
            face_gaze.eye_direction_toward_camera_pct
            if face_gaze.eye_direction_toward_camera_pct is not None
            else 60.0
        )

        # Optional vocal composure integration (without duplicating speech/scoring_engine)
        vocal_score: float | None = None
        if speech_metrics is not None and speech_metrics.word_count > 0:
            from app.services.scoring.scoring_engine import pace_score

            wpm = speech_metrics.words_per_minute
            pace_ok, _, _ = pace_score(wpm)
            filler_pct = (speech_metrics.total_filler_words / max(speech_metrics.word_count, 1)) * 100.0
            filler_ok = max(40.0, 100.0 - max(0.0, filler_pct - 2.0) * 6.0)
            vocal_score = round((pace_ok + filler_ok) / 2.0, 1)

        if self._artifact is not None:
            score, cat = self._predict_calibrated_ml(features)
            return ConfidenceEstimate(
                category=cat,
                estimated_presentation_score=score,
                calibrated_score_available=True,
                calibration_method="subject_independent_calibrated_classifier",
                component_scores={
                    "posture": posture_score,
                    "engagement": engagement_score,
                    "stability": stability_score,
                    "eye_gaze": gaze_score,
                    "vocal_delivery": vocal_score,
                },
                model_version=self.model_version,
            )

        # Deterministic observable presentation score (no uncalibrated claims)
        if vocal_score is not None:
            raw_score = (
                posture_score * 0.25
                + engagement_score * 0.25
                + stability_score * 0.20
                + gaze_score * 0.15
                + vocal_score * 0.15
            )
        else:
            raw_score = (
                posture_score * 0.30
                + engagement_score * 0.30
                + stability_score * 0.20
                + gaze_score * 0.20
            )
        score = round(max(0.0, min(100.0, raw_score)), 1)

        category: ConfidenceCategory
        if score >= 75.0 and len(posture.detected_issues) <= 1 and not engagement.repeated_looking_away_detected:
            category = "Good presentation confidence signals"
        elif score >= 52.0:
            category = "Neutral presentation signals"
        else:
            category = "Low presentation confidence signals"

        return ConfidenceEstimate(
            category=category,
            estimated_presentation_score=score,
            calibrated_score_available=False,
            calibration_method="deterministic_observable_rubric_no_confidence_training_dataset",
            component_scores={
                "posture": posture_score,
                "engagement": engagement_score,
                "stability": stability_score,
                "eye_gaze": gaze_score,
                "vocal_delivery": vocal_score,
            },
            model_version=self.model_version,
        )

    def _predict_calibrated_ml(self, features: ConfidenceFeatureVector) -> tuple[float, ConfidenceCategory]:
        assert self._artifact is not None
        from app.services.confidence.feature_extractor import ConfidenceFeatureExtractor

        vec = [ConfidenceFeatureExtractor().to_model_row(features)]
        model = self._artifact["model"]
        pred = str(model.predict(vec)[0])
        score = 65.0
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(vec)[0]
            classes = [str(c) for c in getattr(model, "classes_", [])]
            if "Good presentation confidence signals" in classes:
                idx = classes.index("Good presentation confidence signals")
                score = round(float(proba[idx]) * 100.0, 1)
            else:
                score = round(float(max(proba)) * 100.0, 1)
        valid: set[str] = {
            "Low presentation confidence signals",
            "Neutral presentation signals",
            "Good presentation confidence signals",
        }
        cat: ConfidenceCategory = pred if pred in valid else "Neutral presentation signals"  # type: ignore[assignment]
        return score, cat
