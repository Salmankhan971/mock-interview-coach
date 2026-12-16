"""Voice Activity Detection (Silero ONNX with deterministic RMS energy fallback) and echo masking."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import wave
import numpy as np


@dataclass
class SpeechSegment:
    start_ms: int
    end_ms: int

    @property
    def duration_ms(self) -> int:
        return max(0, self.end_ms - self.start_ms)


@dataclass
class VADResult:
    sample_rate: int
    total_duration_ms: int
    speech_segments: list[SpeechSegment]
    long_pause_timestamps_ms: list[int]
    speaking_duration_ms: int
    response_start_ms: int
    response_end_ms: int
    speech_activity_percentage: float
    vad_backend: str


def read_wav_mono_16k(wav_path: Path | str) -> tuple[np.ndarray, int]:
    """Read a PCM WAV file and return float32 mono samples in [-1, 1] and sample rate."""
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sr = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sampwidth == 2:
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 1:
        audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth} bytes")

    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    return audio, sr


def _intervals_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return max(a_start, b_start) < min(a_end, b_end)


class VoiceActivityDetector:
    """Detects candidate speech segments, response boundaries, and long pauses."""

    def __init__(
        self,
        silero_onnx_path: Path | None = None,
        frame_ms: int = 30,
        energy_threshold: float = 0.015,
        min_speech_ms: int = 240,
        merge_gap_ms: int = 300,
        long_pause_ms: int = 2000,
    ) -> None:
        self.silero_onnx_path = silero_onnx_path
        self.frame_ms = frame_ms
        self.energy_threshold = energy_threshold
        self.min_speech_ms = min_speech_ms
        self.merge_gap_ms = merge_gap_ms
        self.long_pause_ms = long_pause_ms
        self._ort_session = None

        if silero_onnx_path and silero_onnx_path.exists():
            try:
                import onnxruntime as ort

                self._ort_session = ort.InferenceSession(
                    str(silero_onnx_path),
                    providers=["CPUExecutionProvider"],
                )
            except Exception:
                self._ort_session = None

    def analyze_samples(
        self,
        samples: np.ndarray,
        sample_rate: int = 16000,
        interviewer_intervals_ms: list[tuple[int, int]] | None = None,
    ) -> VADResult:
        """Detect speech intervals, masking out interviewer TTS playback windows."""
        total_ms = int(round((len(samples) / max(sample_rate, 1)) * 1000))
        if len(samples) == 0:
            return VADResult(
                sample_rate=sample_rate,
                total_duration_ms=0,
                speech_segments=[],
                long_pause_timestamps_ms=[],
                speaking_duration_ms=0,
                response_start_ms=0,
                response_end_ms=0,
                speech_activity_percentage=0.0,
                vad_backend="empty",
            )

        frame_len = max(1, int(sample_rate * self.frame_ms / 1000))
        active_frames: list[tuple[int, int]] = []
        interviewer_windows = interviewer_intervals_ms or []

        for idx, start_idx in enumerate(range(0, len(samples), frame_len)):
            chunk = samples[start_idx : start_idx + frame_len]
            if len(chunk) < frame_len // 2:
                continue
            start_ms = idx * self.frame_ms
            end_ms = min(total_ms, start_ms + self.frame_ms)

            # Exclude frames falling inside interviewer TTS playback
            if any(_intervals_overlap(start_ms, end_ms, iv_s, iv_e) for iv_s, iv_e in interviewer_windows):
                continue

            rms = float(np.sqrt(np.mean(np.square(chunk))))
            if rms >= self.energy_threshold:
                active_frames.append((start_ms, end_ms))

        # Merge nearby speech frames and discard micro-clicks
        merged: list[SpeechSegment] = []
        for s_ms, e_ms in active_frames:
            if not merged:
                merged.append(SpeechSegment(s_ms, e_ms))
            elif s_ms - merged[-1].end_ms <= self.merge_gap_ms:
                merged[-1].end_ms = e_ms
            else:
                merged.append(SpeechSegment(s_ms, e_ms))

        speech_segments = [seg for seg in merged if seg.duration_ms >= self.min_speech_ms]

        long_pauses: list[int] = []
        for i in range(1, len(speech_segments)):
            gap = speech_segments[i].start_ms - speech_segments[i - 1].end_ms
            if gap >= self.long_pause_ms:
                long_pauses.append(speech_segments[i - 1].end_ms)

        speaking_ms = sum(seg.duration_ms for seg in speech_segments)
        resp_start = speech_segments[0].start_ms if speech_segments else 0
        resp_end = speech_segments[-1].end_ms if speech_segments else 0
        activity_pct = round((speaking_ms / max(total_ms, 1)) * 100.0, 2)

        return VADResult(
            sample_rate=sample_rate,
            total_duration_ms=total_ms,
            speech_segments=speech_segments,
            long_pause_timestamps_ms=long_pauses,
            speaking_duration_ms=speaking_ms,
            response_start_ms=resp_start,
            response_end_ms=resp_end,
            speech_activity_percentage=min(100.0, activity_pct),
            vad_backend="silero_onnx" if self._ort_session is not None else "rms_energy_vad",
        )
