"""Live interview session state machine with consent enforcement and duplicate guards."""

from __future__ import annotations

from uuid import uuid4
from app.schemas.interview import (
    InterviewConsent,
    InterviewSessionState,
    SubmittedAnswerRecord,
)
from app.schemas.questions import InterviewQuestionItem, InterviewType, LanguagePreference
from app.schemas.speech import BilingualTranscript, SpeechMetricsResult
from app.schemas.vision import FrameObservation
from app.services.computer_vision.analyzer import summarize_visual_observations
from app.services.synchronization.sync_engine import SynchronizationEngine


class InterviewFlowError(ValueError):
    """Raised on invalid state transitions, missing consent, or duplicate submissions."""


class DuplicateAnswerError(InterviewFlowError):
    """Raised when an answer for the same question is submitted twice without repeat."""


def build_opening_greeting(language_preference: LanguagePreference) -> str:
    en = (
        "Hello! Welcome to your mock interview. I have reviewed your resume. "
        "Let's start with a simple introduction. Could you please tell me about yourself?"
    )
    if language_preference == "ur":
        return (
            "Assalam-o-Alaikum! Aapke mock interview mein khush amdeed. "
            "Maine aapka resume dekh liya hai. Aaiye aik simple introduction se shuru karte hain — apne baare mein batayein."
        )
    if language_preference == "bilingual":
        return f"{en} (Aap English ya Urdu dono mein jawab de sakte hain.)"
    return en


class InterviewOrchestrator:
    """Coordinates interview lifecycle, question progression, skip/repeat, and synchronization."""

    def create_session(
        self,
        user_id: str,
        job_role: str,
        questions: list[InterviewQuestionItem],
        interview_type: InterviewType = "mixed",
        language_preference: LanguagePreference = "bilingual",
        resume_id: str | None = None,
        audio_offset_ms: int = 0,
        camera_offset_ms: int = 0,
    ) -> InterviewSessionState:
        if not questions:
            raise InterviewFlowError("Cannot create an interview session without questions.")
        return InterviewSessionState(
            user_id=user_id,
            resume_id=resume_id,
            job_role=job_role,
            interview_type=interview_type,
            language_preference=language_preference,
            questions=questions,
            audio_offset_ms=audio_offset_ms,
            camera_offset_ms=camera_offset_ms,
            opening_prompt=build_opening_greeting(language_preference),
        )

    def start_session(
        self,
        session: InterviewSessionState,
        consent: InterviewConsent,
        timestamp_ms: int = 0,
    ) -> InterviewSessionState:
        if not consent.text_only_mode and not consent.microphone_consent:
            raise InterviewFlowError("Microphone consent is required unless text-only mode is selected.")
        if consent.camera_analysis_enabled and not consent.camera_consent:
            raise InterviewFlowError("Explicit camera consent is required to enable camera analysis.")

        session.consent = consent
        session.status = "in_progress"
        sync = SynchronizationEngine(session.session_id, session.audio_offset_ms, session.camera_offset_ms)
        first_q = session.questions[0]
        session.events.append(sync.create_event("question_started", timestamp_ms, first_q.question_id))
        return session

    def get_current_question(self, session: InterviewSessionState) -> InterviewQuestionItem | None:
        if 0 <= session.current_question_index < len(session.questions):
            return session.questions[session.current_question_index]
        return None

    def submit_answer(
        self,
        session: InterviewSessionState,
        question_id: str,
        transcript: BilingualTranscript,
        answer_start_ms: int,
        answer_end_ms: int,
        speech_metrics: SpeechMetricsResult | None = None,
        raw_visual_observations: list[FrameObservation] | None = None,
        speech_segments_ms: list[tuple[int, int]] | None = None,
        long_pause_timestamps_ms: list[int] | None = None,
    ) -> SubmittedAnswerRecord:
        if session.status not in ("in_progress", "paused"):
            raise InterviewFlowError(f"Cannot submit answer while session status is '{session.status}'.")

        q_obj = next((q for q in session.questions if q.question_id == question_id), None)
        if q_obj is None:
            raise InterviewFlowError(f"Question '{question_id}' does not belong to session '{session.session_id}'.")

        if any(a.question_id == question_id and not a.skipped for a in session.answers):
            raise DuplicateAnswerError(f"Answer already submitted for question '{question_id}'.")

        answer_id = str(uuid4())
        sync = SynchronizationEngine(session.session_id, session.audio_offset_ms, session.camera_offset_ms)

        matched_visuals: list[FrameObservation] = []
        vis_events = []
        vis_summary = None
        if session.consent.camera_analysis_enabled and raw_visual_observations:
            matched_visuals, vis_events = sync.bind_visual_observations_to_answer(
                raw_visual_observations,
                question_id,
                answer_id,
                answer_start_ms,
                answer_end_ms,
            )
            vis_summary = summarize_visual_observations(matched_visuals)

        timeline = sync.build_answer_timeline(
            question_id=question_id,
            answer_id=answer_id,
            answer_start_ms=answer_start_ms,
            answer_end_ms=answer_end_ms,
            speech_segments_ms=speech_segments_ms or [],
            long_pause_timestamps_ms=long_pause_timestamps_ms or [],
            visual_events=vis_events,
        )

        record = SubmittedAnswerRecord(
            answer_id=answer_id,
            session_id=session.session_id,
            question_id=question_id,
            question_text=q_obj.question,
            started_at_ms=answer_start_ms,
            ended_at_ms=answer_end_ms,
            skipped=False,
            transcript=transcript,
            speech_metrics=speech_metrics,
            visual_observations=matched_visuals,
            visual_summary=vis_summary,
            timeline_events=timeline,
        )
        session.answers.append(record)
        session.events.extend(timeline)
        self._advance_pointer(session, answer_end_ms)
        return record

    def skip_current_question(self, session: InterviewSessionState, timestamp_ms: int) -> InterviewQuestionItem | None:
        current = self.get_current_question(session)
        if current is None:
            return None
        sync = SynchronizationEngine(session.session_id)
        session.events.append(sync.create_event("question_skipped", timestamp_ms, current.question_id))
        session.answers.append(
            SubmittedAnswerRecord(
                session_id=session.session_id,
                question_id=current.question_id,
                question_text=current.question,
                started_at_ms=timestamp_ms,
                ended_at_ms=timestamp_ms,
                skipped=True,
                transcript=BilingualTranscript(original_transcript="", normalized_transcript=""),
            )
        )
        self._advance_pointer(session, timestamp_ms)
        return self.get_current_question(session)

    def repeat_current_question(self, session: InterviewSessionState, timestamp_ms: int) -> InterviewQuestionItem | None:
        current = self.get_current_question(session)
        if current is None:
            return None
        sync = SynchronizationEngine(session.session_id)
        session.events.append(sync.create_event("question_repeated", timestamp_ms, current.question_id))
        return current

    def pause_session(self, session: InterviewSessionState, timestamp_ms: int) -> None:
        if session.status == "in_progress":
            session.status = "paused"
            session.events.append(SynchronizationEngine(session.session_id).create_event("session_paused", timestamp_ms))

    def resume_session(self, session: InterviewSessionState, timestamp_ms: int) -> None:
        if session.status == "paused":
            session.status = "in_progress"
            session.events.append(SynchronizationEngine(session.session_id).create_event("session_resumed", timestamp_ms))

    def complete_session(self, session: InterviewSessionState, early: bool = False) -> InterviewSessionState:
        session.status = "ended_early" if early else "completed"
        return session

    def _advance_pointer(self, session: InterviewSessionState, timestamp_ms: int) -> None:
        session.current_question_index += 1
        if session.current_question_index >= len(session.questions):
            session.status = "completed"
        else:
            next_q = session.questions[session.current_question_index]
            session.events.append(
                SynchronizationEngine(session.session_id).create_event(
                    "question_started", timestamp_ms, next_q.question_id
                )
            )
