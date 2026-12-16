"""Pydantic schemas for live interview orchestration and monotonic event synchronization."""

from typing import Any, Literal
from uuid import uuid4
from pydantic import BaseModel, Field

from app.schemas.questions import InterviewQuestionItem, LanguagePreference, InterviewType
from app.schemas.speech import BilingualTranscript, SpeechMetricsResult
from app.schemas.vision import FrameObservation, VisualPresentationSummary


EventType = Literal[
    "question_started",
    "tts_started",
    "tts_ended",
    "answer_started",
    "answer_ended",
    "speech_detected",
    "long_pause_detected",
    "visual_observation",
    "question_skipped",
    "question_repeated",
    "session_paused",
    "session_resumed",
    "interruption",
]


class SyncEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    question_id: str | None = None
    answer_id: str | None = None
    timestamp_ms: int = Field(ge=0)
    event_type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)


class InterviewConsent(BaseModel):
    camera_consent: bool = False
    microphone_consent: bool = False
    camera_analysis_enabled: bool = False
    text_only_mode: bool = False
    consent_acknowledged_at_ms: int = Field(default=0, ge=0)


class SubmittedAnswerRecord(BaseModel):
    answer_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    question_id: str
    question_text: str
    started_at_ms: int = Field(ge=0)
    ended_at_ms: int = Field(ge=0)
    skipped: bool = False
    transcript: BilingualTranscript
    speech_metrics: SpeechMetricsResult | None = None
    visual_observations: list[FrameObservation] = Field(default_factory=list)
    visual_summary: VisualPresentationSummary | None = None
    timeline_events: list[SyncEvent] = Field(default_factory=list)


class InterviewSessionState(BaseModel):
    session_id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str
    resume_id: str | None = None
    job_role: str
    interview_type: InterviewType = "mixed"
    language_preference: LanguagePreference = "bilingual"
    status: Literal["created", "in_progress", "paused", "completed", "ended_early"] = "created"
    consent: InterviewConsent = Field(default_factory=InterviewConsent)
    questions: list[InterviewQuestionItem] = Field(default_factory=list)
    current_question_index: int = 0
    answers: list[SubmittedAnswerRecord] = Field(default_factory=list)
    events: list[SyncEvent] = Field(default_factory=list)
    audio_offset_ms: int = 0
    camera_offset_ms: int = 0
    opening_prompt: str = ""
