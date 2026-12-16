"""Deterministic presentation delivery scoring & final weighted coaching score engine."""

from __future__ import annotations

from app.schemas.evaluation import (
    AnswerEvaluationResult,
    FinalScoreBreakdown,
    PresentationDeliveryScore,
    PresentationMetricComponent,
)
from app.schemas.questions import InterviewType
from app.schemas.speech import SpeechMetricsResult
from app.schemas.vision import VisualPresentationSummary


CATEGORY_WEIGHTS: dict[InterviewType, dict[str, float]] = {
    "mixed": {
        "answer_quality": 0.40,
        "technical_knowledge": 0.20,
        "communication_delivery": 0.25,
        "visual_presentation": 0.15,
    },
    "technical": {
        "answer_quality": 0.35,
        "technical_knowledge": 0.35,
        "communication_delivery": 0.20,
        "visual_presentation": 0.10,
    },
    "hr": {
        "answer_quality": 0.45,
        "technical_knowledge": 0.10,
        "communication_delivery": 0.30,
        "visual_presentation": 0.15,
    },
    "behavioral": {
        "answer_quality": 0.45,
        "technical_knowledge": 0.10,
        "communication_delivery": 0.30,
        "visual_presentation": 0.15,
    },
}


# Starting defaults, NOT scientific truth. Must be tuned with real recordings (see Step 15).
WPM_TARGETS: dict[str, tuple[float, float]] = {
    "en": (105.0, 165.0),
    "ur_script": (90.0, 150.0),
    "roman_ur": (95.0, 155.0),
    "mixed": (100.0, 160.0),
}


def pace_score(wpm: float, language: str = "en") -> tuple[float, float, float]:
    """Compute language-aware speaking pace score and return (score, low_wpm, high_wpm)."""
    low, high = WPM_TARGETS.get(language, WPM_TARGETS["en"])
    if low <= wpm <= high:
        return 92.0, low, high
    dist = min(abs(wpm - low), abs(wpm - high))
    return max(45.0, round(92.0 - dist * 0.65, 1)), low, high


def compute_presentation_delivery_score(
    speech_metrics_list: list[SpeechMetricsResult],
    visual_summary: VisualPresentationSummary | None,
    language: str = "en",
) -> PresentationDeliveryScore:
    """Compute observable presentation delivery metrics without any psychological claims."""
    components: list[PresentationMetricComponent] = []

    # 1. Communication components from speech metrics
    if speech_metrics_list:
        avg_wpm = sum(m.words_per_minute for m in speech_metrics_list) / len(speech_metrics_list)
        p_score, low_wpm, high_wpm = pace_score(avg_wpm, language)
        components.append(
            PresentationMetricComponent(
                name="Speaking Pace",
                score=p_score,
                status="assessed",
                evidence=f"Average pace was {avg_wpm:.1f} WPM (target range {int(low_wpm)}-{int(high_wpm)} WPM for {language}).",
            )
        )

        total_words = sum(m.word_count for m in speech_metrics_list)
        total_fillers = sum(m.total_filler_words for m in speech_metrics_list)
        filler_pct = (total_fillers / max(total_words, 1)) * 100.0
        filler_score = max(40.0, round(100.0 - max(0.0, filler_pct - 2.0) * 6.0, 1))
        components.append(
            PresentationMetricComponent(
                name="Filler Word Frequency",
                score=filler_score,
                status="assessed",
                evidence=f"Observed {total_fillers} filler word(s) across {total_words} spoken words ({filler_pct:.1f}%).",
            )
        )

        avg_activity = sum(m.speech_activity_percentage for m in speech_metrics_list) / len(speech_metrics_list)
        clarity_score = round(min(100.0, 55.0 + avg_activity * 0.45), 1)
        components.append(
            PresentationMetricComponent(
                name="Speech Activity & Continuity",
                score=clarity_score,
                status="assessed",
                evidence=f"Average active speech ratio was {avg_activity:.1f}%.",
            )
        )
        comm_score: float | None = round((p_score + filler_score + clarity_score) / 3.0, 1)
    else:
        comm_score = None
        components.append(
            PresentationMetricComponent(
                name="Speech Metrics",
                score=None,
                status="unavailable",
                evidence="Text-only or no audio timing recorded; communication delivery not assessed.",
            )
        )

    # 2. Visual presentation components (strictly observable)
    visual_scores: list[float] = []
    if visual_summary and visual_summary.total_frames_analyzed > 0:
        vis_pct = visual_summary.face_visibility_percentage
        components.append(
            PresentationMetricComponent(
                name="Face Visibility",
                score=vis_pct,
                status="assessed",
                evidence=f"Face visible in {vis_pct}% of {visual_summary.total_frames_analyzed} sampled frames.",
            )
        )
        visual_scores.append(vis_pct)

        cent_pct = visual_summary.face_centered_percentage
        components.append(
            PresentationMetricComponent(
                name="Camera Framing",
                score=cent_pct,
                status="assessed",
                evidence=f"Face centered in preferred frame region in {cent_pct}% of sampled frames.",
            )
        )
        visual_scores.append(cent_pct)

        if visual_summary.approx_camera_gaze_percentage is not None:
            gaze_s = visual_summary.approx_camera_gaze_percentage
            components.append(
                PresentationMetricComponent(
                    name="Approximate Camera-Directed Gaze",
                    score=gaze_s,
                    status="assessed",
                    evidence=f"Approximate gaze toward camera in {gaze_s}% of measurable frames (subject to device/glasses angle).",
                )
            )
            visual_scores.append(gaze_s)
        else:
            components.append(
                PresentationMetricComponent(
                    name="Approximate Camera-Directed Gaze",
                    score=None,
                    status="unavailable",
                    evidence="Could not reliably measure iris/head gaze due to framing or lighting.",
                )
            )

        if visual_summary.posture_alignment_ok_percentage is not None:
            post_s = visual_summary.posture_alignment_ok_percentage
            components.append(
                PresentationMetricComponent(
                    name="Upper-Body Framing & Alignment",
                    score=post_s,
                    status="assessed",
                    evidence=f"Upper-body shoulders visible in {visual_summary.upper_body_visible_percentage}% of frames with {post_s}% balanced alignment.",
                )
            )
            visual_scores.append(post_s)
        else:
            components.append(
                PresentationMetricComponent(
                    name="Upper-Body Framing & Alignment",
                    score=None,
                    status="unavailable",
                    evidence="Shoulders were outside the frame; posture alignment marked unavailable.",
                )
            )

        visual_score = round(sum(visual_scores) / len(visual_scores), 1) if visual_scores else None
    else:
        visual_score = None
        components.append(
            PresentationMetricComponent(
                name="Visual Presentation",
                score=None,
                status="unavailable",
                evidence="Camera analysis was disabled or no visual frames were captured.",
            )
        )

    if comm_score is not None and visual_score is not None:
        overall_pres: float | None = round((comm_score * 0.625) + (visual_score * 0.375), 1)
    elif comm_score is not None:
        overall_pres = comm_score
    elif visual_score is not None:
        overall_pres = visual_score
    else:
        overall_pres = None

    return PresentationDeliveryScore(
        overall_score=overall_pres,
        visual_score=visual_score,
        communication_score=comm_score,
        components=components,
    )


def compute_final_scores(
    evaluations: list[AnswerEvaluationResult],
    presentation: PresentationDeliveryScore,
    interview_type: InterviewType = "mixed",
) -> FinalScoreBreakdown:
    """Deterministically calculate weighted final scores, re-normalizing if visual data is absent."""
    base_weights = dict(CATEGORY_WEIGHTS.get(interview_type, CATEGORY_WEIGHTS["mixed"]))

    if evaluations:
        answer_quality = round(
            sum((e.relevance + e.completeness + e.clarity + e.structure) / 4.0 for e in evaluations)
            / len(evaluations),
            1,
        )
        tech_knowledge = round(
            sum(e.technical_accuracy for e in evaluations) / len(evaluations),
            1,
        )
    else:
        answer_quality = 0.0
        tech_knowledge = 0.0

    comm_score = presentation.communication_score
    visual_score = presentation.visual_score

    components_map: dict[str, float | None] = {
        "answer_quality": answer_quality if evaluations else None,
        "technical_knowledge": tech_knowledge if evaluations else None,
        "communication_delivery": comm_score,
        "visual_presentation": visual_score,
    }
    active = {k: v for k, v in components_map.items() if v is not None}
    total_active = sum(base_weights[k] for k in active) or 1.0
    applied_weights = {
        k: (round(base_weights[k] / total_active, 4) if k in active else 0.0)
        for k in components_map
    }
    overall = round(sum(active[k] * applied_weights[k] for k in active), 1) if active else 0.0

    vis_status = "Assessed" if visual_score is not None else "Not Assessed"
    comm_status = "Assessed" if comm_score is not None else "Not Assessed"
    not_assessed = [k for k, v in components_map.items() if v is None]
    missing_expl = (
        "Not assessed: "
        + ", ".join(n.replace("_", " ") for n in not_assessed)
        + ". Remaining weights were re-normalized to 100%."
    ) if not_assessed else None

    q_scores = [
        {
            "question_id": e.question_id,
            "answer_id": e.answer_id,
            "score": round((e.relevance + e.technical_accuracy + e.completeness + e.clarity + e.structure) / 5.0, 1),
            "language_detected": e.language_detected,
        }
        for e in evaluations
    ]

    return FinalScoreBreakdown(
        overall_coaching_score=overall,
        answer_quality_score=answer_quality,
        technical_knowledge_score=tech_knowledge,
        communication_delivery_score=comm_score,
        communication_status=comm_status,  # type: ignore[arg-type]
        visual_presentation_score=visual_score,
        visual_status=vis_status,  # type: ignore[arg-type]
        weights_applied=applied_weights,
        missing_data_explanation=missing_expl,
        question_scores=q_scores,
    )
