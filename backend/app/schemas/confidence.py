"""Pydantic schemas for observable posture, facial/gaze, engagement, and presentation analysis."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


PostureLabel = Literal[
    "upright_sitting",
    "slouching",
    "forward_leaning",
    "excessive_backward_leaning",
    "head_down",
    "shoulder_imbalance",
    "unavailable",
]

ConfidenceCategory = Literal[
    "Low presentation confidence signals",
    "Neutral presentation signals",
    "Good presentation confidence signals",
    "Not Assessed",
]


class ConfidenceFeatureVector(BaseModel):
    """Normalized numerical feature vector aggregated over a frame or temporal window."""

    sample_count: int = Field(ge=0)
    window_duration_seconds: float = Field(ge=0.0)
    face_visibility_ratio: float = Field(ge=0.0, le=1.0)
    face_centered_ratio: float = Field(ge=0.0, le=1.0)
    toward_camera_gaze_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    away_gaze_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    mean_abs_yaw_deg: float | None = None
    mean_abs_pitch_deg: float | None = None
    mean_pitch_deg: float | None = None
    mean_abs_roll_deg: float | None = None
    mean_shoulder_tilt_deg: float | None = None
    mean_neck_inclination_deg: float | None = None
    mean_upper_body_inclination_deg: float | None = None
    mean_shoulder_width_ratio: float | None = None
    mean_head_to_shoulder_ratio_y: float | None = None
    shoulders_visible_ratio: float = Field(ge=0.0, le=1.0)
    mean_smile_ratio: float | None = None
    mean_mouth_open_ratio: float | None = None
    mean_eye_open_prob: float | None = None
    head_movement_events: int = Field(ge=0)
    body_movement_events: int = Field(ge=0)
    looking_away_streaks: int = Field(ge=0)
    posture_transitions: int = Field(ge=0)
    low_lighting_ratio: float = Field(ge=0.0, le=1.0)


class PostureAssessment(BaseModel):
    primary_posture: PostureLabel
    detected_issues: list[str] = Field(default_factory=list)
    posture_score: float | None = Field(default=None, ge=0.0, le=100.0)
    confidence_in_classification: float = Field(ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)
    model_version: str


class FaceGazeAnalysis(BaseModel):
    face_visibility_percentage: float = Field(ge=0.0, le=100.0)
    face_centered_percentage: float = Field(ge=0.0, le=100.0)
    eye_direction_toward_camera_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    eye_direction_summary: str
    head_movement_events: int = Field(ge=0)
    head_movement_level: Literal["steady", "moderate", "excessive", "unavailable"]
    facial_expression_summary: str
    mean_smile_ratio: float | None = None
    mean_mouth_open_ratio: float | None = None
    mean_eye_open_prob: float | None = None


class EngagementAnalysis(BaseModel):
    excessive_body_movement_detected: bool
    excessive_body_movement_events: int = Field(ge=0)
    repeated_looking_away_detected: bool
    looking_away_streaks: int = Field(ge=0)
    posture_stability_score: float | None = Field(default=None, ge=0.0, le=100.0)
    camera_engagement_score: float | None = Field(default=None, ge=0.0, le=100.0)
    signals: list[str] = Field(default_factory=list)


class ConfidenceEstimate(BaseModel):
    category: ConfidenceCategory
    estimated_presentation_score: float | None = Field(default=None, ge=0.0, le=100.0)
    calibrated_score_available: bool = False
    calibration_method: str
    component_scores: dict[str, float | None] = Field(default_factory=dict)
    model_version: str


class ConfidenceAnalysisOutput(BaseModel):
    """Structured JSON response for observable posture, engagement, face, and presentation signals."""

    timestamp: str
    timestamp_ms: int = Field(ge=0)
    posture_classification: PostureAssessment
    engagement_signals: EngagementAnalysis
    face_analysis: FaceGazeAnalysis
    confidence_category: ConfidenceCategory
    estimated_presentation_score: float | None = Field(default=None, ge=0.0, le=100.0)
    feedback: list[str] = Field(default_factory=list)
    model_version: str
    limitations_disclaimer: str = (
        "Presentation confidence signals reflect observable posture, gaze framing, and delivery stability only; "
        "they do NOT diagnose internal psychological confidence, honesty, or emotion."
    )
    metadata: dict[str, Any] = Field(default_factory=dict)
