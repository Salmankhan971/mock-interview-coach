"""Pydantic schemas for ethical, non-psychological visual presentation & 3-second feature capture."""

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

QualityFlag = Literal["low_lighting", "camera_obstructed", "poor_framing", "face_outside_frame", "multiple_faces"]
SittingPostureStatus = Literal["upright", "leaning", "slouched", "too_close", "too_far", "unavailable"]
FORBIDDEN_PRIVACY_KEYS = frozenset(
    {"raw_frame", "video_frame", "video_bytes", "image_bytes", "image_base64", "face_embedding", "biometric_template"}
)


class LandmarkPoint(BaseModel):
    x: float
    y: float
    z: float = 0.0
    visibility: float = Field(default=1.0, ge=0.0, le=1.0)


class FacialExpressionFeatures(BaseModel):
    """Observable geometric facial ratios — never psychological emotion labels."""

    mouth_open_ratio: float | None = Field(default=None, ge=0.0)
    smile_ratio: float | None = Field(default=None, ge=0.0)
    brow_eye_distance_ratio: float | None = Field(default=None, ge=0.0)
    eye_aspect_ratio: float | None = Field(default=None, ge=0.0)
    left_eye_open_prob: float | None = Field(default=None, ge=0.0, le=1.0)
    right_eye_open_prob: float | None = Field(default=None, ge=0.0, le=1.0)
    smiling_prob: float | None = Field(default=None, ge=0.0, le=1.0)


class BodyPostureFeatures(BaseModel):
    """Observable upper-body shoulder, neck, and sitting posture metrics."""

    left_shoulder_x: float | None = None
    left_shoulder_y: float | None = None
    left_shoulder_visibility: float | None = Field(default=None, ge=0.0, le=1.0)
    right_shoulder_x: float | None = None
    right_shoulder_y: float | None = None
    right_shoulder_visibility: float | None = Field(default=None, ge=0.0, le=1.0)
    shoulder_width_ratio: float | None = Field(default=None, ge=0.0)
    neck_inclination_deg: float | None = None
    neck_offset_x: float | None = None
    upper_body_inclination_deg: float | None = None
    sitting_posture_status: SittingPostureStatus = "unavailable"
    head_to_shoulder_offset_x: float | None = None
    head_to_shoulder_ratio_y: float | None = None
    head_shoulder_aligned: bool | None = None


class LandmarkPayload(BaseModel):
    """Optional lightweight MediaPipe/ML Kit keypoint coordinates sent instead of raw video."""

    nose: LandmarkPoint | None = None
    left_eye_outer: LandmarkPoint | None = None
    left_eye_inner: LandmarkPoint | None = None
    right_eye_outer: LandmarkPoint | None = None
    right_eye_inner: LandmarkPoint | None = None
    left_iris: LandmarkPoint | None = None
    right_iris: LandmarkPoint | None = None
    forehead: LandmarkPoint | None = None
    chin: LandmarkPoint | None = None
    mouth_left: LandmarkPoint | None = None
    mouth_right: LandmarkPoint | None = None
    upper_lip: LandmarkPoint | None = None
    lower_lip: LandmarkPoint | None = None
    left_shoulder: LandmarkPoint | None = None
    right_shoulder: LandmarkPoint | None = None
    left_hip: LandmarkPoint | None = None
    right_hip: LandmarkPoint | None = None
    face_count: int = Field(default=1, ge=0)
    brightness_luma: float = Field(default=128.0, ge=0.0, le=255.0)
    luma_std: float | None = Field(default=None, ge=0.0)
    expression_features: FacialExpressionFeatures | None = None


class FrameObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp_ms: int = Field(ge=0)
    face_visible: bool
    face_count: int = Field(ge=0, le=20)
    face_centered: bool
    face_partially_outside: bool = False
    approx_camera_gaze: Literal["toward_camera", "away_from_camera", "unavailable"]
    head_center_x: float | None = Field(default=None, ge=-0.5, le=1.5)
    head_center_y: float | None = Field(default=None, ge=-0.5, le=1.5)
    face_box_area_ratio: float | None = Field(default=None, ge=0.0, le=1.5)
    head_yaw_deg: float | None = Field(default=None, ge=-180.0, le=180.0)
    head_pitch_deg: float | None = Field(default=None, ge=-180.0, le=180.0)
    head_roll_deg: float | None = Field(default=None, ge=-180.0, le=180.0)
    gaze_horizontal_offset: float | None = Field(default=None, ge=-5.0, le=5.0)
    gaze_vertical_offset: float | None = Field(default=None, ge=-5.0, le=5.0)
    shoulders_visible: bool = False
    shoulder_tilt_deg: float | None = Field(default=None, ge=0.0, le=180.0)
    upper_body_distance_status: Literal["too_close", "good", "too_far", "unavailable"] = "unavailable"
    brightness_luma: float = Field(ge=0.0, le=255.0)
    quality_flags: list[QualityFlag] = Field(default_factory=list)
    expression_features: FacialExpressionFeatures | None = None
    body_features: BodyPostureFeatures | None = None
    capture_interval_ms: int = Field(default=3000, ge=0, le=60000)
    prediction_metadata: dict[str, Any] = Field(default_factory=dict)
    landmarks: LandmarkPayload | None = None

    @model_validator(mode="after")
    def _reject_raw_media_or_biometrics(self) -> "FrameObservation":
        bad_keys = FORBIDDEN_PRIVACY_KEYS.intersection(k.lower() for k in self.prediction_metadata.keys())
        if bad_keys:
            raise ValueError(f"Privacy violation: forbidden keys in prediction_metadata: {sorted(bad_keys)}")
        return self


class VisualPresentationSummary(BaseModel):
    """Observable presentation delivery metrics — never infers emotion or honesty."""

    total_frames_analyzed: int = Field(ge=0)
    face_visibility_percentage: float = Field(ge=0.0, le=100.0)
    face_centered_percentage: float = Field(ge=0.0, le=100.0)
    approx_camera_gaze_percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    camera_gaze_duration_seconds: float = Field(ge=0.0)
    off_camera_gaze_duration_seconds: float = Field(ge=0.0)
    excessive_head_movement_events: int = Field(ge=0)
    upper_body_visible_percentage: float = Field(ge=0.0, le=100.0)
    posture_alignment_ok_percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    quality_issues_detected: list[QualityFlag] = Field(default_factory=list)
    gaze_calibration_disclaimer: str = (
        "Camera-relative gaze is an approximation affected by webcam placement, glasses, lighting, and device position."
    )
    observations: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
