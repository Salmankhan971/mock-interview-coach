"""Bilingual interview report exporter supporting JSON, DOCX, and RTL-aware ReportLab PDF."""

from __future__ import annotations

from pathlib import Path
import re
import arabic_reshaper
from bidi.algorithm import get_display
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.schemas.report import InterviewReportPayload

URDU_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")

CANDIDATE_UNICODE_FONTS = [
    Path("C:/Windows/Fonts/arial.ttf"),
    Path("C:/Windows/Fonts/tahoma.ttf"),
    Path("C:/Windows/Fonts/times.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
]


def shape_rtl_text(text: str) -> str:
    """Reshape and apply Unicode BiDi ordering when text contains Urdu/Arabic script."""
    if not text or not URDU_CHAR_RE.search(text):
        return text
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


def _register_unicode_font() -> str:
    """Register an available Unicode TTF font supporting Urdu/Arabic script if present."""
    font_name = "CoachUnicode"
    if font_name in pdfmetrics.getRegisteredFontNames():
        return font_name
    for font_path in CANDIDATE_UNICODE_FONTS:
        if font_path.exists():
            try:
                pdfmetrics.registerFont(TTFont(font_name, str(font_path)))
                return font_name
            except Exception:
                continue
    return "Helvetica"


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


FALLBACK_TRANSPARENCY_NOTE = (
    "Some answers were scored with a simple rule-based check because the local AI model was unavailable. "
    "Treat these scores as rough guidance."
)


def _with_transparency_note(report: InterviewReportPayload) -> InterviewReportPayload:
    if report.evaluation_transparency_note is not None:
        return report
    if any(
        (qr.evaluation_source == "deterministic_fallback" or qr.evaluation.evaluation_source == "deterministic_fallback")
        for qr in report.question_reports
    ):
        return report.model_copy(update={"evaluation_transparency_note": FALLBACK_TRANSPARENCY_NOTE})
    return report


class ReportGenerator:
    """Generates JSON, DOCX, and RTL-compatible PDF reports for a completed interview."""

    def export_json(self, report: InterviewReportPayload, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        enriched = _with_transparency_note(report)
        output_path.write_text(enriched.model_dump_json(indent=2), encoding="utf-8")
        return output_path

    def export_docx(self, report: InterviewReportPayload, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        doc = Document()
        doc.add_heading("Mock Interview Coach — Performance Report", level=0)
        doc.add_paragraph(
            f"Candidate: {report.candidate_name or 'Candidate'} | Role: {report.job_role} | "
            f"Type: {report.interview_type} | Mode: {report.report_language}"
        )

        report = _with_transparency_note(report)
        sc = report.final_scores
        doc.add_heading("Overall Coaching Summary", level=1)
        if report.evaluation_transparency_note:
            doc.add_paragraph(f"Note: {report.evaluation_transparency_note}")
        comm_str = (
            f"{sc.communication_delivery_score}/100"
            if sc.communication_delivery_score is not None
            else "Not Assessed"
        )
        doc.add_paragraph(
            f"Overall Coaching Score: {sc.overall_coaching_score}/100\n"
            f"Answer Quality: {sc.answer_quality_score}/100\n"
            f"Technical Knowledge: {sc.technical_knowledge_score}/100\n"
            f"Communication Delivery: {comm_str}\n"
            f"Visual Presentation: "
            + (
                f"{sc.visual_presentation_score}/100"
                if sc.visual_presentation_score is not None
                else "Not Assessed"
            )
        )
        doc.add_paragraph(sc.coaching_disclaimer)
        doc.add_paragraph(report.presentation_delivery.disclaimer)

        doc.add_heading("Question-by-Question Analysis", level=1)
        for idx, qr in enumerate(report.question_reports, start=1):
            doc.add_heading(f"Q{idx}: {qr.question_text}", level=2)
            src_label = "AI model" if qr.evaluation_source == "ollama_llm" else "Basic check"
            doc.add_paragraph(f"Score: {qr.answer_score}/100 | Language: {qr.language_detected} | Source: {src_label}")
            doc.add_paragraph(f"Original Answer: {qr.original_spoken_answer or '(Skipped)'}")
            if qr.english_translation:
                doc.add_paragraph(f"English Translation: {qr.english_translation}")
            if qr.evaluation.strengths:
                doc.add_paragraph("Strengths: " + "; ".join(qr.evaluation.strengths))
            if qr.evaluation.weaknesses:
                doc.add_paragraph("Weaknesses: " + "; ".join(qr.evaluation.weaknesses))
            if qr.evaluation.suggestions:
                doc.add_paragraph("Suggestions: " + "; ".join(qr.evaluation.suggestions))

        doc.add_heading("Personalized 7-Day Improvement Plan", level=1)
        for day in report.improvement_plan.days:
            doc.add_heading(f"Day {day.day}: {day.task_title}", level=2)
            doc.add_paragraph(f"Focus: {day.focus_area} | Evidence: {day.evidence_basis}")
            for step in day.action_steps:
                doc.add_paragraph(f"- {step}")

        doc.save(str(output_path))
        return output_path

    def export_pdf(self, report: InterviewReportPayload, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        font_name = _register_unicode_font()
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            "CoachTitle", parent=styles["Title"], fontName=font_name, fontSize=18, leading=22
        )
        h2_style = ParagraphStyle(
            "CoachH2", parent=styles["Heading2"], fontName=font_name, fontSize=13, leading=16
        )
        body_style = ParagraphStyle(
            "CoachBody", parent=styles["Normal"], fontName=font_name, fontSize=10, leading=14
        )
        rtl_style = ParagraphStyle(
            "CoachRTL", parent=body_style, alignment=2  # Right-aligned for Urdu RTL
        )

        story = [
            Paragraph("Mock Interview Coach - Performance Report", title_style),
            Spacer(1, 8),
            Paragraph(
                _xml_escape(
                    f"Candidate: {report.candidate_name or 'Candidate'} | Role: {report.job_role} | "
                    f"Type: {report.interview_type} | Session: {report.session_id}"
                ),
                body_style,
            ),
            Spacer(1, 10),
        ]

        report = _with_transparency_note(report)
        sc = report.final_scores
        comm_str = (
            f"{sc.communication_delivery_score}/100"
            if sc.communication_delivery_score is not None
            else "Not Assessed"
        )
        vis_str = (
            f"{sc.visual_presentation_score}/100"
            if sc.visual_presentation_score is not None
            else "Not Assessed"
        )
        story.append(Paragraph("Score Breakdown", h2_style))
        story.append(
            Paragraph(
                _xml_escape(
                    f"Overall Coaching Score: {sc.overall_coaching_score}/100 | "
                    f"Answer Quality: {sc.answer_quality_score}/100 | "
                    f"Technical Knowledge: {sc.technical_knowledge_score}/100 | "
                    f"Communication: {comm_str} | "
                    f"Visual Presentation: {vis_str}"
                ),
                body_style,
            )
        )
        if report.evaluation_transparency_note:
            story.append(Paragraph(_xml_escape(report.evaluation_transparency_note), body_style))
        if sc.missing_data_explanation:
            story.append(Paragraph(_xml_escape(sc.missing_data_explanation), body_style))
        story.append(Paragraph(_xml_escape(sc.coaching_disclaimer), body_style))
        story.append(Spacer(1, 10))

        story.append(Paragraph("Question-by-Question Analysis", h2_style))
        for idx, qr in enumerate(report.question_reports, start=1):
            src_label = "AI model" if qr.evaluation_source == "ollama_llm" else "Basic check"
            q_line = f"Q{idx} ({qr.answer_score}/100, {qr.language_detected}, {src_label}): {qr.question_text}"
            story.append(Paragraph(_xml_escape(shape_rtl_text(q_line)), rtl_style if URDU_CHAR_RE.search(q_line) else body_style))

            ans_text = qr.original_spoken_answer or "(Skipped)"
            is_rtl = bool(URDU_CHAR_RE.search(ans_text))
            shaped_ans = shape_rtl_text(ans_text)
            story.append(
                Paragraph(
                    _xml_escape(shaped_ans if is_rtl else f"Answer: {shaped_ans}"),
                    rtl_style if is_rtl else body_style,
                )
            )
            if qr.evaluation.suggestions:
                story.append(
                    Paragraph(
                        _xml_escape("Suggestions: " + "; ".join(qr.evaluation.suggestions)),
                        body_style,
                    )
                )
            story.append(Spacer(1, 6))

        story.append(Paragraph("7-Day Personalized Improvement Plan", h2_style))
        for day in report.improvement_plan.days:
            story.append(
                Paragraph(
                    _xml_escape(f"Day {day.day} - {day.task_title} ({day.evidence_basis})"),
                    body_style,
                )
            )

        doc = SimpleDocTemplate(str(output_path), pagesize=A4)
        doc.build(story)
        return output_path
