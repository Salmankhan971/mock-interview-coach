"""Pydantic schemas for CV upload, extraction, parsing, and LLM analysis."""

from typing import Literal
from pydantic import BaseModel, Field


class CVValidationResult(BaseModel):
    valid: bool
    filename: str
    file_size_bytes: int
    page_count: int
    is_encrypted: bool = False
    warnings: list[str] = Field(default_factory=list)


class PageExtractionResult(BaseModel):
    page_number: int = Field(ge=1)
    text: str
    method: Literal["digital_text", "ocr_rapidocr", "ocr_tesseract", "empty"]
    char_count: int = Field(ge=0)
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class PDFExtractionResult(BaseModel):
    page_count: int = Field(ge=1)
    full_text: str
    pages: list[PageExtractionResult]
    used_ocr: bool
    average_ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)


class EducationEntry(BaseModel):
    degree: str
    institution: str | None = None
    year: str | None = None
    field_of_study: str | None = None
    needs_confirmation: bool = False


class ProjectEntry(BaseModel):
    title: str
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)
    needs_confirmation: bool = False


class ExperienceEntry(BaseModel):
    role: str
    company: str | None = None
    duration: str | None = None
    highlights: list[str] = Field(default_factory=list)
    is_internship: bool = False
    needs_confirmation: bool = False


class UncertainField(BaseModel):
    field_name: str
    reason: str
    extracted_value: str | None = None


class StructuredCVData(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    education: list[EducationEntry] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    experience: list[ExperienceEntry] = Field(default_factory=list)
    internships: list[ExperienceEntry] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    uncertain_fields: list[UncertainField] = Field(default_factory=list)
    extraction_method: str = "hybrid"
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    requires_user_confirmation: bool = True


class CVAnalysisLLMOutput(BaseModel):
    """Schema expected from local LLM CV analyzer."""

    candidate_profile: str
    technical_skill_list: list[str] = Field(default_factory=list)
    project_summary: list[str] = Field(default_factory=list)
    experience_level_estimate: Literal["student", "entry", "junior", "mid", "senior"]
    potential_interview_topics: list[str] = Field(default_factory=list)
    verification_questions: list[str] = Field(default_factory=list)


class CVAnalysisResult(CVAnalysisLLMOutput):
    analysis_source: Literal["ollama_llm", "deterministic_fallback"]
    model_used: str | None = None
    ollama_available: bool
    warnings: list[str] = Field(default_factory=list)
