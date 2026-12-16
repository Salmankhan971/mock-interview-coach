"""Benchmark bilingual fairness (English vs Roman Urdu vs Urdu script) and discrimination of AnswerEvaluator."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.interview import SubmittedAnswerRecord
from app.schemas.questions import InterviewQuestionItem
from app.services.evaluation.evaluator import AnswerEvaluator
from app.services.llm.ollama_client import OllamaClient
from app.services.speech.bilingual import build_bilingual_transcript


BAD_ANSWERS = [
    ("What is the difference between a list and a tuple in Python?", "I like cricket and pizza."),
    ("Explain database indexing and its main tradeoff.", "I don't know."),
    ("Explain ACID properties in relational databases.", "Databases store things on computers."),
]


def _avg_score(res) -> float:
    return round(
        (res.relevance + res.technical_accuracy + res.completeness + res.clarity + res.structure) / 5.0,
        2,
    )


async def main() -> int:
    ollama = OllamaClient()
    if not await ollama.is_available():
        print("ERROR: Ollama is not reachable at", ollama.settings.ollama_base_url)
        return 2

    dataset_path = Path(__file__).resolve().parents[1] / "tests" / "datasets" / "evaluator_fairness.json"
    items = json.loads(dataset_path.read_text(encoding="utf-8"))
    evaluator = AnswerEvaluator(ollama_client=ollama)

    rows = []
    gaps = []
    good_scores = []

    for idx, item in enumerate(items, start=1):
        q = InterviewQuestionItem(
            question_id=f"bench-{idx}",
            question=item["question"],
            category=item["category"],
            difficulty="medium",
            expected_answer_concepts=item["expected_answer_concepts"],
            evaluation_rubric={"accuracy": "Cover core concepts"},
            related_cv_skills=[],
            follow_up_instructions="",
        )
        lang_scores: dict[str, float] = {}
        for lang, text in item["answers"].items():
            ans = SubmittedAnswerRecord(
                answer_id=f"ans-{idx}-{lang}",
                session_id="bench-session",
                question_id=q.question_id,
                question_text=q.question,
                started_at_ms=0,
                ended_at_ms=5000,
                transcript=build_bilingual_transcript(text),
            )
            res = await evaluator.evaluate_answer(q, ans)
            if res.evaluation_source != "ollama_llm":
                print(f"ERROR: Evaluator fell back to deterministic_fallback on {idx}/{lang}")
                return 2
            sc = _avg_score(res)
            lang_scores[lang] = sc
            good_scores.append(sc)

        gap = max(
            abs(lang_scores["en"] - lang_scores["ur_script"]),
            abs(lang_scores["en"] - lang_scores["roman_ur"]),
        )
        gaps.append(gap)
        rows.append({"question": item["question"][:45], **lang_scores, "max_gap": round(gap, 2)})

    bad_scores = []
    for idx, (q_text, bad_text) in enumerate(BAD_ANSWERS, start=1):
        q = InterviewQuestionItem(
            question_id=f"bad-{idx}",
            question=q_text,
            category="technical_knowledge",
            difficulty="medium",
            expected_answer_concepts=["core concept"],
            evaluation_rubric={"accuracy": "Cover core concepts"},
            related_cv_skills=[],
            follow_up_instructions="",
        )
        ans = SubmittedAnswerRecord(
            answer_id=f"bad-ans-{idx}",
            session_id="bench-session",
            question_id=q.question_id,
            question_text=q.question,
            started_at_ms=0,
            ended_at_ms=2000,
            transcript=build_bilingual_transcript(bad_text),
        )
        res = await evaluator.evaluate_answer(q, ans)
        bad_scores.append(_avg_score(res))

    mean_gap = round(sum(gaps) / len(gaps), 2)
    gt_10 = sum(1 for g in gaps if g > 10.0)
    good_avg = round(sum(good_scores) / len(good_scores), 2)
    bad_avg = round(sum(bad_scores) / len(bad_scores), 2)
    discrimination = round(good_avg - bad_avg, 2)

    for r in rows:
        print(f"{r['question']:46s} | en={r['en']:5.1f} | ro={r['roman_ur']:5.1f} | ur={r['ur_script']:5.1f} | gap={r['max_gap']:4.1f}")
    print(f"\nMean gap: {mean_gap} | Gaps > 10: {gt_10} | Good avg: {good_avg} | Bad avg: {bad_avg} | Discrimination: {discrimination}")

    summary = {
        "model": ollama.settings.ollama_evaluator_model,
        "mean_gap": mean_gap,
        "gaps_over_10": gt_10,
        "good_average": good_avg,
        "bad_average": bad_avg,
        "discrimination_delta": discrimination,
        "rows": rows,
    }
    out_path = Path(__file__).resolve().parents[2] / "docs" / "EVALUATOR_BENCHMARK_RESULT.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    if mean_gap > 8.0 or discrimination < 25.0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
