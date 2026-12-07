# AI Job Finder — project guide for Claude

Search jobs by keywords and/or an uploaded resume. FastAPI backend + Ollama LLM; static HTML/JS frontend served by the backend.

## Commands (run from repo root)
- Setup: `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`
- Run: `.venv/bin/uvicorn backend.app.main:app --reload --port 8000` → http://localhost:8000
- Test: `.venv/bin/python -m pytest -q` (no Ollama or network needed; LLM is mocked)
- Regenerate sample jobs: `python3 backend/scripts/generate_sample_jobs.py`

## Layout
- `backend/app/main.py` app factory, middleware, static mount. `config.py` env settings. `errors.py` error types + handlers.
- `backend/app/api/routes.py` thin HTTP layer only (validate → call services).
- `backend/app/services/`: `guardrails.py` (injection defence), `resume_parser.py`, `profile.py` (resume→profile), `matcher.py` (retrieve→ATS score→LLM rerank), `llm_client.py` (Ollama), `skills.py`, `store.py`, `rate_limit.py`, `providers/` (job sources).
- `frontend/` is vanilla JS, no build step. `backend/tests/` pytest.

## Rules (important)
1. **Python 3.9 compatible**: use `Optional[X]`/`List[X]`, not `X | None` / `list[X]` in annotations used by pydantic.
2. **All untrusted text** (resume, query, third-party job text, LLM output) passes through `guardrails` — sanitize → enforce → redact_pii → `wrap_untrusted` going in; `validate_*` coming out. Never concatenate untrusted text into a system prompt.
3. **Never let the LLM be required**. Every LLM call must degrade to the deterministic path (catch `LLMUnavailableError`/`ValueError`, add a user-visible warning).
4. **Errors**: raise a typed `AppError` subclass from `errors.py`; never return tracebacks or upstream bodies. Response shape is `{"error": {code, message, request_id}}`.
5. **Privacy**: resume text is never stored or logged; only the derived `ResumeProfile` (no name/email/phone) lives in the TTL store.
6. **Frontend**: build DOM with `h()`/`textContent` only — never `innerHTML` (job data is third-party).
7. Add/adjust tests with every behaviour change; keep the suite green and offline.

## Skills & agents
- `.claude/skills/add-job-provider` — how to add a job source.
- `.claude/skills/guardrail-check` — red-team the injection defences after changing prompts/guardrails.
- `.claude/agents/security-reviewer.md` — reviewer for upload/LLM/prompt changes.
