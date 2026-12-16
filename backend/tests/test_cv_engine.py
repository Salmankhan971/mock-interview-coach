"""Independent Phase B tests for CV validation, digital/OCR extraction, parsing, and CV analysis."""

from io import BytesIO
import asyncio
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.schemas.cv import CVAnalysisLLMOutput, StructuredCVData
from app.services.ocr.pdf_extractor import PDFTextExtractor
from app.services.ocr.pdf_validator import CVValidationError, validate_pdf_bytes
from app.services.resume.analyzer import CVAnalyzer
from app.services.resume.parser import parse_resume_text


def _make_digital_pdf(pages_lines: list[list[str]]) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    for page_lines in pages_lines:
        y = 750
        for line in page_lines:
            c.drawString(50, y, line)
            y -= 18
        c.showPage()
    c.save()
    return buf.getvalue()


def _make_scanned_pdf(lines: list[str], poor_quality: bool = False) -> bytes:
    """Render resume text purely as raster image inside a PDF (no digital text layer)."""
    img = Image.new("RGB", (1240, 1754), color=(245, 245, 245) if poor_quality else (255, 255, 255))
    draw = ImageDraw.Draw(img)
    y = 80
    for line in lines:
        fill = (85, 85, 85) if poor_quality else (0, 0, 0)
        draw.text((80, y), line, fill=fill)
        y += 42

    if poor_quality:
        # Simulate slight blur + scan noise
        img = img.filter(ImageFilter.GaussianBlur(radius=0.6))
        arr = np.array(img, dtype=np.int16)
        rng = np.random.default_rng(42)
        noise = rng.integers(-12, 13, size=arr.shape)
        arr = np.clip(arr + noise, 0, 255).astype(np.uint8)
        img = Image.fromarray(arr)

    buf = BytesIO()
    img.save(buf, format="PDF")
    return buf.getvalue()


def test_pdf_validation_rejects_bad_inputs():
    with pytest.raises(CVValidationError, match="PDF"):
        validate_pdf_bytes(b"hello", "resume.docx")

    with pytest.raises(CVValidationError, match="empty"):
        validate_pdf_bytes(b"", "resume.pdf")

    with pytest.raises(CVValidationError, match="signature"):
        validate_pdf_bytes(b"not-a-pdf-content", "resume.pdf")

    with pytest.raises(CVValidationError, match="Corrupted"):
        validate_pdf_bytes(b"%PDF-1.4\ncorrupted-garbage-bytes", "broken.pdf")

    big_pdf = _make_digital_pdf([["Page " + str(i)] for i in range(18)])
    with pytest.raises(CVValidationError, match="exceeding"):
        validate_pdf_bytes(big_pdf, "long.pdf", max_pages=15)


def test_digital_multipage_pdf_extraction_and_parsing():
    pdf_bytes = _make_digital_pdf([
        [
            "Ali Raza",
            "ali.raza@example.com | +92-300-1234567",
            "Education",
            "BS Computer Science, FAST NUCES, 2020 - 2024",
            "Skills",
            "Languages: Python, Dart, SQL",
            "Tools: Flutter, FastAPI, Docker, PostgreSQL",
        ],
        [
            "Projects",
            "Mock Interview Coach",
            "- Built a Flutter mobile app with FastAPI and SQLite backend.",
            "Experience",
            "Software Engineering Intern at TechLabs, Jun 2023 - Aug 2023",
            "- Developed REST APIs and unit tests in Python.",
            "Certifications",
            "- AWS Cloud Practitioner",
        ],
    ])

    val = validate_pdf_bytes(pdf_bytes, "ali_cv.pdf")
    assert val.valid is True
    assert val.page_count == 2

    extractor = PDFTextExtractor()
    extracted = extractor.extract(pdf_bytes)
    assert extracted.page_count == 2
    assert extracted.used_ocr is False
    assert all(p.method == "digital_text" for p in extracted.pages)

    parsed = parse_resume_text(extracted)
    assert parsed.name == "Ali Raza"
    assert parsed.email == "ali.raza@example.com"
    assert "Python" in parsed.programming_languages
    assert "Dart" in parsed.programming_languages
    assert "Flutter" in parsed.tools
    assert "Fastapi" in parsed.tools
    assert len(parsed.education) == 1
    assert len(parsed.projects) >= 1
    assert len(parsed.internships) == 1
    assert "AWS Cloud Practitioner" in parsed.certifications


def test_scanned_pdf_triggers_ocr_fallback():
    scanned_bytes = _make_scanned_pdf([
        "Sara Khan",
        "sara.khan@example.com",
        "Education",
        "BS Software Engineering, NUST, 2021 - 2025",
        "Skills",
        "Python, Flutter, Machine Learning, SQL",
    ], poor_quality=False)

    extractor = PDFTextExtractor()
    extracted = extractor.extract(scanned_bytes)
    assert extracted.used_ocr is True
    assert extracted.pages[0].method == "ocr_rapidocr"
    assert "Sara" in extracted.full_text or "sara" in extracted.full_text.lower()
    assert "Python" in extracted.full_text

    parsed = parse_resume_text(extracted)
    assert parsed.email == "sara.khan@example.com"
    assert "Python" in parsed.programming_languages


def test_poor_quality_scan_still_processes_and_preserves_uncertainty():
    noisy_bytes = _make_scanned_pdf([
        "Unknown Header 12345",
        "Skills: Python, SQL",
    ], poor_quality=True)

    extractor = PDFTextExtractor()
    extracted = extractor.extract(noisy_bytes)
    assert extracted.used_ocr is True

    parsed = parse_resume_text(extracted)
    # Must NEVER invent missing name, email, or education
    assert parsed.email is None
    assert parsed.education == []
    uncertain_names = {u.field_name for u in parsed.uncertain_fields}
    assert "email" in uncertain_names
    assert "education" in uncertain_names
    assert parsed.requires_user_confirmation is True


class _FakeOfflineOllama:
    async def generate_json(self, *args, **kwargs):
        from app.services.llm.ollama_client import OllamaUnavailableError
        raise OllamaUnavailableError("Ollama offline in test")


class _FakeWorkingOllama:
    class settings:
        ollama_question_model = "qwen2.5:3b-instruct"

    async def generate_json(self, *args, **kwargs):
        return CVAnalysisLLMOutput(
            candidate_profile="CS graduate with Python, Flutter, and FastAPI project experience.",
            technical_skill_list=["Python", "Flutter", "FastAPI"],
            project_summary=["Mock Interview Coach using Flutter and FastAPI"],
            experience_level_estimate="entry",
            potential_interview_topics=["FastAPI REST architecture", "Flutter state management"],
            verification_questions=["How did you structure state management in Flutter?"],
        )


def test_cv_analyzer_ollama_and_offline_fallback():
    sample_cv = StructuredCVData(
        name="Ali Raza",
        email="ali@example.com",
        programming_languages=["Python", "Dart"],
        tools=["Flutter", "FastAPI"],
        skills=["Python", "Dart", "Flutter", "FastAPI"],
    )

    offline_analyzer = CVAnalyzer(ollama_client=_FakeOfflineOllama())  # type: ignore[arg-type]
    offline_res = asyncio.run(offline_analyzer.analyze(sample_cv))
    assert offline_res.analysis_source == "deterministic_fallback"
    assert offline_res.ollama_available is False
    assert len(offline_res.technical_skill_list) > 0

    online_analyzer = CVAnalyzer(ollama_client=_FakeWorkingOllama())  # type: ignore[arg-type]
    online_res = asyncio.run(online_analyzer.analyze(sample_cv))
    assert online_res.analysis_source == "ollama_llm"
    assert online_res.ollama_available is True
    assert online_res.experience_level_estimate == "entry"


def test_alternative_layout_resume_parsing():
    """Verify different layout ordering (Certifications/Experience before Skills/Education)."""
    alt_pdf = _make_digital_pdf([
        [
            "Ayesha Siddiqui",
            "ayesha.dev@example.com",
            "Professional Experience",
            "Backend Developer | DataCore (Jan 2023 - Present)",
            "- Built FastAPI microservices with PostgreSQL and Docker.",
            "Projects",
            "Urdu Voice Assistant",
            "- Integrated faster-whisper and Python audio pipelines.",
            "Core Competencies",
            "Python | FastAPI | PostgreSQL | Docker | Git",
            "Academic Background",
            "M.Sc Computer Science - Punjab University - 2022",
        ]
    ])
    extracted = PDFTextExtractor().extract(alt_pdf)
    parsed = parse_resume_text(extracted)
    assert parsed.name == "Ayesha Siddiqui"
    assert parsed.email == "ayesha.dev@example.com"
    assert len(parsed.experience) == 1
    assert parsed.experience[0].company == "DataCore"
    assert len(parsed.projects) >= 1
    assert "Python" in parsed.programming_languages
    assert "Docker" in parsed.tools
    assert len(parsed.education) == 1
