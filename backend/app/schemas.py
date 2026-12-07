from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class ResumeProfile(BaseModel):
    """What we keep about a resume. Deliberately has no name/email/phone."""

    resume_id: str
    titles: List[str] = []
    skills: List[str] = []
    keywords: List[str] = []
    years_experience: Optional[float] = None
    summary: str = ""
    llm_used: bool = False
    warnings: List[str] = []


class SearchRequest(BaseModel):
    query: Optional[str] = Field(default=None, description="Comma/space separated keywords, job title, company...")
    resume_id: Optional[str] = None
    location: Optional[str] = None
    remote_only: bool = False


class Job(BaseModel):
    id: str
    title: str
    company: str
    location: str = ""
    remote: bool = False
    employment_type: str = ""
    date_posted: Optional[str] = None  # ISO-8601 date or datetime, if the source provides it
    description: str = ""
    skills: List[str] = []
    url: str = ""
    source: str = ""


class JobResult(Job):
    ats_score: int = Field(ge=0, le=100)
    match_reason: str = ""
    matched_keywords: List[str] = []
    missing_keywords: List[str] = []


class SearchResponse(BaseModel):
    results: List[JobResult]
    total: int
    query_terms: List[str]
    llm_used: bool
    warnings: List[str] = []


class HealthResponse(BaseModel):
    status: str
    llm_enabled: bool
    llm_reachable: bool
    llm_model: str
    sources: List[str]
