"""Monotonic session timing and audio/camera/question synchronization engine."""

from __future__ import annotations

from app.schemas.interview import EventType, SyncEvent
from app.schemas.vision import FrameObservation


class SynchronizationEngine:
    """Aligns question prompts, speech timestamps, and camera observations on a monotonic clock."""

    def __init__(
        self,
        session_id: str,
        audio_offset_ms: int = 0,
        camera_offset_ms: int = 0,
    ) -> None:
        self.session_id = session_id
        self.audio_offset_ms = audio_offset_ms
        self.camera_offset_ms = camera_offset_ms

    def normalize_audio_timestamp(self, raw_ms: int) -> int:
        return max(0, raw_ms + self.audio_offset_ms)

    def normalize_camera_timestamp(self, raw_ms: int) -> int:
        return max(0, raw_ms + self.camera_offset_ms)

    def create_event(
        self,
        event_type: EventType,
        timestamp_ms: int,
        question_id: str | None = None,
        answer_id: str | None = None,
        payload: dict | None = None,
    ) -> SyncEvent:
        return SyncEvent(
            session_id=self.session_id,
            question_id=question_id,
            answer_id=answer_id,
            timestamp_ms=max(0, timestamp_ms),
            event_type=event_type,
            payload=payload or {},
        )

    def bind_visual_observations_to_answer(
        self,
        observations: list[FrameObservation],
        question_id: str,
        answer_id: str,
        answer_start_ms: int,
        answer_end_ms: int,
    ) -> tuple[list[FrameObservation], list[SyncEvent]]:
        """Filter and shift camera observations falling inside [answer_start_ms, answer_end_ms]."""
        matched_frames: list[FrameObservation] = []
        sync_events: list[SyncEvent] = []
        for obs in observations:
            aligned_ts = self.normalize_camera_timestamp(obs.timestamp_ms)
            if answer_start_ms <= aligned_ts <= answer_end_ms:
                shifted = obs.model_copy(update={"timestamp_ms": aligned_ts})
                matched_frames.append(shifted)
                sync_events.append(
                    self.create_event(
                        event_type="visual_observation",
                        timestamp_ms=aligned_ts,
                        question_id=question_id,
                        answer_id=answer_id,
                        payload={
                            "face_visible": shifted.face_visible,
                            "approx_camera_gaze": shifted.approx_camera_gaze,
                            "face_centered": shifted.face_centered,
                        },
                    )
                )
        return matched_frames, sync_events

    def build_answer_timeline(
        self,
        question_id: str,
        answer_id: str,
        answer_start_ms: int,
        answer_end_ms: int,
        speech_segments_ms: list[tuple[int, int]],
        long_pause_timestamps_ms: list[int],
        visual_events: list[SyncEvent],
    ) -> list[SyncEvent]:
        """Merge question, answer, speech, pause, and visual events sorted monotonically."""
        events: list[SyncEvent] = [
            self.create_event("answer_started", answer_start_ms, question_id, answer_id),
            self.create_event("answer_ended", answer_end_ms, question_id, answer_id),
        ]
        for s_ms, e_ms in speech_segments_ms:
            events.append(
                self.create_event(
                    "speech_detected",
                    answer_start_ms + self.normalize_audio_timestamp(s_ms),
                    question_id,
                    answer_id,
                    {"duration_ms": max(0, e_ms - s_ms)},
                )
            )
        for p_ms in long_pause_timestamps_ms:
            events.append(
                self.create_event(
                    "long_pause_detected",
                    answer_start_ms + self.normalize_audio_timestamp(p_ms),
                    question_id,
                    answer_id,
                )
            )
        events.extend(visual_events)
        events.sort(key=lambda ev: ev.timestamp_ms)
        return events
