"""CV Analyzer using local Ollama LLM with honest deterministic fallback when offline."""

from __future__ import annotations

from app.schemas.cv import CVAnalysisLLMOutput, CVAnalysisResult, StructuredCVData
from app.services.llm.ollama_client import OllamaClient, OllamaUnavailableError
from app.utils.json_utils import JSONExtractionError

CV_ANALYZER_SYSTEM_PROMPT = """You are a strict technical recruiter AI analyzing a structured CV.
RULES:
1. Only cite skills, projects, degrees, and experience explicitly present in the provided JSON.
2. NEVER invent companies, degrees, metrics, or skills not present in the CV.
3. Return ONLY valid JSON with keys:
   - candidate_profile (string)
   - technical_skill_list (list of strings)
   - project_summary (list of strings)
   - experience_level_estimate (one of: "student", "entry", "junior", "mid", "senior")
   - potential_interview_topics (list of strings)
   - verification_questions (list of strings that verify claimed CV skills/projects)
"""


def _estimate_experience_level(cv: StructuredCVData) -> str:
    if cv.experience:
        if len(cv.experience) >= 3:
            return "mid"
        return "junior"
    if cv.internships:
        return "entry"
    return "student"


def _deterministic_fallback_analysis(cv: StructuredCVData, warning: str) -> CVAnalysisResult:
    level = _estimate_experience_level(cv)
    tech_skills = list(dict.fromkeys([*cv.programming_languages, *cv.tools, *cv.skills]))[:20]
    project_summaries = [
        f"{p.title}: {p.description}" if p.description else p.title
        for p in cv.projects[:5]
    ]
    topics = [f"{skill} fundamentals and practical application" for skill in tech_skills[:6]]
    if cv.projects:
        topics.append(f"Architecture and implementation of '{cv.projects[0].title}'")

    verification_qs = [
        f"You listed {skill} on your CV — can you explain where and how you applied it?"
        for skill in tech_skills[:4]
    ]
    for proj in cv.projects[:2]:
        verification_qs.append(
            f"Walk me through your specific technical contributions in '{proj.title}'."
        )

    edu_str = cv.education[0].degree if cv.education else "education unspecified"
    profile = (
        f"Candidate ({cv.name or 'Name pending confirmation'}) with background in {edu_str}, "
        f"{len(cv.experience)} work role(s), {len(cv.internships)} internship(s), "
        f"and {len(cv.projects)} project(s) using {', '.join(tech_skills[:5]) or 'listed skills'}."
    )

    return CVAnalysisResult(
        candidate_profile=profile,
        technical_skill_list=tech_skills,
        project_summary=project_summaries,
        experience_level_estimate=level,  # type: ignore[arg-type]
        potential_interview_topics=topics,
        verification_questions=verification_qs,
        analysis_source="deterministic_fallback",
        model_used=None,
        ollama_available=False,
        warnings=[warning],
    )


class CVAnalyzer:
    """Analyzes structured CV JSON using local Ollama Qwen, with transparent offline fallback."""

    def __init__(self, ollama_client: OllamaClient | None = None) -> None:
        self.ollama = ollama_client or OllamaClient()

    async def analyze(self, cv: StructuredCVData, model: str | None = None) -> CVAnalysisResult:
        prompt = f"Analyze this structured CV JSON:\n{cv.model_dump_json(indent=2)}"
        default_model = getattr(getattr(self.ollama, "settings", None), "ollama_question_model", None)
        resolved_model = model or default_model
        try:
            llm_out = await self.ollama.generate_json(
                prompt=prompt,
                system_prompt=CV_ANALYZER_SYSTEM_PROMPT,
                schema=CVAnalysisLLMOutput,
                model=resolved_model,
            )
            return CVAnalysisResult(
                **llm_out.model_dump(),
                analysis_source="ollama_llm",
                model_used=resolved_model,
                ollama_available=True,
                warnings=[],
            )
        except (OllamaUnavailableError, JSONExtractionError) as exc:
            return _deterministic_fallback_analysis(
                cv,
                warning=f"Local LLM analysis unavailable ({exc}); using deterministic CV profile extraction.",
            )
