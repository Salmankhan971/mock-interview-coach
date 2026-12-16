"""Pydantic schemas for bilingual interview coaching reports and 7-day improvement plans."""

from typing import Literal
from pydantic import BaseModel, Field

from app.schemas.evaluation import (
    AnswerEvaluationResult,
    FinalScoreBreakdown,
    PresentationDeliveryScore,
)
from app.schemas.speech import SpeechMetricsResult
from app.schemas.vision import VisualPresentationSummary

ReportLanguageMode = Literal["en", "ur", "bilingual"]


class ImprovementDayPlan(BaseModel):
    day: int = Field(ge=1, le=7)
    focus_area: str
    task_title: str
    action_steps: list[str] = Field(default_factory=list)
    evidence_basis: str


class SevenDayImprovementPlan(BaseModel):
    strongest_areas: list[str] = Field(default_factory=list)
    weakest_areas: list[str] = Field(default_factory=list)
    days: list[ImprovementDayPlan] = Field(min_length=7, max_length=7)


class QuestionReportEntry(BaseModel):
    question_id: str
    question_text: str
    original_spoken_answer: str
    normalized_transcript: str
    language_detected: str
    english_translation: str | None = None
    answer_score: float = Field(ge=0.0, le=100.0)
    evaluation_source: Literal["ollama_llm", "deterministic_fallback"] = "deterministic_fallback"
    model_used: str | None = None
    evaluation: AnswerEvaluationResult
    speech_metrics: SpeechMetricsResult | None = None
    visual_summary: VisualPresentationSummary | None = None


class InterviewReportPayload(BaseModel):
    session_id: str
    candidate_name: str | None = None
    job_role: str
    interview_type: str
    report_language: ReportLanguageMode = "bilingual"
    final_scores: FinalScoreBreakdown
    presentation_delivery: PresentationDeliveryScore
    evaluation_transparency_note: str | None = None
    question_reports: list[QuestionReportEntry] = Field(default_factory=list)
    improvement_plan: SevenDayImprovementPlan
    generated_at_iso: str
