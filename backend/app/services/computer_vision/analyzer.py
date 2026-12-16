"""Lightweight, privacy-preserving visual presentation analyzer using MediaPipe & OpenCV."""

from __future__ import annotations

import cv2
import mediapipe as mp
import numpy as np

from app.schemas.vision import FrameObservation, QualityFlag, VisualPresentationSummary
from app.services.computer_vision.feature_extractor import extract_observation_from_mediapipe


class VisualPresentationAnalyzer:
    """Analyzes observable framing, approximate gaze, head pose, and upper-body posture.

    Policy:
    - Does NOT perform emotion recognition or infer psychological confidence/honesty.
    - Discards raw frames immediately after landmark extraction.
    - Uses frame sampling so live UI and CPU stay responsive.
    """

    def __init__(self, sample_fps: float = 3.0, capture_interval_ms: int = 3000) -> None:
        self.sample_fps = max(0.5, sample_fps)
        self.capture_interval_ms = max(500, capture_interval_ms)
        self._face_mesh = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=2,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        try:
            self._pose = mp.solutions.pose.Pose(
                static_image_mode=False,
                model_complexity=1,  # Bundled offline in mediapipe package
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
        except Exception:
            self._pose = None

    def close(self) -> None:
        self._face_mesh.close()
        if self._pose is not None:
            self._pose.close()

    def analyze_frame(self, bgr_frame: np.ndarray, timestamp_ms: int) -> FrameObservation:
        """Analyze a single BGR image frame without persisting image data."""
        gray = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2GRAY)
        luma = float(np.mean(gray))
        luma_std = float(np.std(gray))

        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        face_res = self._face_mesh.process(rgb)
        pose_res = self._pose.process(rgb) if self._pose is not None else None
        faces = face_res.multi_face_landmarks or []

        return extract_observation_from_mediapipe(
            timestamp_ms=timestamp_ms,
            face_landmarks_list=faces,
            pose_landmarks=pose_res.pose_landmarks if pose_res is not None else None,
            brightness_luma=luma,
            luma_std=luma_std,
            sample_fps=self.sample_fps,
            capture_interval_ms=self.capture_interval_ms,
        )

    def analyze_sampled_frames(self, frames_with_ts: list[tuple[int, np.ndarray]]) -> list[FrameObservation]:
        """Sample frames according to configured sample_fps and discard raw images after inference."""
        if not frames_with_ts:
            return []
        min_interval_ms = int(1000.0 / self.sample_fps)
        observations: list[FrameObservation] = []
        last_ts = -min_interval_ms
        for ts_ms, frame in sorted(frames_with_ts, key=lambda item: item[0]):
            if ts_ms - last_ts >= min_interval_ms:
                observations.append(self.analyze_frame(frame, ts_ms))
                last_ts = ts_ms
        return observations


def summarize_visual_observations(
    observations: list[FrameObservation],
    sample_interval_seconds: float | None = None,
) -> VisualPresentationSummary:
    """Aggregate frame-level observations into observable Presentation Delivery metrics."""
    if not observations:
        return VisualPresentationSummary(
            total_frames_analyzed=0,
            face_visibility_percentage=0.0,
            face_centered_percentage=0.0,
            approx_camera_gaze_percentage=None,
            camera_gaze_duration_seconds=0.0,
            off_camera_gaze_duration_seconds=0.0,
            excessive_head_movement_events=0,
            upper_body_visible_percentage=0.0,
            posture_alignment_ok_percentage=None,
            observations=["No visual frames were analyzed (camera disabled or unavailable)."],
            suggestions=[],
        )

    effective_interval = (
        sample_interval_seconds
        if sample_interval_seconds is not None
        else round(
            sum((o.capture_interval_ms or 3000) for o in observations) / (len(observations) * 1000.0),
            2,
        )
    )

    total = len(observations)
    face_vis = sum(1 for o in observations if o.face_visible)
    face_cent = sum(1 for o in observations if o.face_centered)
    gaze_known = [o for o in observations if o.approx_camera_gaze != "unavailable"]
    gaze_cam = sum(1 for o in gaze_known if o.approx_camera_gaze == "toward_camera")
    gaze_away = sum(1 for o in gaze_known if o.approx_camera_gaze == "away_from_camera")

    # Detect excessive head yaw/pitch jumps between sampled frames
    excessive_moves = 0
    prev_yaw: float | None = None
    prev_pitch: float | None = None
    for o in observations:
        if o.head_yaw_deg is not None and o.head_pitch_deg is not None:
            if prev_yaw is not None and prev_pitch is not None:
                if abs(o.head_yaw_deg - prev_yaw) > 15.0 or abs(o.head_pitch_deg - prev_pitch) > 12.0:
                    excessive_moves += 1
            prev_yaw, prev_pitch = o.head_yaw_deg, o.head_pitch_deg

    sh_vis = [o for o in observations if o.shoulders_visible]
    posture_ok = [o for o in sh_vis if (o.shoulder_tilt_deg or 0.0) <= 10.0 and o.upper_body_distance_status == "good"]
    slouched_count = sum(
        1 for o in sh_vis if o.body_features and o.body_features.sitting_posture_status == "slouched"
    )

    issues: list[QualityFlag] = []
    for o in observations:
        for flag in o.quality_flags:
            if flag not in issues:
                issues.append(flag)

    face_vis_pct = round((face_vis / total) * 100.0, 1)
    face_cent_pct = round((face_cent / total) * 100.0, 1)
    gaze_pct = round((gaze_cam / len(gaze_known)) * 100.0, 1) if gaze_known else None
    ub_pct = round((len(sh_vis) / total) * 100.0, 1)
    posture_pct = round((len(posture_ok) / len(sh_vis)) * 100.0, 1) if sh_vis else None

    obs_msgs: list[str] = []
    sug_msgs: list[str] = []

    if face_vis_pct < 80.0:
        obs_msgs.append(f"Face was visible in {face_vis_pct}% of sampled frames.")
        sug_msgs.append("Position your device at eye level and stay centered within the camera frame.")
    elif face_cent_pct < 70.0:
        obs_msgs.append(f"Face was outside the preferred center zone in {round(100.0 - face_cent_pct, 1)}% of frames.")
        sug_msgs.append("Move slightly farther from the camera so your head and shoulders stay centered.")
    else:
        obs_msgs.append(f"Face remained clearly framed and visible in {face_vis_pct}% of sampled frames.")

    if "low_lighting" in issues:
        obs_msgs.append("Low lighting detected in camera frames.")
        sug_msgs.append("Face a light source or brighten your room so facial landmarks remain reliable.")
    if ub_pct < 50.0:
        obs_msgs.append(f"Upper-body shoulders were visible in only {ub_pct}% of frames.")
        sug_msgs.append("Tilt or distance your camera slightly so your upper shoulders are visible.")
    elif slouched_count > max(1, len(sh_vis) // 3):
        obs_msgs.append("Forward slouching or low head-to-shoulder posture was observed across several captures.")
        sug_msgs.append("Sit upright with shoulders level and keep your screen at eye height.")
    if gaze_pct is not None and gaze_pct < 55.0:
        obs_msgs.append(
            f"Approximate camera-directed gaze was observed for {gaze_pct}% of measurable frames (subject to camera/glasses angle)."
        )
        sug_msgs.append("Keep notes close to the webcam lens if reading prompts.")

    return VisualPresentationSummary(
        total_frames_analyzed=total,
        face_visibility_percentage=face_vis_pct,
        face_centered_percentage=face_cent_pct,
        approx_camera_gaze_percentage=gaze_pct,
        camera_gaze_duration_seconds=round(gaze_cam * effective_interval, 2),
        off_camera_gaze_duration_seconds=round(gaze_away * effective_interval, 2),
        excessive_head_movement_events=excessive_moves,
        upper_body_visible_percentage=ub_pct,
        posture_alignment_ok_percentage=posture_pct,
        quality_issues_detected=issues,
        observations=obs_msgs,
        suggestions=sug_msgs,
    )
