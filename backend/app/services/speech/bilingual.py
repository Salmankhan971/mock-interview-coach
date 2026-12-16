"""Bilingual Urdu + English + Roman Urdu detection, normalization, and prompt formatting."""

from __future__ import annotations

import re
from app.schemas.speech import BilingualTranscript, DetectedLang, LanguageMode, LanguageSegment

# Perso-Arabic / Urdu Unicode blocks
URDU_SCRIPT_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")

ROMAN_URDU_STRONG = {
    "mera", "meri", "mere", "naam", "hai", "hain", "hoon", "mein", "aur", "ne", "nahi", "nahin",
    "raha", "rahi", "rahe", "aik", "liye", "hota", "hoti", "hote", "aap", "apna", "apne", "apni",
    "baare", "sakte", "sakta", "sakti", "kya", "kyun", "kaise", "toh", "matlab", "yani", "acha",
    "samajh", "sikha", "banane", "banao", "wala", "wali", "wale", "tha", "thi", "bohat", "bahut",
    "lekin", "magar", "phir", "bhi", "tarah", "jaise", "yeh", "woh", "kuch", "kartay", "karte",
    "karta", "karti", "shukriya", "kiya", "kiye", "gaya", "gayi", "banaya", "banayi", "kaam",
}
# Ambiguous with English or very short: only trusted next to a strong marker
ROMAN_URDU_WEAK = {
    "main", "ek", "ke", "ka", "ki", "ko", "se", "kar", "hum", "bata", "jab", "tak", "jis", "jo",
    "par", "pe", "un",
}
ROMAN_URDU_MARKERS = ROMAN_URDU_STRONG | ROMAN_URDU_WEAK

TECHNICAL_VOCABULARY = [
    "Machine Learning",
    "Artificial Intelligence",
    "Neural Networks",
    "Deep Learning",
    "Computer Vision",
    "Natural Language Processing",
    "Data Science",
    "REST API",
    "FastAPI",
    "Python",
    "Flutter",
    "Dart",
    "SQL",
    "PostgreSQL",
    "SQLite",
    "Database",
    "Programming",
    "API",
    "Docker",
    "Kubernetes",
    "Git",
    "MediaPipe",
    "OpenCV",
    "Whisper",
    "Ollama",
    "JavaScript",
    "TypeScript",
    "React",
    "Algorithm",
    "Normalization",
]


def extract_technical_terms(text: str) -> list[str]:
    """Identify and return canonical technical terms present in text."""
    found: list[str] = []
    lowered = text.lower()
    for term in TECHNICAL_VOCABULARY:
        pattern = r"(?<![A-Za-z0-9])" + re.escape(term.lower()) + r"(?![A-Za-z0-9])"
        if re.search(pattern, lowered):
            found.append(term)
    return found


def normalize_technical_casing(text: str) -> str:
    """Normalize whitespace and canonical technical terminology casing without altering meaning."""
    normalized = re.sub(r"\s+", " ", text).strip()
    for term in sorted(TECHNICAL_VOCABULARY, key=len, reverse=True):
        pattern = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
        normalized = re.sub(pattern, term, normalized, flags=re.IGNORECASE)
    return normalized


def detect_segment_language(text: str) -> DetectedLang:
    """Detect language at phrase/segment level (English, Urdu script, Roman Urdu, or mixed)."""
    stripped = text.strip()
    if not stripped:
        return "unknown"

    urdu_chars = len(URDU_SCRIPT_RE.findall(stripped))
    latin_words = re.findall(r"[A-Za-z]+", stripped.lower())
    strong_hits = sum(1 for w in latin_words if w in ROMAN_URDU_STRONG)
    weak_hits = sum(1 for w in latin_words if w in ROMAN_URDU_WEAK)
    roman_hits = strong_hits + (weak_hits if strong_hits >= 1 else 0)

    has_urdu_script = urdu_chars >= 2
    has_roman_urdu = (strong_hits >= 1 and roman_hits >= 2) or (strong_hits == 1 and len(latin_words) <= 5)

    non_roman_english = [
        w for w in latin_words
        if w not in ROMAN_URDU_STRONG and w not in ROMAN_URDU_WEAK and len(w) >= 2
    ]

    if has_urdu_script and len(non_roman_english) >= 1:
        return "mixed"
    if has_urdu_script:
        return "ur_script"
    if has_roman_urdu and len(non_roman_english) >= 2:
        return "mixed"
    if has_roman_urdu:
        return "roman_ur"
    if latin_words:
        return "en"
    return "unknown"


def split_into_phrases(text: str) -> list[str]:
    """Split text into sentence/clause phrases preserving original wording."""
    parts = re.split(r"(?<=[.!?\u06D4])\s+|\s*[,;]\s*", text.strip())
    return [p.strip() for p in parts if p.strip()]


def build_bilingual_transcript(
    original_transcript: str,
    raw_segments: list[dict] | None = None,
    english_translation: str | None = None,
) -> BilingualTranscript:
    """Construct separated original, segmented, normalized, and optional translated views."""
    raw = original_transcript.strip()
    if not raw:
        return BilingualTranscript(
            original_transcript="",
            language_segments=[],
            normalized_transcript="",
            english_translation=english_translation,
            primary_language="unknown",
            is_code_switched=False,
            preserved_technical_terms=[],
            flagged_for_review=True,
        )

    segments_out: list[LanguageSegment] = []
    if raw_segments:
        for idx, seg in enumerate(raw_segments):
            seg_text = str(seg.get("text", "")).strip()
            if not seg_text:
                continue
            conf = float(seg.get("confidence", 0.85))
            lang = detect_segment_language(seg_text)
            needs_review = conf < 0.60 or (lang == "roman_ur" and conf < 0.72)
            segments_out.append(
                LanguageSegment(
                    segment_index=idx,
                    text=seg_text,
                    start_ms=int(seg.get("start_ms", 0)),
                    end_ms=int(seg.get("end_ms", 0)),
                    detected_language=lang,
                    technical_terms=extract_technical_terms(seg_text),
                    confidence=max(0.0, min(1.0, conf)),
                    needs_review=needs_review,
                )
            )
    else:
        phrases = split_into_phrases(raw) or [raw]
        cursor = 0
        for idx, phrase in enumerate(phrases):
            lang = detect_segment_language(phrase)
            dur_ms = max(1000, len(phrase.split()) * 420)
            segments_out.append(
                LanguageSegment(
                    segment_index=idx,
                    text=phrase,
                    start_ms=cursor,
                    end_ms=cursor + dur_ms,
                    detected_language=lang,
                    technical_terms=extract_technical_terms(phrase),
                    confidence=0.75 if lang == "roman_ur" else 0.90,
                    needs_review=False,
                )
            )
            cursor += dur_ms

    langs_seen = {s.detected_language for s in segments_out if s.detected_language != "unknown"}
    is_switched = ("mixed" in langs_seen) or (len(langs_seen) > 1)

    if len(langs_seen) == 1:
        primary: DetectedLang = next(iter(langs_seen))
    elif is_switched:
        primary = "mixed"
    else:
        primary = detect_segment_language(raw)

    preserved_terms = extract_technical_terms(raw)
    flagged = any(s.needs_review for s in segments_out)

    return BilingualTranscript(
        original_transcript=raw,
        language_segments=segments_out,
        normalized_transcript=normalize_technical_casing(raw),
        english_translation=english_translation,
        primary_language=primary,
        is_code_switched=is_switched,
        preserved_technical_terms=preserved_terms,
        flagged_for_review=flagged,
    )


def build_interviewer_reply(
    acknowledgment_en: str,
    next_question_en: str,
    next_question_ur: str | None,
    candidate_last_lang: DetectedLang,
    mode: LanguageMode,
) -> str:
    """Adapt interviewer phrasing naturally based on configured mode and candidate language."""
    if mode == "en":
        return f"{acknowledgment_en} {next_question_en}".strip()
    if mode == "ur":
        return next_question_ur or next_question_en
    # "bilingual" or "auto": respond naturally in matching/mixed language
    if candidate_last_lang in ("ur_script", "roman_ur", "mixed") and next_question_ur:
        return f"Great! {next_question_ur}"
    return f"{acknowledgment_en} {next_question_en}".strip()
