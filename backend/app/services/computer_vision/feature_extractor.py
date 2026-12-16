"""MediaPipe landmark-to-numerical-feature extractor for 3-second confidence & posture capture."""

from __future__ import annotations

import math
from typing import Any, Sequence

from app.schemas.vision import (
    BodyPostureFeatures,
    FacialExpressionFeatures,
    FrameObservation,
    LandmarkPayload,
    LandmarkPoint,
    QualityFlag,
    SittingPostureStatus,
)


def _dist2d(a_x: float, a_y: float, b_x: float, b_y: float) -> float:
    return math.hypot(a_x - b_x, a_y - b_y)


def _pt_from_mp(lm: Sequence[Any], idx: int) -> LandmarkPoint | None:
    if idx < 0 or idx >= len(lm):
        return None
    p = lm[idx]
    return LandmarkPoint(
        x=float(p.x),
        y=float(p.y),
        z=float(getattr(p, "z", 0.0)),
        visibility=float(getattr(p, "visibility", 1.0)),
    )


def extract_face_features(
    *,
    nose: LandmarkPoint | None,
    left_eye_outer: LandmarkPoint | None,
    left_eye_inner: LandmarkPoint | None,
    right_eye_outer: LandmarkPoint | None,
    right_eye_inner: LandmarkPoint | None,
    left_iris: LandmarkPoint | None,
    right_iris: LandmarkPoint | None,
    forehead: LandmarkPoint | None,
    chin: LandmarkPoint | None,
    mouth_left: LandmarkPoint | None,
    mouth_right: LandmarkPoint | None,
    upper_lip: LandmarkPoint | None,
    lower_lip: LandmarkPoint | None,
    all_face_xs: list[float] | None = None,
    all_face_ys: list[float] | None = None,
    face_count: int = 1,
    brightness_luma: float = 128.0,
    luma_std: float | None = None,
    existing_expression: FacialExpressionFeatures | None = None,
) -> dict[str, Any]:
    """Compute observable head position, tilt, visibility, gaze, and facial geometry."""
    quality_flags: list[QualityFlag] = []
    if brightness_luma < 45.0:
        quality_flags.append("low_lighting")
    if luma_std is not None and luma_std < 6.5:
        quality_flags.append("camera_obstructed")

    face_visible = face_count > 0 and (nose is not None or (all_face_xs is not None and len(all_face_xs) > 0))
    if face_count > 1:
        quality_flags.append("multiple_faces")

    if not face_visible:
        quality_flags.append("face_outside_frame")
        return {
            "face_visible": False,
            "face_count": face_count,
            "face_centered": False,
            "face_partially_outside": False,
            "head_center_x": None,
            "head_center_y": None,
            "face_box_area_ratio": None,
            "head_yaw_deg": None,
            "head_pitch_deg": None,
            "head_roll_deg": None,
            "approx_camera_gaze": "unavailable",
            "gaze_horizontal_offset": None,
            "gaze_vertical_offset": None,
            "expression_features": existing_expression,
            "quality_flags": list(dict.fromkeys(quality_flags)),
        }

    # Bounding box from full mesh or key landmarks
    if all_face_xs and all_face_ys:
        min_x, max_x = min(all_face_xs), max(all_face_xs)
        min_y, max_y = min(all_face_ys), max(all_face_ys)
    else:
        pts = [
            p
            for p in (nose, left_eye_outer, right_eye_outer, forehead, chin, mouth_left, mouth_right)
            if p is not None
        ]
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

    cx = round((min_x + max_x) / 2.0, 4)
    cy = round((min_y + max_y) / 2.0, 4)
    area_ratio = round(max(0.0, (max_x - min_x) * (max_y - min_y)), 4)

    face_partially_outside = min_x < 0.02 or max_x > 0.98 or min_y < 0.02 or max_y > 0.98
    face_centered = (0.28 <= cx <= 0.72) and (0.20 <= cy <= 0.78) and not face_partially_outside
    if face_partially_outside or not face_centered:
        quality_flags.append("poor_framing")

    yaw_deg: float | None = None
    pitch_deg: float | None = None
    roll_deg: float | None = None
    gaze_status = "unavailable"
    gaze_h_offset: float | None = None
    gaze_v_offset: float | None = None

    if nose is not None and left_eye_outer is not None and right_eye_outer is not None:
        eye_mid_x = (left_eye_outer.x + right_eye_outer.x) / 2.0
        eye_mid_y = (left_eye_outer.y + right_eye_outer.y) / 2.0
        eye_span = max(1e-4, abs(right_eye_outer.x - left_eye_outer.x))

        yaw_deg = round(((nose.x - eye_mid_x) / eye_span) * 65.0, 1)

        if forehead is not None and chin is not None:
            face_h = max(1e-4, abs(chin.y - forehead.y))
            pitch_deg = round((((nose.y - eye_mid_y) / face_h) - 0.22) * 80.0, 1)
        else:
            pitch_deg = round((((nose.y - eye_mid_y) / eye_span) - 0.35) * 60.0, 1)

        dy = right_eye_outer.y - left_eye_outer.y
        dx = max(1e-4, right_eye_outer.x - left_eye_outer.x)
        roll_deg = round(math.degrees(math.atan2(dy, dx)), 1)

        # Eye gaze direction (iris ratio + head orientation)
        if left_iris is not None and left_eye_inner is not None:
            eye_w = max(1e-4, abs(left_eye_inner.x - left_eye_outer.x))
            iris_ratio = (left_iris.x - left_eye_outer.x) / eye_w
            gaze_h_offset = round(iris_ratio - 0.5, 3)
            gaze_v_offset = round((left_iris.y - left_eye_outer.y) / eye_w, 3)
            iris_centered = 0.28 <= iris_ratio <= 0.72
            head_forward = abs(yaw_deg) <= 18.0 and abs(pitch_deg) <= 16.0
            gaze_status = "toward_camera" if (iris_centered and head_forward) else "away_from_camera"
        else:
            gaze_h_offset = round((nose.x - eye_mid_x) / eye_span, 3)
            gaze_v_offset = round((pitch_deg or 0.0) / 45.0, 3)
            head_forward = abs(yaw_deg) <= 18.0 and abs(pitch_deg) <= 16.0
            gaze_status = "toward_camera" if head_forward else "away_from_camera"

    # Observable geometric facial expression ratios (never emotion classification)
    expr = existing_expression
    if expr is None and (mouth_left is not None and mouth_right is not None):
        mouth_w = _dist2d(mouth_left.x, mouth_left.y, mouth_right.x, mouth_right.y)
        ref_w = (
            _dist2d(left_eye_outer.x, left_eye_outer.y, right_eye_outer.x, right_eye_outer.y)
            if (left_eye_outer is not None and right_eye_outer is not None)
            else max(1e-4, max_x - min_x)
        )
        smile_ratio = round(mouth_w / max(1e-4, ref_w), 3)
        mouth_open = (
            round(_dist2d(upper_lip.x, upper_lip.y, lower_lip.x, lower_lip.y) / max(1e-4, mouth_w), 3)
            if (upper_lip is not None and lower_lip is not None)
            else None
        )
        brow_eye = (
            round(abs(left_eye_outer.y - forehead.y) / max(1e-4, ref_w), 3)
            if (left_eye_outer is not None and forehead is not None)
            else None
        )
        expr = FacialExpressionFeatures(
            mouth_open_ratio=mouth_open,
            smile_ratio=smile_ratio,
            brow_eye_distance_ratio=brow_eye,
        )

    return {
        "face_visible": True,
        "face_count": face_count,
        "face_centered": face_centered,
        "face_partially_outside": face_partially_outside,
        "head_center_x": cx,
        "head_center_y": cy,
        "face_box_area_ratio": area_ratio,
        "head_yaw_deg": yaw_deg,
        "head_pitch_deg": pitch_deg,
        "head_roll_deg": roll_deg,
        "approx_camera_gaze": gaze_status,
        "gaze_horizontal_offset": gaze_h_offset,
        "gaze_vertical_offset": gaze_v_offset,
        "expression_features": expr,
        "quality_flags": list(dict.fromkeys(quality_flags)),
    }


def extract_body_features(
    *,
    left_shoulder: LandmarkPoint | None,
    right_shoulder: LandmarkPoint | None,
    left_hip: LandmarkPoint | None = None,
    right_hip: LandmarkPoint | None = None,
    head_center_x: float | None = None,
    head_center_y: float | None = None,
    head_pitch_deg: float | None = None,
    visibility_threshold: float = 0.45,
) -> tuple[bool, float | None, str, BodyPostureFeatures]:
    """Compute shoulder positions, shoulder alignment, neck alignment, upper-body inclination, and sitting posture."""
    l_vis_ok = left_shoulder is not None and left_shoulder.visibility >= visibility_threshold
    r_vis_ok = right_shoulder is not None and right_shoulder.visibility >= visibility_threshold

    if not (l_vis_ok and r_vis_ok and left_shoulder is not None and right_shoulder is not None):
        return (
            False,
            None,
            "unavailable",
            BodyPostureFeatures(
                left_shoulder_x=round(left_shoulder.x, 4) if left_shoulder else None,
                left_shoulder_y=round(left_shoulder.y, 4) if left_shoulder else None,
                left_shoulder_visibility=round(left_shoulder.visibility, 3) if left_shoulder else None,
                right_shoulder_x=round(right_shoulder.x, 4) if right_shoulder else None,
                right_shoulder_y=round(right_shoulder.y, 4) if right_shoulder else None,
                right_shoulder_visibility=round(right_shoulder.visibility, 3) if right_shoulder else None,
                sitting_posture_status="unavailable",
            ),
        )

    s_dx = abs(left_shoulder.x - right_shoulder.x)
    s_dy = left_shoulder.y - right_shoulder.y
    shoulder_tilt_deg = round(abs(math.degrees(math.atan2(s_dy, max(1e-4, s_dx)))), 1)
    shoulder_width_ratio = round(s_dx, 4)

    if s_dx > 0.68:
        distance_status = "too_close"
    elif s_dx < 0.20:
        distance_status = "too_far"
    else:
        distance_status = "good"

    sh_mid_x = (left_shoulder.x + right_shoulder.x) / 2.0
    sh_mid_y = (left_shoulder.y + right_shoulder.y) / 2.0

    # Head-to-shoulder & neck alignment
    head_sh_offset_x: float | None = None
    head_sh_ratio_y: float | None = None
    neck_inclination_deg: float | None = None
    neck_offset_x: float | None = None
    head_shoulder_aligned: bool | None = None

    if head_center_x is not None and head_center_y is not None:
        head_sh_offset_x = round(head_center_x - sh_mid_x, 4)
        neck_offset_x = round(abs(head_sh_offset_x) / max(1e-4, s_dx), 3)
        dy_neck = max(1e-4, sh_mid_y - head_center_y)
        head_sh_ratio_y = round(dy_neck / max(1e-4, s_dx), 3)
        neck_inclination_deg = round(abs(math.degrees(math.atan2(abs(head_sh_offset_x), dy_neck))), 1)
        head_shoulder_aligned = (abs(head_sh_offset_x) <= max(0.08, s_dx * 0.22)) and (neck_inclination_deg <= 15.0)

    # Upper-body inclination using shoulder-to-hip torso axis when hips are visible, else shoulder-depth/tilt proxy
    upper_body_inclination_deg: float | None = None
    if (
        left_hip is not None
        and right_hip is not None
        and left_hip.visibility >= visibility_threshold
        and right_hip.visibility >= visibility_threshold
    ):
        hip_mid_x = (left_hip.x + right_hip.x) / 2.0
        hip_mid_y = (left_hip.y + right_hip.y) / 2.0
        torso_dx = abs(sh_mid_x - hip_mid_x)
        torso_dy = max(1e-4, hip_mid_y - sh_mid_y)
        upper_body_inclination_deg = round(math.degrees(math.atan2(torso_dx, torso_dy)), 1)
    elif neck_inclination_deg is not None:
        upper_body_inclination_deg = neck_inclination_deg
    else:
        upper_body_inclination_deg = shoulder_tilt_deg

    # Determine sitting posture status strictly from geometric measurements
    sitting_status: SittingPostureStatus
    if distance_status == "too_close":
        sitting_status = "too_close"
    elif distance_status == "too_far":
        sitting_status = "too_far"
    elif (head_sh_ratio_y is not None and head_sh_ratio_y < 0.28) or (
        head_pitch_deg is not None and head_pitch_deg > 20.0
    ):
        sitting_status = "slouched"
    elif shoulder_tilt_deg > 10.0 or (upper_body_inclination_deg is not None and upper_body_inclination_deg > 14.0):
        sitting_status = "leaning"
    else:
        sitting_status = "upright"

    body = BodyPostureFeatures(
        left_shoulder_x=round(left_shoulder.x, 4),
        left_shoulder_y=round(left_shoulder.y, 4),
        left_shoulder_visibility=round(left_shoulder.visibility, 3),
        right_shoulder_x=round(right_shoulder.x, 4),
        right_shoulder_y=round(right_shoulder.y, 4),
        right_shoulder_visibility=round(right_shoulder.visibility, 3),
        shoulder_width_ratio=shoulder_width_ratio,
        neck_inclination_deg=neck_inclination_deg,
        neck_offset_x=neck_offset_x,
        upper_body_inclination_deg=upper_body_inclination_deg,
        sitting_posture_status=sitting_status,
        head_to_shoulder_offset_x=head_sh_offset_x,
        head_to_shoulder_ratio_y=head_sh_ratio_y,
        head_shoulder_aligned=head_shoulder_aligned,
    )
    return True, shoulder_tilt_deg, distance_status, body


def compute_prediction_metadata(
    obs: FrameObservation,
    *,
    detector: str = "mediapipe",
    processing_fps: float = 2.0,
    capture_interval_ms: int = 3000,
) -> dict[str, Any]:
    """Build transparent, non-diagnostic capture and landmark-completeness metadata."""
    missing: list[str] = []
    if not obs.face_visible:
        missing.append("face")
    if obs.head_yaw_deg is None:
        missing.append("head_pose")
    if obs.approx_camera_gaze == "unavailable":
        missing.append("eye_gaze")
    if not obs.shoulders_visible:
        missing.append("shoulders")
    if obs.expression_features is None:
        missing.append("facial_expression_geometry")

    total_groups = 5
    completeness = round((total_groups - len(missing)) / total_groups, 2)
    return {
        "detector": detector,
        "frame_processing_fps": processing_fps,
        "capture_interval_ms": capture_interval_ms,
        "landmark_completeness": completeness,
        "missing_landmarks": missing,
        "low_light_detected": "low_lighting" in obs.quality_flags,
        "framing_ready": obs.face_visible and obs.face_centered and not obs.face_partially_outside,
        "posture_flag": obs.body_features.sitting_posture_status if obs.body_features else "unavailable",
        "gaze_flag": obs.approx_camera_gaze,
    }


def extract_observation_from_mediapipe(
    *,
    timestamp_ms: int,
    face_landmarks_list: Sequence[Any],
    pose_landmarks: Any | None,
    brightness_luma: float,
    luma_std: float | None = None,
    sample_fps: float = 3.0,
    capture_interval_ms: int = 3000,
) -> FrameObservation:
    """Extract a complete FrameObservation from MediaPipe FaceMesh & Pose outputs."""
    face_count = len(face_landmarks_list)
    if face_count > 0:
        lm = face_landmarks_list[0].landmark
        all_xs = [float(p.x) for p in lm]
        all_ys = [float(p.y) for p in lm]
        face_dict = extract_face_features(
            nose=_pt_from_mp(lm, 1),
            left_eye_outer=_pt_from_mp(lm, 33),
            left_eye_inner=_pt_from_mp(lm, 133),
            right_eye_outer=_pt_from_mp(lm, 263),
            right_eye_inner=_pt_from_mp(lm, 362),
            left_iris=_pt_from_mp(lm, 468),
            right_iris=_pt_from_mp(lm, 473),
            forehead=_pt_from_mp(lm, 10),
            chin=_pt_from_mp(lm, 152),
            mouth_left=_pt_from_mp(lm, 61),
            mouth_right=_pt_from_mp(lm, 291),
            upper_lip=_pt_from_mp(lm, 13),
            lower_lip=_pt_from_mp(lm, 14),
            all_face_xs=all_xs,
            all_face_ys=all_ys,
            face_count=face_count,
            brightness_luma=brightness_luma,
            luma_std=luma_std,
        )
    else:
        face_dict = extract_face_features(
            nose=None,
            left_eye_outer=None,
            left_eye_inner=None,
            right_eye_outer=None,
            right_eye_inner=None,
            left_iris=None,
            right_iris=None,
            forehead=None,
            chin=None,
            mouth_left=None,
            mouth_right=None,
            upper_lip=None,
            lower_lip=None,
            face_count=0,
            brightness_luma=brightness_luma,
            luma_std=luma_std,
        )

    plm = pose_landmarks.landmark if pose_landmarks is not None else []
    sh_vis, sh_tilt, dist_status, body = extract_body_features(
        left_shoulder=_pt_from_mp(plm, 11) if plm else None,
        right_shoulder=_pt_from_mp(plm, 12) if plm else None,
        left_hip=_pt_from_mp(plm, 23) if plm else None,
        right_hip=_pt_from_mp(plm, 24) if plm else None,
        head_center_x=face_dict["head_center_x"],
        head_center_y=face_dict["head_center_y"],
        head_pitch_deg=face_dict["head_pitch_deg"],
    )

    obs = FrameObservation(
        timestamp_ms=timestamp_ms,
        face_visible=face_dict["face_visible"],
        face_count=face_dict["face_count"],
        face_centered=face_dict["face_centered"],
        face_partially_outside=face_dict["face_partially_outside"],
        approx_camera_gaze=face_dict["approx_camera_gaze"],
        head_center_x=face_dict["head_center_x"],
        head_center_y=face_dict["head_center_y"],
        face_box_area_ratio=face_dict["face_box_area_ratio"],
        head_yaw_deg=face_dict["head_yaw_deg"],
        head_pitch_deg=face_dict["head_pitch_deg"],
        head_roll_deg=face_dict["head_roll_deg"],
        gaze_horizontal_offset=face_dict["gaze_horizontal_offset"],
        gaze_vertical_offset=face_dict["gaze_vertical_offset"],
        shoulders_visible=sh_vis,
        shoulder_tilt_deg=sh_tilt,
        upper_body_distance_status=dist_status,  # type: ignore[arg-type]
        brightness_luma=round(brightness_luma, 1),
        quality_flags=face_dict["quality_flags"],
        expression_features=face_dict["expression_features"],
        body_features=body,
        capture_interval_ms=capture_interval_ms,
    )
    obs.prediction_metadata = compute_prediction_metadata(
        obs,
        detector="mediapipe_facemesh_pose",
        processing_fps=sample_fps,
        capture_interval_ms=capture_interval_ms,
    )
    return obs


def extract_features_from_landmark_payload(
    payload: LandmarkPayload,
    *,
    timestamp_ms: int,
    capture_interval_ms: int = 3000,
    processing_fps: float = 2.0,
) -> FrameObservation:
    """Compute full Face + Body numerical features from lightweight client-sent MediaPipe/ML Kit landmarks."""
    face_dict = extract_face_features(
        nose=payload.nose,
        left_eye_outer=payload.left_eye_outer,
        left_eye_inner=payload.left_eye_inner,
        right_eye_outer=payload.right_eye_outer,
        right_eye_inner=payload.right_eye_inner,
        left_iris=payload.left_iris,
        right_iris=payload.right_iris,
        forehead=payload.forehead,
        chin=payload.chin,
        mouth_left=payload.mouth_left,
        mouth_right=payload.mouth_right,
        upper_lip=payload.upper_lip,
        lower_lip=payload.lower_lip,
        face_count=payload.face_count,
        brightness_luma=payload.brightness_luma,
        luma_std=payload.luma_std,
        existing_expression=payload.expression_features,
    )

    sh_vis, sh_tilt, dist_status, body = extract_body_features(
        left_shoulder=payload.left_shoulder,
        right_shoulder=payload.right_shoulder,
        left_hip=payload.left_hip,
        right_hip=payload.right_hip,
        head_center_x=face_dict["head_center_x"],
        head_center_y=face_dict["head_center_y"],
        head_pitch_deg=face_dict["head_pitch_deg"],
    )

    obs = FrameObservation(
        timestamp_ms=timestamp_ms,
        face_visible=face_dict["face_visible"],
        face_count=face_dict["face_count"],
        face_centered=face_dict["face_centered"],
        face_partially_outside=face_dict["face_partially_outside"],
        approx_camera_gaze=face_dict["approx_camera_gaze"],
        head_center_x=face_dict["head_center_x"],
        head_center_y=face_dict["head_center_y"],
        face_box_area_ratio=face_dict["face_box_area_ratio"],
        head_yaw_deg=face_dict["head_yaw_deg"],
        head_pitch_deg=face_dict["head_pitch_deg"],
        head_roll_deg=face_dict["head_roll_deg"],
        gaze_horizontal_offset=face_dict["gaze_horizontal_offset"],
        gaze_vertical_offset=face_dict["gaze_vertical_offset"],
        shoulders_visible=sh_vis,
        shoulder_tilt_deg=sh_tilt,
        upper_body_distance_status=dist_status,  # type: ignore[arg-type]
        brightness_luma=round(payload.brightness_luma, 1),
        quality_flags=face_dict["quality_flags"],
        expression_features=face_dict["expression_features"],
        body_features=body,
        capture_interval_ms=capture_interval_ms,
    )
    obs.prediction_metadata = compute_prediction_metadata(
        obs,
        detector="on_device_mediapipe_landmarks",
        processing_fps=processing_fps,
        capture_interval_ms=capture_interval_ms,
    )
    return obs
