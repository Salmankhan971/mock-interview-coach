"""Hybrid PDF text extractor: pypdf digital extraction first, pypdfium2 + OCR fallback per page."""

from __future__ import annotations

from io import BytesIO
import numpy as np
from pypdf import PdfReader
import pypdfium2 as pdfium

from app.schemas.cv import PageExtractionResult, PDFExtractionResult
from app.services.ocr.ocr_engine import LocalOCREngine, OCREngineProtocol


def _is_usable_digital_text(text: str, min_chars: int = 40) -> bool:
    """Determine if a page's digital text layer contains meaningful readable content."""
    stripped = "".join(ch for ch in text if not ch.isspace())
    if len(stripped) < min_chars:
        return False
    alnum = sum(1 for ch in stripped if ch.isalnum())
    return (alnum / max(len(stripped), 1)) >= 0.45


class PDFTextExtractor:
    """Extracts text from digital and scanned multi-page PDFs without AGPL dependencies."""

    def __init__(self, ocr_engine: OCREngineProtocol | None = None, render_scale: float = 2.0) -> None:
        self.ocr_engine = ocr_engine or LocalOCREngine()
        self.render_scale = render_scale

    def extract(self, pdf_bytes: bytes) -> PDFExtractionResult:
        reader = PdfReader(BytesIO(pdf_bytes), strict=False)
        if reader.is_encrypted:
            reader.decrypt("")

        page_count = len(reader.pages)
        pages_out: list[PageExtractionResult] = []
        used_ocr = False
        ocr_confidences: list[float] = []
        warnings: list[str] = []

        pdf_doc: pdfium.PdfDocument | None = None
        try:
            for idx, page in enumerate(reader.pages):
                page_num = idx + 1
                digital_text = (page.extract_text() or "").strip()
                if _is_usable_digital_text(digital_text):
                    pages_out.append(
                        PageExtractionResult(
                            page_number=page_num,
                            text=digital_text,
                            method="digital_text",
                            char_count=len(digital_text),
                            ocr_confidence=None,
                        )
                    )
                    continue

                # Lazy-open pdfium document only when OCR fallback is actually needed
                if pdf_doc is None:
                    pdf_doc = pdfium.PdfDocument(pdf_bytes)

                bitmap = pdf_doc[idx].render(scale=self.render_scale)
                pil_img = bitmap.to_pil().convert("RGB")
                # Convert RGB PIL image to BGR ndarray for OpenCV/RapidOCR
                bgr_img = np.array(pil_img)[:, :, ::-1].copy()

                ocr_text, conf, engine_name = self.ocr_engine.recognize(bgr_img)
                used_ocr = True
                if conf is not None:
                    ocr_confidences.append(conf)
                    if conf < 0.65:
                        warnings.append(
                            f"Page {page_num} had low OCR confidence ({conf:.2f}); review extracted fields."
                        )

                method = engine_name if ocr_text.strip() else "empty"
                pages_out.append(
                    PageExtractionResult(
                        page_number=page_num,
                        text=ocr_text.strip(),
                        method=method,  # type: ignore[arg-type]
                        char_count=len(ocr_text.strip()),
                        ocr_confidence=conf,
                    )
                )
        finally:
            if pdf_doc is not None:
                pdf_doc.close()

        full_text = "\n\n".join(p.text for p in pages_out if p.text).strip()
        if not full_text:
            warnings.append("No readable text could be extracted from the PDF.")

        avg_conf = (
            round(sum(ocr_confidences) / len(ocr_confidences), 4)
            if ocr_confidences
            else None
        )

        return PDFExtractionResult(
            page_count=page_count,
            full_text=full_text,
            pages=pages_out,
            used_ocr=used_ocr,
            average_ocr_confidence=avg_conf,
            warnings=warnings,
        )
