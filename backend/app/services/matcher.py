"""Job retrieval, ATS-style scoring and LLM re-ranking.

Pipeline:  providers -> filter -> deterministic ATS score -> (optional) LLM re-rank of top-N -> blend.
The deterministic score always exists, so the app still works when Ollama is down.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Dict, List, Optional, Tuple

from ..config import Settings
from ..errors import JobSourceError, LLMUnavailableError
from ..schemas import Job, JobResult, ResumeProfile, SearchRequest, SearchResponse
from . import guardrails
from .llm_client import OllamaClient
from .providers.base import JobProvider
from .skills import contains, extract_skills, parse_query, title_tokens

log = logging.getLogger("jobfinder.matcher")

W_TITLE, W_SKILLS, W_DESC = 1.0, 0.8, 0.5
LLM_WEIGHT = 0.4

RERANK_SYSTEM = guardrails.SYSTEM_GUARD + """

You are an ATS (applicant tracking system) scoring engine.
Given a candidate profile and a list of jobs, score how well each job fits the candidate 0-100
(skills coverage, title/seniority fit, experience). Be strict and consistent; 90+ only for excellent fits.
Return ONE JSON object: {"rankings": [{"id": "<job id>", "score": <0-100>, "reason": "<max 20 words>"}]}
Include every job id given, and no others."""


# ---------------------------------------------------------------- deterministic scoring
def keyword_score(job: Job, terms: List[str]) -> Tuple[float, List[str]]:
    """0..1 relevance of a job to search terms, plus which terms hit."""
    if not terms:
        return 0.0, []
    total, hits = 0.0, []
    skills_blob = " ".join(job.skills)
    for term in terms:
        w = 0.0
        if contains(job.title, term) or contains(job.company, term):
            w = W_TITLE
        elif contains(skills_blob, term):
            w = W_SKILLS
        elif contains(job.description, term) or contains(job.location, term):
            w = W_DESC
        if w:
            hits.append(term)
        total += w
    return total / len(terms), hits


def ats_score(job: Job, profile: Optional[ResumeProfile], terms: List[str]) -> Tuple[int, List[str], List[str]]:
    job_skills = list(dict.fromkeys([s.lower() for s in job.skills] + extract_skills(job.title + " " + job.description)))
    kw, kw_hits = keyword_score(job, terms)

    if profile is None:
        return round(kw * 100), kw_hits, []

    resume_skills = {s.lower() for s in profile.skills}
    matched = [s for s in job_skills if s in resume_skills]
    missing = [s for s in job_skills if s not in resume_skills]
    overlap = len(matched) / len(job_skills) if job_skills else 0.5
    jt = title_tokens(job.title)
    title_fit = max(
        (len(jt & title_tokens(t)) / len(jt | title_tokens(t)) for t in profile.titles if jt | title_tokens(t)),
        default=0.0,
    )
    base = 0.7 * overlap + 0.3 * title_fit
    score = 0.8 * base + 0.2 * kw if terms else base
    # coverage bonus is intentionally absent: score reflects fit to *this job's* requirements
    return round(score * 100), list(dict.fromkeys(matched + kw_hits)), missing[:8]


def passes_filters(job: Job, req: SearchRequest) -> bool:
    if req.remote_only and not job.remote:
        return False
    if req.location and req.location.lower() not in (job.location or "").lower():
        return False
    return True


# ---------------------------------------------------------------- LLM re-rank
def _compact(job: Job) -> dict:
    return {"id": job.id, "title": job.title, "skills": job.skills[:12], "description": job.description[:350]}


async def llm_rerank(top: List[JobResult], profile: ResumeProfile, llm: OllamaClient) -> Dict[str, Tuple[int, str]]:
    cand = {
        "titles": profile.titles, "skills": profile.skills[:30],
        "years_experience": profile.years_experience, "summary": profile.summary,
    }
    # Job text is third-party and therefore untrusted too: scrub injection attempts before prompting.
    jobs_payload = []
    for j in top:
        c = _compact(j)
        c["description"] = guardrails.sanitize(c["description"], 350)
        if any(f.severity == guardrails.HIGH for f in guardrails.scan(c["title"] + " " + c["description"])):
            c["description"] = ""
        jobs_payload.append(c)
    user = (
        "Candidate profile:\n" + guardrails.wrap_untrusted("profile", json.dumps(cand))
        + "\n\nJobs:\n" + guardrails.wrap_untrusted("jobs", json.dumps(jobs_payload))
    )
    raw = await llm.chat_json(RERANK_SYSTEM, user, max_tokens=1500)
    return guardrails.validate_rerank_output(raw, [j.id for j in top])


# ---------------------------------------------------------------- orchestration
class JobMatcher:
    def __init__(self, settings: Settings, providers: List[JobProvider], llm: OllamaClient):
        self.s, self.providers, self.llm = settings, providers, llm

    async def _gather(self, terms: List[str]) -> Tuple[List[Job], List[str]]:
        results = await asyncio.gather(*(p.search(terms) for p in self.providers), return_exceptions=True)
        jobs: Dict[str, Job] = {}
        warnings: List[str] = []
        failures = 0
        for p, res in zip(self.providers, results):
            if isinstance(res, JobSourceError):
                failures += 1
                warnings.append(res.message)
            elif isinstance(res, Exception):
                failures += 1
                log.exception("Provider %s crashed", p.name, exc_info=res)
                warnings.append(f"Job source '{p.name}' failed.")
            else:
                for j in res:
                    jobs.setdefault(j.id, j)
        if self.providers and failures == len(self.providers):
            raise JobSourceError("All job sources are unavailable. Please try again shortly.")
        return list(jobs.values()), warnings

    async def search(self, req: SearchRequest, profile: Optional[ResumeProfile]) -> SearchResponse:
        user_terms = parse_query(req.query or "")
        profile_terms = (profile.keywords[:6] + profile.titles[:2]) if profile else []
        fetch_terms = list(dict.fromkeys(user_terms + profile_terms)) or ["software"]

        jobs, warnings = await self._gather(fetch_terms)
        jobs = [j for j in jobs if passes_filters(j, req)]

        scored: List[JobResult] = []
        for job in jobs:
            score, matched, missing = ats_score(job, profile, user_terms)
            kw, _ = keyword_score(job, user_terms)
            # relevance gates: keyword search needs a keyword hit; resume-only needs some overlap
            if user_terms and kw == 0:
                continue
            if profile and not user_terms and score == 0:
                continue
            scored.append(JobResult(**job.model_dump(), ats_score=score, matched_keywords=matched[:12], missing_keywords=missing))
        scored.sort(key=lambda r: r.ats_score, reverse=True)
        scored = scored[: self.s.max_results]

        llm_used = False
        if profile and scored and self.s.llm_enabled:
            top = scored[: self.s.llm_rerank_top_n]
            try:
                ranks = await llm_rerank(top, profile, self.llm)
                for r in top:
                    if r.id in ranks:
                        llm_score, reason = ranks[r.id]
                        r.ats_score = round((1 - LLM_WEIGHT) * r.ats_score + LLM_WEIGHT * llm_score)
                        r.match_reason = reason
                llm_used = bool(ranks)
                scored.sort(key=lambda r: r.ats_score, reverse=True)
            except LLMUnavailableError as exc:
                warnings.append(f"AI re-ranking skipped: {exc.message}")
            except ValueError as exc:
                log.warning("LLM rerank output rejected: %s", exc)
                warnings.append("AI re-ranking returned invalid output and was skipped.")

        for r in scored:
            if not r.match_reason:
                r.match_reason = _template_reason(r, profile is not None)

        return SearchResponse(results=scored, total=len(scored), query_terms=fetch_terms if not user_terms else user_terms,
                              llm_used=llm_used, warnings=warnings)


def _template_reason(r: JobResult, has_resume: bool) -> str:
    if r.matched_keywords:
        what = "Resume matches" if has_resume else "Matches"
        return f"{what}: {', '.join(r.matched_keywords[:5])}."
    return "Weak match."
