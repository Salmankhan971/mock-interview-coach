"""Evidence-based personalized 7-day practice plan generator."""

from __future__ import annotations

from app.schemas.evaluation import (
    AnswerEvaluationResult,
    FinalScoreBreakdown,
    PresentationDeliveryScore,
)
from app.schemas.report import ImprovementDayPlan, SevenDayImprovementPlan
from app.schemas.speech import SpeechMetricsResult


def generate_seven_day_plan(
    scores: FinalScoreBreakdown,
    evaluations: list[AnswerEvaluationResult],
    presentation: PresentationDeliveryScore,
    speech_metrics_list: list[SpeechMetricsResult],
) -> SevenDayImprovementPlan:
    """Build a 7-day practice plan grounded strictly in observed session metrics & gaps."""
    dimension_scores = {
        "Answer Quality": scores.answer_quality_score,
        "Technical Knowledge": scores.technical_knowledge_score,
    }
    if scores.communication_delivery_score is not None:
        dimension_scores["Communication Delivery"] = scores.communication_delivery_score
    if scores.visual_presentation_score is not None:
        dimension_scores["Visual Presentation"] = scores.visual_presentation_score

    ranked = sorted(dimension_scores.items(), key=lambda item: item[1], reverse=True)
    strongest = [f"{name} ({val}/100)" for name, val in ranked[:2]]
    weakest = [f"{name} ({val}/100)" for name, val in ranked[-2:]]

    all_missing: list[str] = []
    for ev in evaluations:
        for concept in ev.missing_concepts:
            if concept not in all_missing:
                all_missing.append(concept)

    total_fillers = sum(m.total_filler_words for m in speech_metrics_list)
    avg_wpm = (
        round(sum(m.words_per_minute for m in speech_metrics_list) / len(speech_metrics_list), 1)
        if speech_metrics_list
        else None
    )
    long_pauses = sum(m.long_pause_count for m in speech_metrics_list)

    visual_comp_notes = [
        c.evidence for c in presentation.components
        if c.status == "assessed" and c.score is not None and c.score < 75.0
    ]

    days = [
        ImprovementDayPlan(
            day=1,
            focus_area="Structured Self-Introduction",
            task_title="Practice a 60-second CV-aligned self-introduction",
            action_steps=[
                "Record a 3-part introduction: current education/role, top 2 CV projects, and motivation for the target role.",
                "Keep sentences concise in your preferred interview language (English or Urdu-English).",
            ],
            evidence_basis=f"Baseline Answer Quality score: {scores.answer_quality_score}/100.",
        ),
        ImprovementDayPlan(
            day=2,
            focus_area="Technical Concept Depth",
            task_title="Drill missing technical concepts from your session",
            action_steps=[
                f"Review and explain aloud: {', '.join(all_missing[:3]) or 'core CV skills and project architecture'}.",
                "Pair each concept with one concrete implementation example from your CV.",
            ],
            evidence_basis=(
                f"Technical Knowledge score: {scores.technical_knowledge_score}/100; "
                f"identified gaps: {', '.join(all_missing[:3]) or 'none flagged'}."
            ),
        ),
        ImprovementDayPlan(
            day=3,
            focus_area="Filler Reduction & Pacing",
            task_title="Deliver 3 answers replacing fillers with brief pauses",
            action_steps=[
                "Pause silently for 0.5 seconds instead of using filler words between thoughts.",
                "Aim for a steady 115-155 WPM speaking pace.",
            ],
            evidence_basis=(
                f"Observed {total_fillers} filler word(s), {long_pauses} long pause(s)"
                + (f", and average pace {avg_wpm} WPM." if avg_wpm is not None else ".")
            ),
        ),
        ImprovementDayPlan(
            day=4,
            focus_area="Answer Structure",
            task_title="Practice Problem -> Mechanism -> Example framing",
            action_steps=[
                "Answer 4 technical questions using a 3-step outline: definition, how it works, and a real project case.",
                "Avoid repeating earlier sentences by summarizing once cleanly.",
            ],
            evidence_basis=(
                f"Communication Delivery score: {scores.communication_delivery_score}/100."
                if scores.communication_delivery_score is not None
                else "Communication Delivery: Not Assessed (text-only session)."
            ),
        ),
        ImprovementDayPlan(
            day=5,
            focus_area="Camera Framing & Environment" if scores.visual_presentation_score is not None else "Audio Clarity & Setup",
            task_title=(
                "Calibrate camera height, lighting, and upper-body framing"
                if scores.visual_presentation_score is not None
                else "Test microphone levels and quiet environment setup"
            ),
            action_steps=[
                "Place your device at eye level with front-facing light and upper shoulders visible."
                if scores.visual_presentation_score is not None
                else "Run a 30-second microphone check before enabling camera mode.",
                "Keep reference notes close to the camera lens if needed.",
            ],
            evidence_basis=(
                visual_comp_notes[0]
                if visual_comp_notes
                else (
                    f"Visual Presentation score: {scores.visual_presentation_score}/100."
                    if scores.visual_presentation_score is not None
                    else "Visual presentation was Not Assessed in this session."
                )
            ),
        ),
        ImprovementDayPlan(
            day=6,
            focus_area="Behavioral Storytelling (STAR)",
            task_title="Prepare 2 STAR stories from projects or internships",
            action_steps=[
                "Write bullet points for Situation, Task, Action, and measurable Result.",
                "Practice delivering each story in under 90 seconds.",
            ],
            evidence_basis="Behavioral readiness reinforces overall Answer Quality and Clarity.",
        ),
        ImprovementDayPlan(
            day=7,
            focus_area="Full Mock Interview Benchmark",
            task_title="Complete a full mock interview and compare scores",
            action_steps=[
                "Run a new session in the same role and compare Overall Coaching Score and missing concepts.",
                "Verify reduction in filler words and improved concept completeness.",
            ],
            evidence_basis=f"Current benchmark Overall Coaching Score: {scores.overall_coaching_score}/100.",
        ),
    ]

    return SevenDayImprovementPlan(
        strongest_areas=strongest,
        weakest_areas=weakest,
        days=days,
    )
