"""Pydantic schemas for personalized interview question planning and follow-ups."""

from typing import Literal
from uuid import uuid4
from pydantic import BaseModel, Field

from app.schemas.cv import CVAnalysisResult, StructuredCVData

QuestionCategory = Literal[
    "introduction",
    "personal_background",
    "education",
    "skills",
    "projects",
    "technical_knowledge",
    "practical_experience",
    "problem_solving",
    "behavioral",
    "situational",
]

DifficultyLevel = Literal["easy", "medium", "hard"]
LanguagePreference = Literal["en", "ur", "bilingual", "auto"]
InterviewType = Literal["technical", "hr", "behavioral", "mixed"]


class InterviewQuestionItem(BaseModel):
    question_id: str = Field(default_factory=lambda: str(uuid4()))
    question: str
    question_ur: str | None = None
    category: QuestionCategory
    difficulty: DifficultyLevel
    expected_answer_concepts: list[str] = Field(default_factory=list)
    evaluation_rubric: dict[str, str] = Field(default_factory=dict)
    related_cv_skills: list[str] = Field(default_factory=list)
    follow_up_instructions: str = ""


class QuestionGenerationRequest(BaseModel):
    cv_data: StructuredCVData
    cv_analysis: CVAnalysisResult | None = None
    job_role: str = "Software Engineer"
    experience_level: Literal["student", "entry", "junior", "mid", "senior"] = "entry"
    interview_type: InterviewType = "mixed"
    duration_minutes: int = Field(default=15, ge=5, le=90)
    difficulty: Literal["easy", "medium", "hard", "adaptive"] = "adaptive"
    language_preference: LanguagePreference = "bilingual"


class QuestionPlanLLMOutput(BaseModel):
    questions: list[InterviewQuestionItem] = Field(min_length=1)


class QuestionPlanResponse(BaseModel):
    job_role: str
    interview_type: InterviewType
    language_preference: LanguagePreference
    target_question_count: int
    questions: list[InterviewQuestionItem]
    generation_source: Literal["ollama_llm", "deterministic_fallback"]
    model_used: str | None = None
    warnings: list[str] = Field(default_factory=list)


class FollowUpRequest(BaseModel):
    previous_question: InterviewQuestionItem
    candidate_answer: str
    detected_language: str = "en"
    language_preference: LanguagePreference = "bilingual"
    missing_concepts: list[str] = Field(default_factory=list)


class FollowUpResponse(BaseModel):
    should_ask_followup: bool
    followup_question: str | None = None
    language_used: str = "en"
    generation_source: Literal["ollama_llm", "deterministic_fallback"]
