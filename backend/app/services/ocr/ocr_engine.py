"""Image OCR engine wrapper using RapidOCR (Apache-2.0) with optional Tesseract fallback."""

from __future__ import annotations

import logging
from typing import Protocol
import cv2
import numpy as np

logger = logging.getLogger(__name__)


class OCREngineProtocol(Protocol):
    """Protocol for dependency-injectable OCR engines."""

    def recognize(self, image: np.ndarray) -> tuple[str, float | None, str]:
        """Return (text, avg_confidence, engine_name)."""


def preprocess_for_ocr(image: np.ndarray) -> np.ndarray:
    """Normalize image contrast and resolution for better OCR on low-quality scans."""
    if image.ndim == 2:
        gray = image
    else:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Upscale small/low-DPI images while preserving aspect ratio
    height, width = gray.shape[:2]
    if width < 1200:
        scale = min(2.5, 1400.0 / max(width, 1))
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    # Light denoising + CLAHE local contrast enhancement for faint/uneven scans
    denoised = cv2.fastNlMeansDenoising(gray, h=7)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)
    return cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)


class LocalOCREngine:
    """Lazy-loading local OCR engine preferring RapidOCR, with optional Tesseract fallback."""

    def __init__(self, use_preprocessing: bool = True) -> None:
        self.use_preprocessing = use_preprocessing
        self._rapid_ocr = None
        self._rapid_init_failed = False

    def _get_rapid_ocr(self):
        if self._rapid_ocr is None and not self._rapid_init_failed:
            try:
                from rapidocr_onnxruntime import RapidOCR

                self._rapid_ocr = RapidOCR()
            except Exception as exc:
                logger.warning("RapidOCR unavailable: %s", exc)
                self._rapid_init_failed = True
        return self._rapid_ocr

    def recognize(self, image: np.ndarray) -> tuple[str, float | None, str]:
        """Extract text from an RGB/BGR numpy image array."""
        prepared = preprocess_for_ocr(image) if self.use_preprocessing else image

        rapid = self._get_rapid_ocr()
        if rapid is not None:
            result, _ = rapid(prepared)
            if not result:
                return "", 0.0, "ocr_rapidocr"
            lines: list[str] = []
            confidences: list[float] = []
            # Sort roughly top-to-bottom, left-to-right for reading order
            sorted_items = sorted(
                result,
                key=lambda item: (round(item[0][0][1] / 12) * 12, item[0][0][0]),
            )
            for item in sorted_items:
                text = str(item[1]).strip()
                conf = float(item[2])
                if text:
                    lines.append(text)
                    confidences.append(max(0.0, min(1.0, conf)))
            avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
            return "\n".join(lines), round(avg_conf, 4), "ocr_rapidocr"

        # Secondary optional fallback: pytesseract (only if system tesseract binary is installed)
        try:
            import pytesseract

            text = pytesseract.image_to_string(prepared).strip()
            return text, None, "ocr_tesseract"
        except Exception as exc:
            raise RuntimeError(
                "No local OCR engine available (RapidOCR failed and Tesseract not installed)."
            ) from exc
