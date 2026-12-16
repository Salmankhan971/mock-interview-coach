"""Pydantic schemas for bilingual transcription, language segmentation, and speech metrics."""

from typing import Literal
from pydantic import BaseModel, Field

DetectedLang = Literal["en", "ur_script", "roman_ur", "mixed", "unknown"]
LanguageMode = Literal["en", "ur", "bilingual", "auto"]


class LanguageSegment(BaseModel):
    segment_index: int = Field(ge=0)
    text: str
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    detected_language: DetectedLang
    technical_terms: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    needs_review: bool = False


class BilingualTranscript(BaseModel):
    """Stores original, segmented, normalized, and optional translated transcripts separately."""

    original_transcript: str
    language_segments: list[LanguageSegment] = Field(default_factory=list)
    normalized_transcript: str
    english_translation: str | None = None
    primary_language: DetectedLang = "unknown"
    is_code_switched: bool = False
    preserved_technical_terms: list[str] = Field(default_factory=list)
    flagged_for_review: bool = False


class SpeechMetricsResult(BaseModel):
    word_count: int = Field(ge=0)
    speaking_duration_seconds: float = Field(ge=0.0)
    total_response_duration_seconds: float = Field(ge=0.0)
    words_per_minute: float = Field(ge=0.0)
    speech_activity_percentage: float = Field(ge=0.0, le=100.0)
    long_pause_count: int = Field(ge=0)
    long_pause_timestamps_ms: list[int] = Field(default_factory=list)
    filler_counts: dict[str, int] = Field(default_factory=dict)
    total_filler_words: int = Field(ge=0)
    repeated_phrases: list[str] = Field(default_factory=list)
    response_start_ms: int = Field(ge=0)
    response_end_ms: int = Field(ge=0)
    suggestions: list[str] = Field(default_factory=list)
