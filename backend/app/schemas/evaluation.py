"""Pydantic schemas for answer evaluation, presentation delivery, and final weighted scores."""

from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


class AnswerEvaluationLLMOutput(BaseModel):
    relevance: float = Field(ge=0.0, le=100.0)
    technical_accuracy: float = Field(ge=0.0, le=100.0)
    completeness: float = Field(ge=0.0, le=100.0)
    clarity: float = Field(ge=0.0, le=100.0)
    structure: float = Field(ge=0.0, le=100.0)
    missing_concepts: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    improved_answer: str = ""

    @field_validator("missing_concepts", "strengths", "weaknesses", "suggestions", mode="before")
    @classmethod
    def _coerce_str_to_list(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            return [v.strip()] if v.strip() else []
        return v


class AnswerEvaluationResult(AnswerEvaluationLLMOutput):
    question_id: str
    answer_id: str
    rubric_applied: Literal["technical", "hr", "behavioral_star"]
    language_detected: str
    evaluation_source: Literal["ollama_llm", "deterministic_fallback"]
    model_used: str | None = None
    warnings: list[str] = Field(default_factory=list)


class PresentationMetricComponent(BaseModel):
    name: str
    score: float | None = Field(default=None, ge=0.0, le=100.0)
    status: Literal["assessed", "unavailable"]
    evidence: str


class PresentationDeliveryScore(BaseModel):
    overall_score: float | None = Field(default=None, ge=0.0, le=100.0)
    visual_score: float | None = Field(default=None, ge=0.0, le=100.0)
    communication_score: float | None = Field(default=None, ge=0.0, le=100.0)
    components: list[PresentationMetricComponent] = Field(default_factory=list)
    disclaimer: str = (
        "Presentation Delivery Score reflects observable audio/video framing and pacing metrics only; "
        "it is NOT a measurement of psychological confidence, honesty, or emotion."
    )


class FinalScoreBreakdown(BaseModel):
    overall_coaching_score: float = Field(ge=0.0, le=100.0)
    answer_quality_score: float = Field(ge=0.0, le=100.0)
    technical_knowledge_score: float = Field(ge=0.0, le=100.0)
    communication_delivery_score: float | None = Field(default=None, ge=0.0, le=100.0)
    communication_status: Literal["Assessed", "Not Assessed"] = "Assessed"
    visual_presentation_score: float | None = Field(default=None, ge=0.0, le=100.0)
    visual_status: Literal["Assessed", "Not Assessed"]
    weights_applied: dict[str, float]
    missing_data_explanation: str | None = None
    question_scores: list[dict] = Field(default_factory=list)
    coaching_disclaimer: str = (
        "This overall score is a coaching indicator based on your session responses and observable delivery, "
        "not a scientifically validated prediction of hiring outcomes."
    )
