# AI Job Finder

Find jobs by **keywords** or by **uploading your resume**. A Python (FastAPI) backend extracts your profile, retrieves jobs, scores them ATS-style, and optionally re-ranks the best ones with a local LLM via **Ollama**. The UI is a single interactive page.

## Features

| Area | What you get |
|---|---|
| Resume upload | Drag & drop PDF / DOCX / TXT (≤ 5 MB), magic-byte validation, profile preview (titles, skills, experience) |
| Search | Keywords, job title, company; optional location and *remote only* filter; resume, keywords, or both |
| Results | **10 / 20 / 50 per page** dropdown, pagination, sort by **best match / date newest / date oldest** (jobs without a date sort last) |
| ATS match | 0–100 score per job, matched ✓ and missing ✗ skills, short reason per job |
| LLM | Ollama extracts the profile and re-ranks top-N jobs. **Optional** – if Ollama is down the app falls back to deterministic scoring and shows a warning |
| Guardrails | Prompt-injection detection, unicode normalisation, PII redaction, delimited untrusted input, strict LLM output validation (see below) |
| Errors | Typed exceptions, one JSON error shape with request id, no stack traces to clients, graceful degradation |
| Extras | Save jobs (★, stored in browser), export CSV (formula-injection safe), rate limiting, security headers, health/status badge, dark mode, tests |

## Quick start

Requires Python 3.9+. (Optional) [Ollama](https://ollama.com) for AI features.

```bash
# 1. Backend + frontend (one process)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env            # optional, defaults work
.venv/bin/uvicorn backend.app.main:app --reload --port 8000
# open http://localhost:8000

# 2. (Optional) local LLM
ollama serve                    # if not already running
ollama pull llama3.2
```

The status badge (top right) shows *AI ready* or *AI offline · using keyword matching*. Run from the repo root so `.env` is found.

**Tests** (offline, LLM mocked): `.venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest -q`

## Architecture

```
Browser (frontend/: HTML + CSS + vanilla JS)
   │  POST /api/resume/upload   (multipart)      → ResumeProfile (+ resume_id)
   │  POST /api/jobs/search     {query, resume_id, location, remote_only} → ranked jobs
   ▼
FastAPI (backend/app)
   routes ─▶ guardrails ─▶ resume_parser ─▶ profile (Ollama ▶ heuristic fallback)
          └▶ matcher: providers → filter → ATS score → Ollama re-rank top-N → blend
   providers: local sample jobs (offline) + Remotive public API (remote jobs)
```

**Why plain JS instead of Angular?** One page, no routing/state complexity, and zero build tooling: `uvicorn` serves everything. Moving to Angular later is easy since the UI only talks to two JSON endpoints.

**Scoring.** Deterministic ATS score = 70 % skill coverage of the *job's* required skills + 30 % title similarity (blended 80/20 with keyword relevance when you also typed keywords). For the top `LLM_RERANK_TOP_N` jobs the LLM returns its own 0–100 score; final = 60 % deterministic + 40 % LLM. Keyword searches require at least one keyword hit.

### API

| Method & path | Purpose |
|---|---|
| `GET /api/health` | status, LLM reachability, sources |
| `POST /api/resume/upload` | multipart `file` → profile (`resume_id`, titles, skills, keywords, warnings) |
| `POST /api/jobs/search` | JSON `{query?, resume_id?, location?, remote_only?}` → `{results[], total, llm_used, warnings[]}`; at least one of `query` / `resume_id` required |
| `DELETE /api/resume/{id}` | forget a resume profile |

Interactive docs: http://localhost:8000/docs. Errors: `{"error": {"code", "message", "request_id"}}` with codes such as `invalid_file`, `file_too_large` (413), `unsupported_file_type` (415), `prompt_injection_detected` (422), `resume_not_found` (404), `rate_limited` (429), `job_source_failed` (502).

### Guardrails (`backend/app/services/guardrails.py`)

1. **Sanitise**: NFKC-normalise (defeats fullwidth/homoglyph tricks), strip zero-width/control characters, length caps.
2. **Detect**: patterns for instruction override, role hijack, prompt exfiltration, chat-template tokens, score manipulation, markup/tool abuse. HIGH → request rejected (422); MEDIUM → stripped with a warning.
3. **Isolate**: untrusted text goes in `<untrusted_*>` blocks; the system prompt (with `SYSTEM_GUARD`) declares it data, and delimiter breakout is neutralised. Third-party job text is scanned before it reaches the model.
4. **Minimise**: emails, phones and URLs are redacted before prompting; the stored profile has no name/contact info; resume text is never persisted or logged.
5. **Validate output**: strict schema, unknown job ids dropped, scores clamped, echoed injections discarded.

Pattern matching is a heuristic layer and cannot be perfect; the structural layers (3–5) are the real backstop.

## Configuration

All via environment / `.env` (see `.env.example`): `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `LLM_ENABLED`, `LLM_RERANK_TOP_N`, `ENABLE_LOCAL_JOBS`, `ENABLE_REMOTIVE`, `MAX_UPLOAD_MB`, `RATE_LIMIT_PER_MINUTE`, `CORS_ORIGINS`, …

## Job sources

- **local** – ~60 *synthetic* sample jobs (`backend/app/data/jobs.json`, regenerate with `backend/scripts/generate_sample_jobs.py`). For demos/tests, not real vacancies.
- **remotive** – real remote jobs from Remotive's public API. Only search keywords are sent. Review Remotive's terms/attribution requirements before any production use; disable with `ENABLE_REMOTIVE=false`.
- Add more with the `add-job-provider` skill.

## Project structure

```
AI_Job_Finder/
├── README.md  CLAUDE.md  AGENTS.md  .env.example  requirements*.txt  pytest.ini
├── .claude/
│   ├── skills/add-job-provider/SKILL.md   how to add a job source
│   ├── skills/guardrail-check/SKILL.md    red-team checklist for prompt/guardrail changes
│   └── agents/security-reviewer.md        read-only security review sub-agent
├── backend/
│   ├── app/
│   │   ├── main.py  config.py  errors.py  schemas.py
│   │   ├── api/routes.py                  thin HTTP layer
│   │   ├── services/                      guardrails, resume_parser, profile, matcher,
│   │   │                                  llm_client, skills, store, rate_limit, providers/
│   │   └── data/jobs.json                 sample jobs
│   ├── scripts/generate_sample_jobs.py
│   └── tests/                             guardrails, matcher, API (35 tests, offline)
└── frontend/  index.html  styles.css  app.js
```

`CLAUDE.md` is auto-loaded by Claude Code and holds commands and project rules; `AGENTS.md` points other agent tools to it; skills and the sub-agent are in `.claude/`.

## Limitations / next steps

Scanned (image-only) resumes need OCR; the in-memory store and rate limiter are per-process (use Redis for multi-worker deploys); no authentication; add more providers for broader coverage; a local 3B model gives modest ranking quality – try a larger model via `OLLAMA_MODEL`.
