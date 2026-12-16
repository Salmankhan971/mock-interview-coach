"""Speech delivery metrics: WPM, pauses, configurable bilingual fillers, repetition, and coaching tips."""

from __future__ import annotations

import re
from collections import Counter
from app.schemas.speech import SpeechMetricsResult
from app.services.speech.vad import VADResult

DEFAULT_ENGLISH_FILLERS = ("um", "uh", "uhh", "erm", "actually", "basically", "like", "you know", "sort of")
DEFAULT_URDU_FILLERS = ("matlab", "yani", "yaani", "acha", "achha", "toh", "woh", "مطلب", "یعنی", "اچھا")


def count_fillers(
    text: str,
    english_fillers: tuple[str, ...] = DEFAULT_ENGLISH_FILLERS,
    urdu_fillers: tuple[str, ...] = DEFAULT_URDU_FILLERS,
) -> dict[str, int]:
    """Count configured English and Urdu filler occurrences using word boundaries."""
    lowered = text.lower()
    counts: dict[str, int] = {}
    for filler in (*english_fillers, *urdu_fillers):
        pattern = r"(?<!\w)" + re.escape(filler.lower()) + r"(?!\w)"
        matches = re.findall(pattern, lowered)
        if matches:
            counts[filler] = len(matches)
    return counts


def find_repeated_phrases(text: str, min_ngram: int = 2, max_ngram: int = 3, min_repeats: int = 2) -> list[str]:
    """Detect consecutively or frequently repeated short phrases."""
    words = re.findall(r"[\w\u0600-\u06FF]+", text.lower())
    repeated: list[str] = []
    for n in range(max_ngram, min_ngram - 1, -1):
        if len(words) < n * min_repeats:
            continue
        ngrams = [" ".join(words[i : i + n]) for i in range(len(words) - n + 1)]
        freq = Counter(ngrams)
        for phrase, count in freq.items():
            if count >= min_repeats and not any(phrase in existing for existing in repeated):
                repeated.append(phrase)
    return repeated[:10]


def compute_speech_metrics(
    transcript_text: str,
    vad: VADResult,
    target_wpm_range: tuple[float, float] = (105.0, 165.0),
    english_fillers: tuple[str, ...] = DEFAULT_ENGLISH_FILLERS,
    urdu_fillers: tuple[str, ...] = DEFAULT_URDU_FILLERS,
) -> SpeechMetricsResult:
    """Compute objective, non-judgmental speech communication metrics and suggestions."""
    words = re.findall(r"[\w\u0600-\u06FF']+", transcript_text)
    word_count = len(words)

    speaking_sec = round(vad.speaking_duration_ms / 1000.0, 2)
    response_span_ms = max(0, vad.response_end_ms - vad.response_start_ms) if vad.speech_segments else vad.total_duration_ms
    total_sec = round(max(response_span_ms, vad.speaking_duration_ms) / 1000.0, 2)

    effective_minutes = max(speaking_sec, 1.0) / 60.0 if word_count > 0 else 1.0
    wpm = round(word_count / effective_minutes, 1) if word_count > 0 else 0.0

    filler_counts = count_fillers(transcript_text, english_fillers, urdu_fillers)
    total_fillers = sum(filler_counts.values())
    repeated_phrases = find_repeated_phrases(transcript_text)

    suggestions: list[str] = []
    min_wpm, max_wpm = target_wpm_range
    if word_count >= 10:
        if wpm > max_wpm:
            suggestions.append(
                f"Your speaking pace ({wpm} WPM) was faster than the configured target range ({int(min_wpm)}-{int(max_wpm)} WPM); brief pauses between key points can improve clarity."
            )
        elif wpm < min_wpm:
            suggestions.append(
                f"Your speaking pace ({wpm} WPM) was slower than the configured target range ({int(min_wpm)}-{int(max_wpm)} WPM)."
            )

    # Do not treat isolated single fillers as an error; flag only elevated frequency
    filler_ratio = total_fillers / max(word_count, 1)
    if total_fillers >= 3 and filler_ratio >= 0.06:
        top = ", ".join(f"'{k}' ({v}x)" for k, v in sorted(filler_counts.items(), key=lambda x: -x[1])[:3])
        suggestions.append(
            f"Your answer included repeated filler words ({top}); replacing fillers with a short silent pause can improve delivery."
        )

    if len(vad.long_pause_timestamps_ms) >= 2:
        suggestions.append(
            f"Detected {len(vad.long_pause_timestamps_ms)} pauses of 2+ seconds between segments; outlining 2-3 bullet points before speaking can smooth transitions."
        )

    if repeated_phrases:
        suggestions.append(
            f"Repeated phrasing detected ({', '.join(repeated_phrases[:2])}); summarizing once concisely keeps explanations crisp."
        )

    return SpeechMetricsResult(
        word_count=word_count,
        speaking_duration_seconds=speaking_sec,
        total_response_duration_seconds=total_sec,
        words_per_minute=wpm,
        speech_activity_percentage=vad.speech_activity_percentage,
        long_pause_count=len(vad.long_pause_timestamps_ms),
        long_pause_timestamps_ms=vad.long_pause_timestamps_ms,
        filler_counts=filler_counts,
        total_filler_words=total_fillers,
        repeated_phrases=repeated_phrases,
        response_start_ms=vad.response_start_ms,
        response_end_ms=vad.response_end_ms,
        suggestions=suggestions,
    )
