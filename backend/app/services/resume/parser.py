"""Deterministic structured resume parser that never invents missing fields."""

from __future__ import annotations

import re
from app.schemas.cv import (
    EducationEntry,
    ExperienceEntry,
    PDFExtractionResult,
    ProjectEntry,
    StructuredCVData,
    UncertainField,
)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3,4}\)?[\s.-]?)?\d{3,4}[\s.-]?\d{4}")

KNOWN_LANGUAGES = {
    "python", "java", "javascript", "typescript", "dart", "c++", "c#", "c", "go",
    "rust", "kotlin", "swift", "php", "ruby", "sql", "r", "matlab", "bash", "scala",
}

KNOWN_TOOLS = {
    "flutter", "fastapi", "django", "flask", "react", "next.js", "node.js", "express",
    "docker", "kubernetes", "git", "github", "postgresql", "sqlite", "mysql", "mongodb",
    "redis", "tensorflow", "pytorch", "scikit-learn", "opencv", "mediapipe", "ollama",
    "pandas", "numpy", "langchain", "riverpod", "firebase", "linux", "aws", "azure",
    "gcp", "rest api", "graphql", "ci/cd", "jira", "figma",
}

SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "education": ("education", "academic background", "academics", "qualifications"),
    "skills": ("skills", "technical skills", "core competencies", "technologies", "tech stack"),
    "projects": ("projects", "key projects", "academic projects", "personal projects"),
    "experience": ("experience", "work experience", "employment", "professional experience"),
    "internships": ("internships", "internship", "training"),
    "certifications": ("certifications", "certificates", "licenses & certifications", "courses"),
    "achievements": ("achievements", "honors", "awards", "accomplishments"),
}

DEGREE_KEYWORDS = (
    "b.s", "bs ", "b.sc", "bsc", "bachelor", "b.tech", "be ", "m.s", "ms ", "m.sc",
    "msc", "master", "m.tech", "phd", "ph.d", "associate", "diploma", "intermediate", "matric",
)


def _detect_section(line: str) -> str | None:
    normalized = re.sub(r"[:\-–—|_]+", "", line).strip().lower()
    if len(normalized) > 45 or not normalized:
        return None
    for section, aliases in SECTION_ALIASES.items():
        if normalized in aliases:
            return section
    return None


def _extract_name(lines: list[str], email: str | None) -> tuple[str | None, bool]:
    """Heuristically extract candidate name from top lines; flag if uncertain."""
    for line in lines[:6]:
        cleaned = line.strip()
        if not cleaned or "@" in cleaned or "http" in cleaned.lower():
            continue
        if any(char.isdigit() for char in cleaned):
            continue
        if _detect_section(cleaned) is not None:
            continue
        words = cleaned.split()
        if 2 <= len(words) <= 4 and all(re.match(r"^[A-Za-z.\-']+$", w) for w in words):
            return cleaned, False
    # Secondary guess from email local part is NOT trustworthy -> return None and flag
    return None, True


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        detected = _detect_section(line)
        if detected:
            current = detected
            sections.setdefault(current, [])
        else:
            sections.setdefault(current, []).append(line)
    return sections


def _extract_tokens(text: str, vocab: set[str]) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    for item in sorted(vocab):
        # Word-boundary-aware check handling C++, C#, Node.js
        pattern = r"(?<![A-Za-z0-9])" + re.escape(item) + r"(?![A-Za-z0-9])"
        if re.search(pattern, lowered):
            found.append(item.upper() if item in {"sql", "aws", "gcp", "php", "r", "ci/cd"} else item.title() if item not in {"c++", "c#", "next.js", "node.js", "rest api"} else item)
    return found


def _parse_skills_section(lines: list[str]) -> list[str]:
    items: list[str] = []
    for line in lines:
        cleaned = re.sub(r"^[•\-*▪]\s*", "", line)
        # Strip label prefix like "Languages: Python, Dart"
        if ":" in cleaned:
            cleaned = cleaned.split(":", 1)[1]
        for token in re.split(r"[,;|/•]", cleaned):
            t = token.strip()
            if 1 < len(t) <= 40 and t not in items:
                items.append(t)
    return items


def _parse_education(lines: list[str]) -> list[EducationEntry]:
    entries: list[EducationEntry] = []
    for line in lines:
        low = line.lower()
        if any(k in low for k in DEGREE_KEYWORDS):
            year_match = re.search(r"(20\d{2}|19\d{2})(?:\s*[-–]\s*(?:20\d{2}|present))?", line, re.I)
            parts = [p.strip() for p in re.split(r"[|–—,-]", line) if p.strip()]
            degree = parts[0] if parts else line
            institution = parts[1] if len(parts) > 1 and not re.fullmatch(r"\d{4}", parts[1]) else None
            entries.append(
                EducationEntry(
                    degree=degree,
                    institution=institution,
                    year=year_match.group(0) if year_match else None,
                    needs_confirmation=(institution is None),
                )
            )
    if not entries and lines:
        entries.append(EducationEntry(degree=lines[0], needs_confirmation=True))
    return entries


def _parse_projects(lines: list[str], full_text_langs_tools: set[str]) -> list[ProjectEntry]:
    projects: list[ProjectEntry] = []
    current_title: str | None = None
    current_desc: list[str] = []

    def flush() -> None:
        if current_title:
            desc_text = " ".join(current_desc).strip() or None
            techs = [
                t for t in sorted(full_text_langs_tools)
                if re.search(r"(?<![A-Za-z0-9])" + re.escape(t.lower()) + r"(?![A-Za-z0-9])", f"{current_title} {desc_text or ''}".lower())
            ]
            projects.append(
                ProjectEntry(
                    title=current_title,
                    description=desc_text,
                    technologies=techs,
                    needs_confirmation=(desc_text is None),
                )
            )

    for line in lines:
        is_bullet = line.startswith(("•", "-", "*", "▪"))
        cleaned = re.sub(r"^[•\-*▪]\s*", "", line).strip()
        if not is_bullet and len(cleaned.split()) <= 10 and not cleaned.endswith("."):
            flush()
            current_title = cleaned.rstrip(":")
            current_desc = []
        elif current_title is None:
            current_title = cleaned[:80]
        else:
            current_desc.append(cleaned)
    flush()
    return projects


def _parse_experience(lines: list[str], force_internship: bool = False) -> list[ExperienceEntry]:
    entries: list[ExperienceEntry] = []
    current: ExperienceEntry | None = None

    for line in lines:
        is_bullet = line.startswith(("•", "-", "*", "▪"))
        cleaned = re.sub(r"^[•\-*▪]\s*", "", line).strip()
        if not is_bullet:
            if current is not None:
                entries.append(current)
            date_match = re.search(r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)?\s*20\d{2}\s*[-–]\s*(?:Present|Current|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)?\s*20\d{2}))", cleaned, re.I)
            duration = date_match.group(0).strip() if date_match else None
            header = cleaned.replace(duration, "").strip(" ,|-–()[]") if duration else cleaned
            header = re.sub(r"\(\s*\)|\[\s*\]", "", header).strip(" ,|-–")
            parts = [p.strip() for p in re.split(r"\s+at\s+|\s*[|@–—]\s*", header, maxsplit=1) if p.strip()]
            role = parts[0] if parts else header
            company = parts[1] if len(parts) > 1 else None
            is_intern = force_internship or ("intern" in role.lower())
            current = ExperienceEntry(
                role=role,
                company=company,
                duration=duration,
                highlights=[],
                is_internship=is_intern,
                needs_confirmation=(company is None),
            )
        else:
            if current is None:
                current = ExperienceEntry(role="Experience Item", highlights=[cleaned], is_internship=force_internship, needs_confirmation=True)
            else:
                current.highlights.append(cleaned)
    if current is not None:
        entries.append(current)
    return entries


def parse_resume_text(extraction: PDFExtractionResult) -> StructuredCVData:
    """Parse extracted CV text into validated StructuredCVData without inventing missing values."""
    text = extraction.full_text
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    sections = _split_sections(lines)

    email_match = EMAIL_RE.search(text)
    email = email_match.group(0) if email_match else None
    phone_match = PHONE_RE.search(text)
    phone = phone_match.group(0).strip() if phone_match else None

    name, name_uncertain = _extract_name(lines, email)

    langs = _extract_tokens(text, KNOWN_LANGUAGES)
    tools = _extract_tokens(text, KNOWN_TOOLS)
    section_skills = _parse_skills_section(sections.get("skills", []))
    merged_skills = list(dict.fromkeys([*section_skills, *langs, *tools]))

    education = _parse_education(sections.get("education", []))
    vocab_union = set(langs) | set(tools)
    projects = _parse_projects(sections.get("projects", []), vocab_union)

    exp_all = _parse_experience(sections.get("experience", []), force_internship=False)
    explicit_interns = _parse_experience(sections.get("internships", []), force_internship=True)
    internships = [*[e for e in exp_all if e.is_internship], *explicit_interns]
    experience = [e for e in exp_all if not e.is_internship]

    certifications = [re.sub(r"^[•\-*▪]\s*", "", ln) for ln in sections.get("certifications", [])]
    achievements = [re.sub(r"^[•\-*▪]\s*", "", ln) for ln in sections.get("achievements", [])]

    uncertain: list[UncertainField] = []
    if name_uncertain or name is None:
        uncertain.append(UncertainField(field_name="name", reason="Candidate name could not be confidently identified.", extracted_value=name))
    if email is None:
        uncertain.append(UncertainField(field_name="email", reason="No email address detected in resume text."))
    if not education:
        uncertain.append(UncertainField(field_name="education", reason="No education section or degree detected."))
    if not merged_skills:
        uncertain.append(UncertainField(field_name="skills", reason="No skills detected; please confirm technical skills."))
    if extraction.average_ocr_confidence is not None and extraction.average_ocr_confidence < 0.70:
        uncertain.append(
            UncertainField(
                field_name="ocr_quality",
                reason=f"Average OCR confidence was low ({extraction.average_ocr_confidence:.2f}); verify parsed text.",
            )
        )

    method = "ocr" if extraction.used_ocr and all(p.method != "digital_text" for p in extraction.pages) else ("hybrid" if extraction.used_ocr else "digital_text")

    return StructuredCVData(
        name=name,
        email=email,
        phone=phone,
        education=education,
        skills=merged_skills,
        programming_languages=langs,
        tools=tools,
        projects=projects,
        experience=experience,
        internships=internships,
        certifications=certifications,
        achievements=achievements,
        uncertain_fields=uncertain,
        extraction_method=method,
        ocr_confidence=extraction.average_ocr_confidence,
        requires_user_confirmation=True,
    )
