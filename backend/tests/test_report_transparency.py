"""Tests for Step 8: evaluation_source in reports and fallback transparency note."""

import json
from pathlib import Path

from app.schemas.evaluation import (
    AnswerEvaluationResult,
    FinalScoreBreakdown,
    PresentationDeliveryScore,
)
from app.schemas.report import (
    ImprovementDayPlan,
    InterviewReportPayload,
    QuestionReportEntry,
    SevenDayImprovementPlan,
)
from app.services.reporting.report_generator import ReportGenerator


def _base_payload(source: str) -> InterviewReportPayload:
    ev = AnswerEvaluationResult(
        question_id="q1",
        answer_id="a1",
        rubric_applied="technical",
        language_detected="en",
        relevance=80.0,
        technical_accuracy=80.0,
        completeness=80.0,
        clarity=80.0,
        structure=80.0,
        evaluation_source=source,  # type: ignore[arg-type]
        model_used="qwen2.5:3b-instruct" if source == "ollama_llm" else None,
    )
    return InterviewReportPayload(
        session_id="s1",
        candidate_name="Ali",
        job_role="Backend Engineer",
        interview_type="technical",
        final_scores=FinalScoreBreakdown(
            overall_coaching_score=80.0,
            answer_quality_score=80.0,
            technical_knowledge_score=80.0,
            communication_delivery_score=None,
            communication_status="Not Assessed",
            visual_presentation_score=None,
            visual_status="Not Assessed",
            weights_applied={"answer_quality": 0.5, "technical_knowledge": 0.5, "communication_delivery": 0.0, "visual_presentation": 0.0},
        ),
        presentation_delivery=PresentationDeliveryScore(overall_score=None, visual_score=None, communication_score=None),
        question_reports=[
            QuestionReportEntry(
                question_id="q1",
                question_text="What is REST?",
                original_spoken_answer="Stateless HTTP API",
                normalized_transcript="Stateless HTTP API",
                language_detected="en",
                answer_score=80.0,
                evaluation_source=source,  # type: ignore[arg-type]
                model_used=ev.model_used,
                evaluation=ev,
            )
        ],
        improvement_plan=SevenDayImprovementPlan(
            days=[
                ImprovementDayPlan(
                    day=i,
                    focus_area="Practice",
                    task_title=f"Day {i}",
                    action_steps=["Step 1"],
                    evidence_basis="Baseline",
                )
                for i in range(1, 8)
            ]
        ),
        generated_at_iso="2026-12-11T00:00:00Z",
    )


def test_report_includes_evaluation_source_and_fallback_note(tmp_path: Path):
    gen = ReportGenerator()
    fb_path = gen.export_json(_base_payload("deterministic_fallback"), tmp_path / "fb.json")
    fb_data = json.loads(fb_path.read_text(encoding="utf-8"))
    assert fb_data["question_reports"][0]["evaluation_source"] == "deterministic_fallback"
    assert fb_data["evaluation_transparency_note"] is not None

    llm_path = gen.export_json(_base_payload("ollama_llm"), tmp_path / "llm.json")
    llm_data = json.loads(llm_path.read_text(encoding="utf-8"))
    assert llm_data["question_reports"][0]["evaluation_source"] == "ollama_llm"
    assert llm_data["evaluation_transparency_note"] is None
