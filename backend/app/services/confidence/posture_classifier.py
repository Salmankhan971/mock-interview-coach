"""Posture classification component covering upright, slouching, leaning, head-down, and shoulder imbalance."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from app.schemas.confidence import ConfidenceFeatureVector, PostureAssessment, PostureLabel
from app.schemas.vision import FrameObservation


class PostureClassifier:
    """Classifies sitting posture and upper-body alignment from observable MediaPipe features.

    Supports loading an optional trained scikit-learn / XGBoost artifact if provided;
    otherwise applies transparent geometric thresholds calibrated to front-camera framing.
    """

    DEFAULT_MODEL_VERSION = "posture-rules-v1.0.0"

    def __init__(self, model_path: Path | None = None) -> None:
        self._artifact: dict[str, Any] | None = None
        self.model_version = self.DEFAULT_MODEL_VERSION
        if model_path is not None and model_path.exists():
            try:
                import joblib

                loaded = joblib.load(model_path)
                if isinstance(loaded, dict) and "model" in loaded:
                    self._artifact = loaded
                    self.model_version = str(loaded.get("model_version", "posture-ml-v1.0.0"))
            except Exception:
                self._artifact = None

    def classify(
        self,
        observations: Sequence[FrameObservation],
        features: ConfidenceFeatureVector,
    ) -> PostureAssessment:
        """Classify posture into primary class and list all co-occurring posture issues."""
        if features.sample_count == 0 or (
            features.shoulders_visible_ratio == 0.0 and features.face_visibility_ratio == 0.0
        ):
            return PostureAssessment(
                primary_posture="unavailable",
                detected_issues=[],
                posture_score=None,
                confidence_in_classification=0.0,
                evidence=["No visible face or upper-body landmarks available for posture analysis."],
                model_version=self.model_version,
            )

        detected_issues: list[str] = []
        evidence: list[str] = []

        sh_tilt = features.mean_shoulder_tilt_deg
        neck_inc = features.mean_neck_inclination_deg
        upper_inc = features.mean_upper_body_inclination_deg
        sh_width = features.mean_shoulder_width_ratio
        head_sh_y = features.mean_head_to_shoulder_ratio_y
        pitch = features.mean_pitch_deg

        # Check specific posture signals
        shoulder_imbalance = sh_tilt is not None and sh_tilt > 10.0
        if shoulder_imbalance:
            detected_issues.append("shoulder_imbalance")
            evidence.append(f"Average shoulder tilt was {sh_tilt}° (> 10° threshold).")

        head_down = pitch is not None and pitch > 18.0
        if head_down:
            detected_issues.append("head_down")
            evidence.append(f"Average downward head pitch was {pitch}° (> 18° threshold).")

        too_close_count = sum(1 for o in observations if o.upper_body_distance_status == "too_close")
        too_far_count = sum(1 for o in observations if o.upper_body_distance_status == "too_far")
        slouch_obs = sum(
            1
            for o in observations
            if o.body_features is not None and o.body_features.sitting_posture_status == "slouched"
        )

        forward_leaning = (
            (sh_width is not None and sh_width > 0.68)
            or (too_close_count > max(1, features.sample_count // 2))
            or (upper_inc is not None and upper_inc > 14.0 and (sh_width or 0.0) >= 0.45)
        )
        if forward_leaning:
            detected_issues.append("forward_leaning")
            evidence.append("Upper-body proximity/inclination indicates forward leaning toward the camera.")

        excessive_backward_leaning = (
            (sh_width is not None and sh_width < 0.20)
            or (too_far_count > max(1, features.sample_count // 2))
            or (pitch is not None and pitch < -16.0 and (sh_width or 0.35) < 0.26)
        )
        if excessive_backward_leaning:
            detected_issues.append("excessive_backward_leaning")
            evidence.append("Small shoulder span or backward pitch indicates excessive backward leaning.")

        slouching = (
            (head_sh_y is not None and head_sh_y < 0.28)
            or (slouch_obs >= max(1, features.sample_count // 2))
            or (neck_inc is not None and neck_inc > 18.0 and (head_sh_y or 0.4) < 0.34)
        )
        if slouching:
            detected_issues.append("slouching")
            evidence.append("Reduced head-to-shoulder vertical ratio or neck drop indicates slouching.")

        # Select primary posture label
        primary: PostureLabel
        if self._artifact is not None:
            primary, conf = self._predict_with_artifact(features)
        else:
            if slouching:
                primary = "slouching"
            elif forward_leaning:
                primary = "forward_leaning"
            elif excessive_backward_leaning:
                primary = "excessive_backward_leaning"
            elif head_down:
                primary = "head_down"
            elif shoulder_imbalance:
                primary = "shoulder_imbalance"
            elif features.shoulders_visible_ratio > 0.0 or features.face_visibility_ratio > 0.0:
                primary = "upright_sitting"
                evidence.append("Shoulders, neck, and head framing remained balanced and upright.")
            else:
                primary = "unavailable"
            conf = round(0.55 + 0.40 * min(1.0, (features.shoulders_visible_ratio + features.face_visibility_ratio) / 2.0), 2)

        # Deterministic posture quality score [0..100]
        score = 94.0
        if slouching:
            score -= 22.0
        if forward_leaning:
            score -= 14.0
        if excessive_backward_leaning:
            score -= 16.0
        if head_down:
            score -= 14.0
        if shoulder_imbalance:
            score -= 12.0
        if features.shoulders_visible_ratio < 0.5:
            score -= 10.0
            evidence.append(
                f"Shoulders were visible in {round(features.shoulders_visible_ratio * 100.0, 1)}% of samples."
            )

        return PostureAssessment(
            primary_posture=primary,
            detected_issues=detected_issues,
            posture_score=round(max(20.0, min(100.0, score)), 1),
            confidence_in_classification=conf,
            evidence=evidence,
            model_version=self.model_version,
        )

    def _predict_with_artifact(self, features: ConfidenceFeatureVector) -> tuple[PostureLabel, float]:
        assert self._artifact is not None
        from app.services.confidence.feature_extractor import ConfidenceFeatureExtractor

        vec = [ConfidenceFeatureExtractor().to_model_row(features)]
        model = self._artifact["model"]
        pred = str(model.predict(vec)[0])
        prob = 0.75
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(vec)[0]
            prob = round(float(max(proba)), 2)
        valid: set[str] = {
            "upright_sitting",
            "slouching",
            "forward_leaning",
            "excessive_backward_leaning",
            "head_down",
            "shoulder_imbalance",
            "unavailable",
        }
        label: PostureLabel = pred if pred in valid else "upright_sitting"  # type: ignore[assignment]
        return label, prob
