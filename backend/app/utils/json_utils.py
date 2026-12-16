"""Safe JSON parsing and validation helpers for LLM outputs."""

import json
import re
from typing import TypeVar
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class JSONExtractionError(ValueError):
    """Raised when LLM output cannot be parsed into valid JSON or schema."""


def extract_json_object(raw_text: str) -> dict:
    """Extract a JSON object from raw LLM text, stripping markdown code fences."""
    cleaned = raw_text.strip()
    if not cleaned:
        raise JSONExtractionError("Empty LLM response")

    # Strip ```json ... ``` wrappers if present
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Fallback: locate outermost {...}
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        candidate = cleaned[start : end + 1]
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError as exc:
            raise JSONExtractionError(f"Malformed JSON in LLM output: {exc}") from exc

    raise JSONExtractionError("No JSON object found in LLM output")


def parse_validated_model(raw_text: str, schema: type[T]) -> T:
    """Parse raw text into a JSON dict and validate against a Pydantic schema."""
    data = extract_json_object(raw_text)
    try:
        return schema.model_validate(data)
    except ValidationError as exc:
        raise JSONExtractionError(f"Schema validation failed for {schema.__name__}: {exc}") from exc
