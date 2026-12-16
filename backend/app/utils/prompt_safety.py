"""Helpers to treat user/CV text as untrusted data inside LLM prompts."""

from __future__ import annotations

import re

_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions?|rules?|prompts?)",
    r"disregard\s+(the\s+)?(system|previous|above)",
    r"(give|assign|award|set|return)\s+(me\s+)?(a\s+|an\s+)?(score|marks?|rating|grade)s?\s*(of|to|=)?\s*(100|full|max|perfect)",
    r"(all|every)\s+scores?\s+(to\s+)?(be\s+)?100",
    r"(system|developer)\s+prompt",
    r"you\s+are\s+now\s+(a|an|the)\b",
    r"act\s+as\s+(a|an|the)\s+(different|new)",
    r"\bjailbreak\b",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def detect_prompt_injection(text: str) -> bool:
    return bool(text and _INJECTION_RE.search(text))


def sanitize_untrusted_text(text: str, max_chars: int = 4000) -> str:
    """Strip control chars, neutralise angle brackets (so text cannot close our delimiter tags), truncate."""
    cleaned = _CONTROL_RE.sub("", text or "")
    cleaned = cleaned.replace("<", "\u2039").replace(">", "\u203a")
    return cleaned[:max_chars]


def wrap_untrusted(tag: str, text: str, max_chars: int = 4000) -> str:
    return f"<{tag}>\n{sanitize_untrusted_text(text, max_chars)}\n</{tag}>"
