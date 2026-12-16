"""Temporal feature extraction reusing existing computer_vision FrameObservation records."""

from __future__ import annotations

from statistics import mean
from typing import Sequence

from app.schemas.confidence import ConfidenceFeatureVector
from app.schemas.vision import FrameObservation, LandmarkPayload
from app.services.computer_vision.feature_extractor import extract_features_from_landmark_payload


def _safe_mean(values: list[float]) -> float | None:
    return round(mean(values), 3) if values else None


class ConfidenceFeatureExtractor:
    """Aggregates 3-second FrameObservation records into model-ready numerical feature vectors.

    Reuses `app.services.computer_vision.feature_extractor` for any raw MediaPipe/ML Kit
    landmark payloads instead of duplicating landmark geometry.
    """

    MODEL_FEATURE_COLUMNS: tuple[str, ...] = (
        "face_visibility_ratio",
        "face_centered_ratio",
        "toward_camera_gaze_ratio",
        "mean_abs_yaw_deg",
        "mean_abs_pitch_deg",
        "mean_pitch_deg",
        "mean_abs_roll_deg",
        "mean_shoulder_tilt_deg",
        "mean_neck_inclination_deg",
        "mean_upper_body_inclination_deg",
        "mean_shoulder_width_ratio",
        "mean_head_to_shoulder_ratio_y",
        "shoulders_visible_ratio",
        "head_movement_events",
        "body_movement_events",
        "looking_away_streaks",
        "posture_transitions",
    )

    def from_landmark_payload(
        self,
        payload: LandmarkPayload,
        *,
        timestamp_ms: int,
        capture_interval_ms: int = 3000,
    ) -> FrameObservation:
        """Delegate raw landmark keypoint extraction to the shared CV feature extractor."""
        return extract_features_from_landmark_payload(
            payload,
            timestamp_ms=timestamp_ms,
            capture_interval_ms=capture_interval_ms,
        )

    def extract_window_features(self, observations: Sequence[FrameObservation]) -> ConfidenceFeatureVector:
        """Compute normalized temporal posture, gaze, facial, and movement features."""
        if not observations:
            return ConfidenceFeatureVector(
                sample_count=0,
                window_duration_seconds=0.0,
                face_visibility_ratio=0.0,
                face_centered_ratio=0.0,
                shoulders_visible_ratio=0.0,
                head_movement_events=0,
                body_movement_events=0,
                looking_away_streaks=0,
                posture_transitions=0,
                low_lighting_ratio=0.0,
            )

        ordered = sorted(observations, key=lambda o: o.timestamp_ms)
        total = len(ordered)
        span_ms = max(
            ordered[-1].timestamp_ms - ordered[0].timestamp_ms,
            sum((o.capture_interval_ms or 3000) for o in ordered),
        )

        face_vis_cnt = sum(1 for o in ordered if o.face_visible)
        face_cent_cnt = sum(1 for o in ordered if o.face_centered)
        sh_vis_cnt = sum(1 for o in ordered if o.shoulders_visible)
        low_light_cnt = sum(1 for o in ordered if "low_lighting" in o.quality_flags)

        gaze_known = [o for o in ordered if o.approx_camera_gaze != "unavailable"]
        gaze_cam_cnt = sum(1 for o in gaze_known if o.approx_camera_gaze == "toward_camera")
        gaze_away_cnt = sum(1 for o in gaze_known if o.approx_camera_gaze == "away_from_camera")

        yaws = [abs(o.head_yaw_deg) for o in ordered if o.head_yaw_deg is not None]
        abs_pitches = [abs(o.head_pitch_deg) for o in ordered if o.head_pitch_deg is not None]
        raw_pitches = [o.head_pitch_deg for o in ordered if o.head_pitch_deg is not None]
        rolls = [abs(o.head_roll_deg) for o in ordered if o.head_roll_deg is not None]
        sh_tilts = [o.shoulder_tilt_deg for o in ordered if o.shoulder_tilt_deg is not None]

        necks: list[float] = []
        inclinations: list[float] = []
        sh_widths: list[float] = []
        head_sh_ys: list[float] = []
        smiles: list[float] = []
        mouth_opens: list[float] = []
        eye_opens: list[float] = []

        for o in ordered:
            if o.body_features is not None:
                if o.body_features.neck_inclination_deg is not None:
                    necks.append(o.body_features.neck_inclination_deg)
                if o.body_features.upper_body_inclination_deg is not None:
                    inclinations.append(o.body_features.upper_body_inclination_deg)
                if o.body_features.shoulder_width_ratio is not None:
                    sh_widths.append(o.body_features.shoulder_width_ratio)
                if o.body_features.head_to_shoulder_ratio_y is not None:
                    head_sh_ys.append(o.body_features.head_to_shoulder_ratio_y)
            if o.expression_features is not None:
                if o.expression_features.smile_ratio is not None:
                    smiles.append(o.expression_features.smile_ratio)
                if o.expression_features.mouth_open_ratio is not None:
                    mouth_opens.append(o.expression_features.mouth_open_ratio)
                probs = [
                    p
                    for p in (
                        o.expression_features.left_eye_open_prob,
                        o.expression_features.right_eye_open_prob,
                    )
                    if p is not None
                ]
                if probs:
                    eye_opens.append(sum(probs) / len(probs))

        # Temporal movement & streak counters
        head_moves = 0
        body_moves = 0
        looking_away_streaks = 0
        current_away_run = 0
        posture_transitions = 0

        prev_yaw: float | None = None
        prev_pitch: float | None = None
        prev_sh_mid: tuple[float, float] | None = None
        prev_head_center: tuple[float, float] | None = None
        prev_posture: str | None = None

        for o in ordered:
            if o.head_yaw_deg is not None and o.head_pitch_deg is not None:
                if prev_yaw is not None and prev_pitch is not None:
                    if abs(o.head_yaw_deg - prev_yaw) > 15.0 or abs(o.head_pitch_deg - prev_pitch) > 12.0:
                        head_moves += 1
                prev_yaw, prev_pitch = o.head_yaw_deg, o.head_pitch_deg

            if o.approx_camera_gaze == "away_from_camera":
                current_away_run += 1
                if current_away_run == 2:
                    looking_away_streaks += 1
            else:
                current_away_run = 0

            # Body movement detected from shoulder midpoint shift or large head-center shift
            moved_body = False
            if (
                o.body_features is not None
                and o.body_features.left_shoulder_x is not None
                and o.body_features.right_shoulder_x is not None
                and o.body_features.left_shoulder_y is not None
                and o.body_features.right_shoulder_y is not None
            ):
                mid = (
                    (o.body_features.left_shoulder_x + o.body_features.right_shoulder_x) / 2.0,
                    (o.body_features.left_shoulder_y + o.body_features.right_shoulder_y) / 2.0,
                )
                if prev_sh_mid is not None:
                    shift = ((mid[0] - prev_sh_mid[0]) ** 2 + (mid[1] - prev_sh_mid[1]) ** 2) ** 0.5
                    if shift > 0.08:
                        moved_body = True
                prev_sh_mid = mid

            if o.head_center_x is not None and o.head_center_y is not None:
                hc = (o.head_center_x, o.head_center_y)
                if prev_head_center is not None and not moved_body:
                    hc_shift = ((hc[0] - prev_head_center[0]) ** 2 + (hc[1] - prev_head_center[1]) ** 2) ** 0.5
                    if hc_shift > 0.12:
                        moved_body = True
                prev_head_center = hc

            if moved_body:
                body_moves += 1

            cur_posture = (
                o.body_features.sitting_posture_status
                if o.body_features is not None
                else o.upper_body_distance_status
            )
            if cur_posture != "unavailable":
                if prev_posture is not None and cur_posture != prev_posture:
                    posture_transitions += 1
                prev_posture = cur_posture

        return ConfidenceFeatureVector(
            sample_count=total,
            window_duration_seconds=round(span_ms / 1000.0, 2),
            face_visibility_ratio=round(face_vis_cnt / total, 3),
            face_centered_ratio=round(face_cent_cnt / total, 3),
            toward_camera_gaze_ratio=round(gaze_cam_cnt / len(gaze_known), 3) if gaze_known else None,
            away_gaze_ratio=round(gaze_away_cnt / len(gaze_known), 3) if gaze_known else None,
            mean_abs_yaw_deg=_safe_mean(yaws),
            mean_abs_pitch_deg=_safe_mean(abs_pitches),
            mean_pitch_deg=_safe_mean(raw_pitches),
            mean_abs_roll_deg=_safe_mean(rolls),
            mean_shoulder_tilt_deg=_safe_mean(sh_tilts),
            mean_neck_inclination_deg=_safe_mean(necks),
            mean_upper_body_inclination_deg=_safe_mean(inclinations),
            mean_shoulder_width_ratio=_safe_mean(sh_widths),
            mean_head_to_shoulder_ratio_y=_safe_mean(head_sh_ys),
            shoulders_visible_ratio=round(sh_vis_cnt / total, 3),
            mean_smile_ratio=_safe_mean(smiles),
            mean_mouth_open_ratio=_safe_mean(mouth_opens),
            mean_eye_open_prob=_safe_mean(eye_opens),
            head_movement_events=head_moves,
            body_movement_events=body_moves,
            looking_away_streaks=looking_away_streaks,
            posture_transitions=posture_transitions,
            low_lighting_ratio=round(low_light_cnt / total, 3),
        )

    def to_model_row(self, fv: ConfidenceFeatureVector) -> list[float]:
        """Convert ConfidenceFeatureVector into ordered numeric vector for tree models."""
        mapping = fv.model_dump()
        return [float(mapping.get(col) or 0.0) for col in self.MODEL_FEATURE_COLUMNS]
