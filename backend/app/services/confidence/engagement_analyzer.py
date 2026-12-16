"""Facial/gaze analysis and temporal camera engagement analyzer."""

from __future__ import annotations

from app.schemas.confidence import ConfidenceFeatureVector, EngagementAnalysis, FaceGazeAnalysis


class EngagementAnalyzer:
    """Evaluates observable facial/gaze patterns and temporal engagement signals."""

    def analyze_face_and_gaze(self, features: ConfidenceFeatureVector) -> FaceGazeAnalysis:
        """Analyze face visibility, eye direction, head movement, and observable facial ratios."""
        face_vis_pct = round(features.face_visibility_ratio * 100.0, 1)
        face_cent_pct = round(features.face_centered_ratio * 100.0, 1)
        gaze_pct = (
            round(features.toward_camera_gaze_ratio * 100.0, 1)
            if features.toward_camera_gaze_ratio is not None
            else None
        )

        if gaze_pct is None:
            gaze_summary = "Eye direction unavailable (face missing or obstructed)."
        elif gaze_pct >= 75.0:
            gaze_summary = f"Consistent camera-directed gaze ({gaze_pct}% of measurable samples)."
        elif gaze_pct >= 50.0:
            gaze_summary = f"Moderate camera-directed gaze ({gaze_pct}% of measurable samples)."
        else:
            gaze_summary = f"Frequent off-camera gaze ({gaze_pct}% toward camera)."

        if features.sample_count == 0 or features.face_visibility_ratio == 0.0:
            move_level = "unavailable"
        elif features.head_movement_events >= max(3, features.sample_count // 2):
            move_level = "excessive"
        elif features.head_movement_events >= 1:
            move_level = "moderate"
        else:
            move_level = "steady"

        if features.face_visibility_ratio == 0.0:
            expr_summary = "Facial expression geometry unavailable."
        elif features.mean_smile_ratio is not None and features.mean_smile_ratio >= 0.44:
            expr_summary = "Engaged open facial posture observed (wider mouth-to-eye ratio)."
        elif features.mean_mouth_open_ratio is not None and features.mean_mouth_open_ratio >= 0.12:
            expr_summary = "Active speaking articulation observed."
        else:
            expr_summary = "Neutral, composed facial geometry observed."

        return FaceGazeAnalysis(
            face_visibility_percentage=face_vis_pct,
            face_centered_percentage=face_cent_pct,
            eye_direction_toward_camera_pct=gaze_pct,
            eye_direction_summary=gaze_summary,
            head_movement_events=features.head_movement_events,
            head_movement_level=move_level,
            facial_expression_summary=expr_summary,
            mean_smile_ratio=features.mean_smile_ratio,
            mean_mouth_open_ratio=features.mean_mouth_open_ratio,
            mean_eye_open_prob=features.mean_eye_open_prob,
        )

    def analyze_engagement(self, features: ConfidenceFeatureVector) -> EngagementAnalysis:
        """Detect excessive body movement, repeated looking away, posture stability, and camera engagement."""
        if features.sample_count == 0 or (
            features.face_visibility_ratio == 0.0 and features.shoulders_visible_ratio == 0.0
        ):
            return EngagementAnalysis(
                excessive_body_movement_detected=False,
                excessive_body_movement_events=0,
                repeated_looking_away_detected=False,
                looking_away_streaks=0,
                posture_stability_score=None,
                camera_engagement_score=None,
                signals=["No observable camera samples available for engagement analysis."],
            )

        excessive_body = features.body_movement_events >= max(2, features.sample_count // 3)
        repeated_away = features.looking_away_streaks >= 1 or (
            features.away_gaze_ratio is not None and features.away_gaze_ratio >= 0.45
        )

        # Posture stability penalizes posture transitions + excessive body shifts
        transition_rate = features.posture_transitions / max(1, features.sample_count - 1)
        body_shift_rate = features.body_movement_events / max(1, features.sample_count - 1)
        stability_score = round(max(25.0, min(100.0, 96.0 - transition_rate * 35.0 - body_shift_rate * 30.0)), 1)

        gaze_term = (features.toward_camera_gaze_ratio if features.toward_camera_gaze_ratio is not None else 0.5) * 45.0
        vis_term = features.face_visibility_ratio * 30.0
        cent_term = features.face_centered_ratio * 25.0
        engagement_score = round(
            max(15.0, min(100.0, gaze_term + vis_term + cent_term - (features.looking_away_streaks * 6.0))),
            1,
        )

        signals: list[str] = []
        if excessive_body:
            signals.append(f"Excessive upper-body movement detected across {features.body_movement_events} intervals.")
        if repeated_away:
            signals.append(f"Repeated looking away detected ({features.looking_away_streaks} multi-interval streak(s)).")
        if stability_score >= 80.0 and not excessive_body:
            signals.append("Steady upper-body posture maintained across the interview window.")
        if engagement_score >= 75.0:
            signals.append("Strong camera framing and visual engagement maintained.")
        if features.low_lighting_ratio >= 0.5:
            signals.append("Low lighting reduced landmark confidence in >=50% of captures.")

        return EngagementAnalysis(
            excessive_body_movement_detected=excessive_body,
            excessive_body_movement_events=features.body_movement_events,
            repeated_looking_away_detected=repeated_away,
            looking_away_streaks=features.looking_away_streaks,
            posture_stability_score=stability_score,
            camera_engagement_score=engagement_score,
            signals=signals,
        )
