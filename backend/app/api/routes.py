from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Request, UploadFile

from ..errors import InvalidInputError
from ..schemas import HealthResponse, ResumeProfile, SearchRequest, SearchResponse
from ..services import guardrails, profile as profile_svc, resume_parser

router = APIRouter(prefix="/api")


def _ctx(request: Request):
    return request.app.state.ctx


def _limit(request: Request) -> None:
    _ctx(request).limiter.check(request)


@router.get("/health", response_model=HealthResponse)
async def health(request: Request):
    c = _ctx(request)
    return HealthResponse(
        status="ok", llm_enabled=c.settings.llm_enabled, llm_reachable=await c.llm.is_reachable(),
        llm_model=c.settings.ollama_model, sources=[p.name for p in c.matcher.providers],
    )


@router.post("/resume/upload", response_model=ResumeProfile, dependencies=[Depends(_limit)])
async def upload_resume(request: Request, file: UploadFile = File(...)):
    c = _ctx(request)
    max_bytes = c.settings.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)  # bounded read: never buffer an unbounded upload
    text = resume_parser.extract_text(file.filename or "", data, max_bytes)
    text = guardrails.sanitize(text, c.settings.max_resume_chars)
    text, inj_warnings = guardrails.enforce(text, source="resume")
    profile = await profile_svc.build_profile(text, c.settings, c.llm)
    profile.warnings = inj_warnings + profile.warnings
    c.store.put(profile)
    return profile


@router.delete("/resume/{resume_id}", status_code=204, dependencies=[Depends(_limit)])
async def delete_resume(request: Request, resume_id: str):
    _ctx(request).store.delete(resume_id)


@router.post("/jobs/search", response_model=SearchResponse, dependencies=[Depends(_limit)])
async def search_jobs(request: Request, body: SearchRequest):
    c = _ctx(request)
    query: Optional[str] = None
    if body.query:
        query = guardrails.sanitize(body.query, c.settings.max_query_chars)
        query, _ = guardrails.enforce(query, source="search keywords")
    location = guardrails.sanitize(body.location, 80) if body.location else None
    if not query and not body.resume_id:
        raise InvalidInputError("Provide search keywords, upload a resume, or both.")
    prof = c.store.get(body.resume_id) if body.resume_id else None
    req = SearchRequest(query=query, resume_id=body.resume_id, location=location or None, remote_only=body.remote_only)
    return await c.matcher.search(req, prof)
