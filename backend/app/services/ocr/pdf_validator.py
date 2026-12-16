"""PDF validation utilities for uploaded resumes."""

from io import BytesIO
from pathlib import Path
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.schemas.cv import CVValidationResult


class CVValidationError(ValueError):
    """Raised when an uploaded CV fails validation."""


def validate_pdf_bytes(
    data: bytes,
    filename: str,
    max_size_mb: int = 15,
    max_pages: int = 15,
) -> CVValidationResult:
    """Validate uploaded PDF bytes for type, size, page count, and integrity."""
    warnings: list[str] = []
    if not filename or not filename.lower().endswith(".pdf"):
        raise CVValidationError("Only PDF (.pdf) resume files are supported.")

    size_bytes = len(data)
    if size_bytes == 0:
        raise CVValidationError("Uploaded PDF file is empty.")

    max_bytes = max_size_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise CVValidationError(
            f"PDF exceeds maximum allowed size of {max_size_mb} MB ({size_bytes} bytes)."
        )

    # Check PDF magic header (allow minor leading whitespace/BOM before %PDF-)
    if b"%PDF-" not in data[:1024]:
        raise CVValidationError("Invalid file signature: file is not a valid PDF.")

    try:
        reader = PdfReader(BytesIO(data), strict=False)
    except (PdfReadError, Exception) as exc:
        raise CVValidationError(f"Corrupted or unreadable PDF file: {exc}") from exc

    is_encrypted = bool(reader.is_encrypted)
    if is_encrypted:
        try:
            decrypt_status = reader.decrypt("")
            if decrypt_status == 0:
                raise CVValidationError("Encrypted PDF requires a password and cannot be processed.")
            warnings.append("PDF had empty-password encryption and was decrypted.")
        except CVValidationError:
            raise
        except Exception as exc:
            raise CVValidationError(f"Encrypted PDF cannot be unlocked: {exc}") from exc

    try:
        page_count = len(reader.pages)
    except Exception as exc:
        raise CVValidationError(f"Corrupted PDF page tree: {exc}") from exc

    if page_count < 1:
        raise CVValidationError("PDF contains zero pages.")
    if page_count > max_pages:
        raise CVValidationError(
            f"PDF has {page_count} pages, exceeding the maximum limit of {max_pages} pages."
        )

    return CVValidationResult(
        valid=True,
        filename=Path(filename).name,
        file_size_bytes=size_bytes,
        page_count=page_count,
        is_encrypted=is_encrypted,
        warnings=warnings,
    )
