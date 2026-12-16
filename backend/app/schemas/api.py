"""API request/response schemas for auth, resume endpoints, and interview endpoints."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.cv import CVAnalysisResult, StructuredCVData
from app.schemas.interview import InterviewConsent
from app.schemas.questions import InterviewQuestionItem, InterviewType, LanguagePreference
from app.schemas.report import ReportLanguageMode
from app.schemas.speech import BilingualTranscript, SpeechMetricsResult
from app.schemas.vision import FrameObservation


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    full_name: str


class ResumeExtractRequest(BaseModel):
    resume_id: str


class ResumeConfirmRequest(BaseModel):
    resume_id: str
    confirmed_data: StructuredCVData


class ResumeAnalyzeRequest(BaseModel):
    resume_id: str


class ResumeAnalyzeResponse(BaseModel):
    resume_id: str
    structured_cv: StructuredCVData
    analysis: CVAnalysisResult


class GenerateInterviewRequest(BaseModel):
    resume_id: str | None = None
    job_role: str = "Software Engineer"
    experience_level: str = "entry"
    interview_type: InterviewType = "mixed"
    duration_minutes: int = Field(default=15, ge=5, le=90)
    difficulty: str = "adaptive"
    language_preference: LanguagePreference = "bilingual"


class StartInterviewRequest(BaseModel):
    session_id: str
    consent: InterviewConsent


class SubmitAnswerRequest(BaseModel):
    session_id: str
    question_id: str
    answer_start_ms: int = Field(ge=0)
    answer_end_ms: int = Field(ge=0)
    skipped: bool = False
    transcript_text: str = ""
    language_mode: LanguagePreference = "bilingual"
    english_translation: str | None = None
    speech_metrics: SpeechMetricsResult | None = None
    speech_segments_ms: list[tuple[int, int]] = Field(default_factory=list)
    long_pause_timestamps_ms: list[int] = Field(default_factory=list)


class VisualObservationsRequest(BaseModel):
    session_id: str
    question_id: str | None = None
    answer_id: str | None = None
    observations: list[FrameObservation] = Field(default_factory=list)


class SpeechMetricsRequest(BaseModel):
    session_id: str
    answer_id: str
    transcript_text: str
    speaking_duration_ms: int = Field(ge=0)
    total_duration_ms: int = Field(ge=0)
    long_pause_timestamps_ms: list[int] = Field(default_factory=list)


class EvaluateSessionRequest(BaseModel):
    session_id: str


class CompleteSessionRequest(BaseModel):
    session_id: str
    ended_early: bool = False


class GenerateReportRequest(BaseModel):
    session_id: str
    report_language: ReportLanguageMode = "bilingual"


class QuestionActionRequest(BaseModel):
    session_id: str
    timestamp_ms: int = Field(default=0, ge=0)


class ConfidenceAnalysisRequest(BaseModel):
    session_id: str | None = None
    observations: list[FrameObservation] = Field(default_factory=list)
    speech_metrics: SpeechMetricsResult | None = None


class ConfidenceRecordSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=64)
    question_id: str | None = Field(default=None, max_length=64)
    answer_id: str | None = Field(default=None, max_length=64)
    records: list[FrameObservation] = Field(min_length=1, max_length=200)
