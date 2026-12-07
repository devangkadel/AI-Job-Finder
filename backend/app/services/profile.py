"""Turn raw resume text into a ResumeProfile (LLM first, deterministic fallback)."""
from __future__ import annotations

import logging
import re
import uuid
from typing import List

from ..config import Settings
from ..errors import LLMUnavailableError
from ..schemas import ResumeProfile
from . import guardrails
from .llm_client import OllamaClient
from .skills import extract_skills

log = logging.getLogger("jobfinder.profile")

SYSTEM = guardrails.SYSTEM_GUARD + """

You are an ATS (applicant tracking system) resume analyser.
Read the resume and return ONE JSON object with exactly these keys:
{"titles": [up to 5 job titles this person has held or targets],
 "skills": [up to 30 concrete technical/professional skills, lower-case],
 "keywords": [up to 12 best search keywords for finding matching jobs],
 "years_experience": number or null,
 "summary": "one neutral sentence, no personal data"}
Do not include names, emails, phone numbers or addresses."""

_TITLE_RE = re.compile(
    r"\b((?:senior|junior|lead|principal|staff|sr\.?|jr\.?)?\s*(?:software|backend|frontend|front-end|back-end|full[- ]stack|"
    r"data|machine learning|ml|ai|devops|cloud|qa|test|mobile|android|ios|security|site reliability|product|project|ux|ui)"
    r"\s*(?:engineer|developer|scientist|analyst|architect|manager|designer|administrator|lead))\b",
    re.I,
)
_YEARS_RE = re.compile(r"(\d{1,2})\+?\s*(?:years?|yrs?)\b[^.\n]{0,30}\bexperience", re.I)


def heuristic_profile(text: str) -> dict:
    skills = extract_skills(text)
    titles, seen = [], set()
    for m in _TITLE_RE.finditer(text):
        t = re.sub(r"\s+", " ", m.group(1)).strip().lower()
        if t not in seen:
            seen.add(t)
            titles.append(t)
    years = [int(y) for y in _YEARS_RE.findall(text)]
    return {
        "titles": titles[:5],
        "skills": skills[:40],
        "keywords": (titles[:3] + skills)[:12],
        "years_experience": float(max(years)) if years else None,
        "summary": "",
    }


async def build_profile(text: str, settings: Settings, llm: OllamaClient) -> ResumeProfile:
    """`text` must already be sanitised and injection-checked."""
    warnings: List[str] = []
    llm_used = False
    data = heuristic_profile(text)
    safe = guardrails.redact_pii(text)[:12000]
    try:
        raw = await llm.chat_json(SYSTEM, "Analyse this resume:\n" + guardrails.wrap_untrusted("resume", safe))
        llm_data = guardrails.validate_profile_output(raw)
        # merge: LLM output first, heuristics fill gaps (also grounds LLM skills in actual text)
        for key in ("titles", "skills", "keywords"):
            merged = list(dict.fromkeys(llm_data[key] + data[key]))
            llm_data[key] = merged[: {"titles": 6, "skills": 40, "keywords": 15}[key]]
        llm_data["years_experience"] = llm_data["years_experience"] or data["years_experience"]
        data, llm_used = llm_data, True
    except LLMUnavailableError as exc:
        warnings.append(f"AI analysis unavailable ({exc.message}) - used keyword extraction instead.")
    except ValueError as exc:
        log.warning("LLM profile output rejected: %s", exc)
        warnings.append("AI returned an invalid analysis - used keyword extraction instead.")

    if not data["skills"] and not data["titles"]:
        warnings.append("Few recognisable skills found. Add keywords manually to improve results.")
    return ResumeProfile(resume_id=uuid.uuid4().hex, llm_used=llm_used, warnings=warnings, **data)
