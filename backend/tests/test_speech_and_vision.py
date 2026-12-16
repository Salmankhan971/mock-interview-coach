"""Independent tests for Phase D Speech/VAD/Metrics and Phase E Computer Vision."""

import json
from pathlib import Path
import wave
import numpy as np

from app.schemas.vision import FrameObservation
from app.services.computer_vision.analyzer import (
    VisualPresentationAnalyzer,
    summarize_visual_observations,
)
from app.services.speech.bilingual import build_bilingual_transcript, detect_segment_language
from app.services.speech.metrics import compute_speech_metrics
from app.services.speech.vad import VoiceActivityDetector, read_wav_mono_16k


def _write_test_wav(path: Path, samples: np.ndarray, sr: int = 16000) -> None:
    pcm = np.clip(samples * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def test_vad_detects_speech_long_pauses_and_masks_interviewer_echo(tmp_path: Path):
    sr = 16000
    t_1s = np.linspace(0, 1.0, sr, endpoint=False)
    tone = 0.25 * np.sin(2 * np.pi * 440.0 * t_1s)
    silence_3s = np.zeros(sr * 3, dtype=np.float32)

    # 0-1s: Interviewer TTS playback (should be masked!)
    # 1-2s: Silence
    # 2-3s: Candidate segment 1
    # 3-6s: 3.0s long pause
    # 6-7s: Candidate segment 2
    audio = np.concatenate([tone, np.zeros(sr), tone, silence_3s, tone]).astype(np.float32)
    wav_path = tmp_path / "interview_sample.wav"
    _write_test_wav(wav_path, audio, sr)

    loaded, loaded_sr = read_wav_mono_16k(wav_path)
    assert loaded_sr == 16000

    vad = VoiceActivityDetector(long_pause_ms=2000)
    res = vad.analyze_samples(loaded, loaded_sr, interviewer_intervals_ms=[(0, 1100)])

    assert len(res.speech_segments) == 2
    assert res.response_start_ms >= 1900
    assert res.response_end_ms <= 7100
    assert len(res.long_pause_timestamps_ms) == 1
    assert 2900 <= res.long_pause_timestamps_ms[0] <= 3200


def test_speech_metrics_wpm_bilingual_fillers_and_repetitions(tmp_path: Path):
    sr = 16000
    # 10s audio with 8s active speech
    active = 0.2 * np.sin(2 * np.pi * 300.0 * np.linspace(0, 8.0, sr * 8, endpoint=False))
    audio = np.concatenate([active, np.zeros(sr * 2)]).astype(np.float32)
    vad = VoiceActivityDetector().analyze_samples(audio, sr)

    transcript = (
        "Um basically my project uses FastAPI and Flutter. "
        "Matlab actually we built a REST API and basically we tested it. "
        "We tested it twice for database speed."
    )
    metrics = compute_speech_metrics(transcript, vad)
    assert metrics.word_count >= 24
    assert metrics.words_per_minute > 150.0
    assert metrics.filler_counts.get("um") == 1
    assert metrics.filler_counts.get("basically") == 2
    assert metrics.filler_counts.get("matlab") == 1
    assert "we tested it" in metrics.repeated_phrases
    assert len(metrics.suggestions) >= 1


def test_bilingual_eval_dataset_coverage():
    ds_path = Path(__file__).parent / "datasets" / "bilingual_speech_eval.json"
    entries = json.loads(ds_path.read_text(encoding="utf-8"))
    assert len(entries) >= 6

    for item in entries:
        bt = build_bilingual_transcript(item["reference"])
        assert bt.original_transcript == item["reference"]
        detected = detect_segment_language(item["reference"])
        if item["category"] == "roman_urdu":
            assert detected in ("roman_ur", "mixed")
        else:
            assert detected == item["expected_language"]
        for term in item["expected_terms"]:
            assert term in bt.preserved_technical_terms


def test_computer_vision_quality_checks_and_frame_sampling():
    analyzer = VisualPresentationAnalyzer(sample_fps=2.0)  # min interval = 500ms
    try:
        dark_frame = np.zeros((240, 320, 3), dtype=np.uint8)
        bright_blank = np.full((240, 320, 3), 200, dtype=np.uint8)

        # 0ms, 100ms (skipped), 600ms -> should analyze only 2 frames
        obs = analyzer.analyze_sampled_frames([
            (0, dark_frame),
            (100, bright_blank),
            (600, bright_blank),
        ])
        assert len(obs) == 2
        assert "low_lighting" in obs[0].quality_flags
        assert "camera_obstructed" in obs[0].quality_flags
        assert "face_outside_frame" in obs[0].quality_flags
        assert obs[1].face_visible is False
    finally:
        analyzer.close()


def test_visual_summary_respects_ethics_and_computes_evidence():
    frames = [
        FrameObservation(
            timestamp_ms=0,
            face_visible=True,
            face_count=1,
            face_centered=True,
            face_partially_outside=False,
            approx_camera_gaze="toward_camera",
            head_yaw_deg=3.0,
            head_pitch_deg=2.0,
            head_roll_deg=1.0,
            shoulders_visible=True,
            shoulder_tilt_deg=2.0,
            upper_body_distance_status="good",
            brightness_luma=130.0,
            quality_flags=[],
        ),
        FrameObservation(
            timestamp_ms=500,
            face_visible=True,
            face_count=1,
            face_centered=False,
            face_partially_outside=True,
            approx_camera_gaze="away_from_camera",
            head_yaw_deg=25.0,
            head_pitch_deg=4.0,
            head_roll_deg=3.0,
            shoulders_visible=True,
            shoulder_tilt_deg=4.0,
            upper_body_distance_status="good",
            brightness_luma=125.0,
            quality_flags=["poor_framing"],
        ),
    ]
    summary = summarize_visual_observations(frames, sample_interval_seconds=0.5)
    assert summary.total_frames_analyzed == 2
    assert summary.face_visibility_percentage == 100.0
    assert summary.face_centered_percentage == 50.0
    assert summary.approx_camera_gaze_percentage == 50.0
    assert summary.excessive_head_movement_events == 1
    assert "calibration" in summary.gaze_calibration_disclaimer.lower() or "approximation" in summary.gaze_calibration_disclaimer.lower()
    joined = " ".join(summary.observations + summary.suggestions).lower()
    assert "dishonest" not in joined
    assert "nervous" not in joined
