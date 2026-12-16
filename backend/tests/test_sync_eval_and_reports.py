"""Independent tests for Phase F Sync/Orchestrator, Phase G Evaluator/Scoring, and Phase H Reports."""

import asyncio
import json
from pathlib import Path
from pypdf import PdfReader

from app.schemas.cv import StructuredCVData
from app.schemas.interview import InterviewConsent
from app.schemas.questions import InterviewQuestionItem
from app.schemas.report import InterviewReportPayload, QuestionReportEntry
from app.schemas.speech import SpeechMetricsResult
from app.schemas.vision import FrameObservation
from app.services.evaluation.evaluator import AnswerEvaluator
from app.services.interview.orchestrator import DuplicateAnswerError, InterviewFlowError, InterviewOrchestrator
from app.services.reporting.plan_generator import generate_seven_day_plan
from app.services.reporting.report_generator import ReportGenerator, shape_rtl_text
from app.services.scoring.scoring_engine import (
    compute_final_scores,
    compute_presentation_delivery_score,
)
from app.services.speech.bilingual import build_bilingual_transcript


class _OfflineEvalOllama:
    async def generate_json(self, *args, **kwargs):
        from app.services.llm.ollama_client import OllamaUnavailableError
        raise OllamaUnavailableError("offline")


def _sample_questions() -> list[InterviewQuestionItem]:
    return [
        InterviewQuestionItem(
            question_id="q-1",
            question="Explain database normalization.",
            category="technical_knowledge",
            difficulty="medium",
            expected_answer_concepts=["1NF/2NF/3NF", "redundancy", "foreign keys"],
            related_cv_skills=["SQL"],
        ),
        InterviewQuestionItem(
            question_id="q-2",
            question="Describe a challenging bug you fixed using STAR.",
            category="behavioral",
            difficulty="medium",
            expected_answer_concepts=["situation", "task", "action", "result"],
            related_cv_skills=["Python"],
        ),
    ]


def test_orchestrator_consent_duplicate_guard_and_sync_alignment():
    orch = InterviewOrchestrator()
    qs = _sample_questions()
    session = orch.create_session(
        user_id="user-1",
        job_role="Backend Engineer",
        questions=qs,
        audio_offset_ms=100,
        camera_offset_ms=50,
    )

    # Cannot enable camera analysis without camera consent
    try:
        orch.start_session(
            session,
            InterviewConsent(camera_consent=False, microphone_consent=True, camera_analysis_enabled=True),
        )
        assert False, "Expected InterviewFlowError"
    except InterviewFlowError:
        pass

    orch.start_session(
        session,
        InterviewConsent(camera_consent=True, microphone_consent=True, camera_analysis_enabled=True),
        timestamp_ms=1000,
    )

    bt = build_bilingual_transcript("Database normalization 1NF aur 3NF ke zariye redundancy kam karta hai.")
    obs = [
        FrameObservation(
            timestamp_ms=1150,  # shifted +50ms -> 1200ms (inside [1000, 5000])
            face_visible=True,
            face_count=1,
            face_centered=True,
            face_partially_outside=False,
            approx_camera_gaze="toward_camera",
            brightness_luma=120.0,
        ),
        FrameObservation(
            timestamp_ms=9000,  # outside answer window -> must not attach to q-1
            face_visible=True,
            face_count=1,
            face_centered=True,
            face_partially_outside=False,
            approx_camera_gaze="toward_camera",
            brightness_luma=120.0,
        ),
    ]

    ans = orch.submit_answer(
        session=session,
        question_id="q-1",
        transcript=bt,
        answer_start_ms=1000,
        answer_end_ms=5000,
        raw_visual_observations=obs,
        speech_segments_ms=[(200, 3500)],
        long_pause_timestamps_ms=[2100],
    )
    assert len(ans.visual_observations) == 1
    assert ans.visual_observations[0].timestamp_ms == 1200
    assert ans.timeline_events == sorted(ans.timeline_events, key=lambda e: e.timestamp_ms)

    # Duplicate submission prevented
    try:
        orch.submit_answer(session, "q-1", bt, 6000, 7000)
        assert False, "Expected DuplicateAnswerError"
    except DuplicateAnswerError:
        pass

    # Skip q-2 -> completes session
    orch.skip_current_question(session, 8000)
    assert session.status == "completed"


def test_bilingual_evaluation_does_not_penalize_urdu_and_scoring_handles_missing_camera():
    evaluator = AnswerEvaluator(ollama_client=_OfflineEvalOllama())  # type: ignore[arg-type]
    q = _sample_questions()[0]
    bt_ur = build_bilingual_transcript(
        "Database normalization 1NF 2NF aur 3NF ke rules use karke data redundancy khatam karta hai aur foreign keys se tables link hote hain."
    )
    orch = InterviewOrchestrator()
    sess = orch.create_session("u1", "Backend", [q])
    orch.start_session(sess, InterviewConsent(microphone_consent=True, camera_analysis_enabled=False))
    ans = orch.submit_answer(sess, q.question_id, bt_ur, 0, 10000)

    eval_res = asyncio.run(evaluator.evaluate_answer(q, ans, StructuredCVData()))
    assert eval_res.technical_accuracy >= 70.0
    assert eval_res.language_detected in ("mixed", "roman_ur")

    sm = SpeechMetricsResult(
        word_count=20,
        speaking_duration_seconds=9.0,
        total_response_duration_seconds=10.0,
        words_per_minute=133.3,
        speech_activity_percentage=90.0,
        long_pause_count=0,
        filler_counts={},
        total_filler_words=0,
        repeated_phrases=[],
        response_start_ms=500,
        response_end_ms=9500,
    )
    pres = compute_presentation_delivery_score([sm], visual_summary=None)
    assert pres.visual_score is None
    final = compute_final_scores([eval_res], pres, interview_type="technical")
    assert final.visual_status == "Not Assessed"
    assert abs(sum(final.weights_applied.values()) - 1.0) < 1e-3
    assert final.missing_data_explanation is not None


def test_seven_day_plan_and_multiformat_rtl_report_export(tmp_path: Path):
    q = _sample_questions()[0]
    bt = build_bilingual_transcript("میں Python اور SQL کے ساتھ Database normalization استعمال کرتا ہوں۔")
    orch = InterviewOrchestrator()
    sess = orch.create_session("u1", "Backend Engineer", [q], language_preference="bilingual")
    orch.start_session(sess, InterviewConsent(microphone_consent=True, camera_analysis_enabled=False))
    ans = orch.submit_answer(sess, q.question_id, bt, 0, 8000)

    ev = asyncio.run(AnswerEvaluator(ollama_client=_OfflineEvalOllama()).evaluate_answer(q, ans))  # type: ignore[arg-type]
    pres = compute_presentation_delivery_score([], None)
    final = compute_final_scores([ev], pres, interview_type="mixed")
    plan = generate_seven_day_plan(final, [ev], pres, [])

    assert len(plan.days) == 7
    assert len(plan.strongest_areas) >= 1

    payload = InterviewReportPayload(
        session_id=sess.session_id,
        candidate_name="Ali Raza",
        job_role="Backend Engineer",
        interview_type="mixed",
        report_language="bilingual",
        final_scores=final,
        presentation_delivery=pres,
        question_reports=[
            QuestionReportEntry(
                question_id=q.question_id,
                question_text=q.question,
                original_spoken_answer=bt.original_transcript,
                normalized_transcript=bt.normalized_transcript,
                language_detected=bt.primary_language,
                answer_score=final.question_scores[0]["score"],
                evaluation=ev,
            )
        ],
        improvement_plan=plan,
        generated_at_iso="2026-11-25T07:40:00Z",
    )

    gen = ReportGenerator()
    json_path = gen.export_json(payload, tmp_path / "report.json")
    docx_path = gen.export_docx(payload, tmp_path / "report.docx")
    pdf_path = gen.export_pdf(payload, tmp_path / "report.pdf")

    assert json.loads(json_path.read_text(encoding="utf-8"))["session_id"] == sess.session_id
    assert docx_path.exists() and docx_path.stat().st_size > 1000
    assert pdf_path.exists() and pdf_path.stat().st_size > 1000

    # Verify RTL shaping transforms Urdu string cleanly and PDF is readable
    shaped = shape_rtl_text("میرا نام علی ہے")
    assert shaped != ""
    reader = PdfReader(str(pdf_path))
    assert len(reader.pages) >= 1
