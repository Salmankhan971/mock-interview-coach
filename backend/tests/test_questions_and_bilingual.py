"""Independent tests for Phase C Question Generator and Section 8 Bilingual Engine."""

import asyncio
import pytest

from app.schemas.cv import EducationEntry, ExperienceEntry, ProjectEntry, StructuredCVData
from app.schemas.questions import FollowUpRequest, QuestionGenerationRequest
from app.services.questions.generator import QuestionGenerator
from app.services.speech.bilingual import (
    build_bilingual_transcript,
    build_interviewer_reply,
    detect_segment_language,
)


class _OfflineOllama:
    async def generate_json(self, *args, **kwargs):
        from app.services.llm.ollama_client import OllamaUnavailableError
        raise OllamaUnavailableError("offline")


def _sample_cv() -> StructuredCVData:
    return StructuredCVData(
        name="Ali Raza",
        email="ali@example.com",
        education=[EducationEntry(degree="BS Computer Science", institution="FAST NUCES")],
        programming_languages=["Python", "Dart", "SQL"],
        tools=["Flutter", "FastAPI", "Docker"],
        skills=["Python", "Dart", "SQL", "Flutter", "FastAPI", "Docker", "Machine Learning"],
        projects=[ProjectEntry(title="Urdu Interview Coach", description="Flutter + FastAPI app", technologies=["Flutter", "FastAPI"])],
        internships=[ExperienceEntry(role="ML Intern", company="AI Lab", is_internship=True)],
    )


def test_question_plan_grounded_in_cv_and_no_duplicates():
    gen = QuestionGenerator(ollama_client=_OfflineOllama())  # type: ignore[arg-type]
    req = QuestionGenerationRequest(
        cv_data=_sample_cv(),
        job_role="Flutter & Backend Developer",
        experience_level="entry",
        interview_type="mixed",
        duration_minutes=18,
        difficulty="adaptive",
        language_preference="bilingual",
    )
    plan = asyncio.run(gen.generate_plan(req))
    assert plan.target_question_count == 6
    assert len(plan.questions) == 6
    assert plan.generation_source == "deterministic_fallback"

    # No duplicate question text
    normalized_qs = {" ".join(q.question.lower().split()) for q in plan.questions}
    assert len(normalized_qs) == len(plan.questions)

    # Every question has required metadata and CV grounding on technical items
    for q in plan.questions:
        assert q.question_id
        assert q.expected_answer_concepts
        assert q.evaluation_rubric
        assert q.follow_up_instructions
        assert q.question_ur is not None

    combined_text = " ".join(q.question for q in plan.questions)
    assert "Urdu Interview Coach" in combined_text or "Python" in combined_text or "Flutter" in combined_text


def test_followup_question_adapts_to_bilingual_candidate():
    gen = QuestionGenerator(ollama_client=_OfflineOllama())  # type: ignore[arg-type]
    plan = asyncio.run(
        gen.generate_plan(
            QuestionGenerationRequest(cv_data=_sample_cv(), duration_minutes=9, language_preference="bilingual")
        )
    )
    fu = asyncio.run(
        gen.generate_followup(
            FollowUpRequest(
                previous_question=plan.questions[0],
                candidate_answer="Mera naam Ali hai",
                detected_language="roman_ur",
                language_preference="bilingual",
                missing_concepts=["role motivation"],
            )
        )
    )
    assert fu.should_ask_followup is True
    assert fu.language_used == "bilingual"
    assert "role motivation" in (fu.followup_question or "")


def test_bilingual_four_mandatory_examples_and_segment_detection():
    # Example 1: Pure English
    ex1 = "My name is Ali and I am studying Computer Science."
    assert detect_segment_language(ex1) == "en"

    # Example 2: Roman Urdu + English academic term
    ex2 = "Mera naam Ali hai aur main Computer Science ka student hoon."
    assert detect_segment_language(ex2) in ("roman_ur", "mixed")

    # Example 3: Mixed Urdu-English with Flutter technical term
    ex3 = "Flutter aik framework hai jo cross-platform mobile apps banane ke liye use hota hai."
    assert detect_segment_language(ex3) == "mixed"

    # Example 4: Mixed Machine Learning Roman Urdu
    ex4 = "Machine Learning mein hum data se patterns learn karte hain."
    assert detect_segment_language(ex4) == "mixed"

    # Example 5: Urdu Perso-Arabic script + English tech term
    ex5 = "میں Python اور Machine Learning پر کام کر رہا ہوں"
    assert detect_segment_language(ex5) == "mixed"


def test_bilingual_transcript_preserves_original_and_flags_low_confidence():
    raw_text = "My name is Ali. flutter aik framework hai aur API banane ke liye use hota hai."
    bt = build_bilingual_transcript(
        raw_text,
        raw_segments=[
            {"text": "My name is Ali.", "start_ms": 0, "end_ms": 1800, "confidence": 0.94},
            {"text": "flutter aik framework hai aur API banane ke liye use hota hai.", "start_ms": 1900, "end_ms": 5400, "confidence": 0.55},
        ],
    )
    # Original transcript must NEVER be overwritten
    assert bt.original_transcript == raw_text
    # Normalized preserves canonical technical terms
    assert "Flutter" in bt.normalized_transcript
    assert "API" in bt.normalized_transcript
    assert "Flutter" in bt.preserved_technical_terms
    assert "API" in bt.preserved_technical_terms
    # Segment-level detection does not collapse whole answer into English from sentence 1
    assert bt.language_segments[0].detected_language == "en"
    assert bt.language_segments[1].detected_language == "mixed"
    assert bt.is_code_switched is True
    assert bt.flagged_for_review is True
    assert bt.language_segments[1].needs_review is True


def test_bilingual_interviewer_reply_switching():
    reply = build_interviewer_reply(
        acknowledgment_en="Great!",
        next_question_en="Can you tell me about your final year project?",
        next_question_ur="Aap apne final year project ke baare mein bata sakte hain?",
        candidate_last_lang="roman_ur",
        mode="bilingual",
    )
    assert "final year project" in reply
    assert "bata sakte hain" in reply


@pytest.mark.parametrize(
    "text",
    [
        "I worked in the team on a REST API project.",
        "I built the model in Python and the results were good.",
        "The main idea is to reduce latency in the pipeline.",
    ],
)
def test_pure_english_is_en(text):
    assert detect_segment_language(text) == "en"


def test_roman_urdu():
    assert detect_segment_language("Mera naam Ali hai") == "roman_ur"


def test_mixed_roman_urdu_english():
    assert detect_segment_language("Main ne Python mein ek REST API project banaya tha") == "mixed"


def test_urdu_script():
    assert detect_segment_language("میرا نام علی ہے") == "ur_script"


def test_urdu_script_with_english_terms_is_mixed():
    assert detect_segment_language("میں نے Python میں پروجیکٹ بنایا") == "mixed"
