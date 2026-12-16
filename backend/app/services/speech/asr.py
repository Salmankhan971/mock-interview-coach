"""Local multilingual ASR using faster-whisper with CV technical prompt anchoring."""

from __future__ import annotations

import logging
from pathlib import Path

from app.config.settings import Settings, get_settings
from app.schemas.speech import BilingualTranscript
from app.services.speech.bilingual import build_bilingual_transcript

logger = logging.getLogger(__name__)


class WhisperUnavailableError(RuntimeError):
    """Raised when faster-whisper model weights cannot be loaded locally."""


class MultilingualTranscriber:
    """Lazy-loading faster-whisper wrapper preserving original multilingual speech."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._model = None

    def _load_model(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel

                self._model = WhisperModel(
                    self.settings.whisper_model_size,
                    device=self.settings.whisper_device,
                    compute_type=self.settings.whisper_compute_type,
                )
            except Exception as exc:
                raise WhisperUnavailableError(
                    f"Unable to load faster-whisper '{self.settings.whisper_model_size}': {exc}"
                ) from exc
        return self._model

    def unload(self) -> None:
        """Release model reference to free RAM on 8 GB hosts before LLM evaluation."""
        self._model = None

    def transcribe_file(
        self,
        audio_path: Path | str,
        language_mode: str = "auto",
        cv_terms: list[str] | None = None,
    ) -> BilingualTranscript:
        """Transcribe WAV/audio without auto-translation, preserving original & segmented output."""
        model = self._load_model()

        # Only force language when user strictly requested English or Urdu only;
        # leave None for bilingual/auto so Whisper handles code-switching per utterance.
        lang_arg = "en" if language_mode == "en" else ("ur" if language_mode == "ur" else None)

        vocab_hint = ", ".join(cv_terms[:15]) if cv_terms else "Python, Flutter, API, Database, Machine Learning"
        initial_prompt = (
            f"Technical interview in English and Urdu. Key terms: {vocab_hint}."
        )

        segments_iter, _info = model.transcribe(
            str(audio_path),
            task="transcribe",  # NEVER auto-translate
            language=lang_arg,
            initial_prompt=initial_prompt,
            vad_filter=True,
            word_timestamps=True,
        )

        raw_segments: list[dict] = []
        texts: list[str] = []
        for seg in segments_iter:
            text = (seg.text or "").strip()
            if not text:
                continue
            # Convert Whisper avg_logprob (~[-2.0, 0.0]) to bounded confidence [0.0, 1.0]
            avg_lp = getattr(seg, "avg_logprob", -0.35)
            no_speech = getattr(seg, "no_speech_prob", 0.0)
            conf = max(0.0, min(1.0, (1.0 + avg_lp / 2.0) * (1.0 - 0.5 * no_speech)))
            raw_segments.append(
                {
                    "text": text,
                    "start_ms": int(round(seg.start * 1000)),
                    "end_ms": int(round(seg.end * 1000)),
                    "confidence": round(conf, 3),
                }
            )
            texts.append(text)

        original = " ".join(texts).strip()
        return build_bilingual_transcript(original_transcript=original, raw_segments=raw_segments)
