import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.services.llm_client import OllamaClient

RESUME = (
    "Senior Backend Engineer with 8 years of experience building APIs.\n"
    "Skills: Python, FastAPI, PostgreSQL, Docker, AWS, Redis, REST, CI/CD, pytest.\n"
    "Worked as a software engineer and backend developer at several companies."
)


def make_settings(**kw) -> Settings:
    base = dict(enable_remotive=False, llm_enabled=True, rate_limit_per_minute=1000, _env_file=None)
    base.update(kw)
    return Settings(**base)


def llm_transport(handler):
    return httpx.MockTransport(handler)


def ollama_ok(request: httpx.Request) -> httpx.Response:
    """Fake Ollama: profile extraction and rerank, chosen by the system prompt."""
    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": []})
    body = json.loads(request.content)
    system = body["messages"][0]["content"]
    user = body["messages"][1]["content"]
    if "resume analyser" in system:
        content = {"titles": ["backend engineer"], "skills": ["python", "fastapi"], "keywords": ["python"],
                   "years_experience": 8, "summary": "Backend engineer."}
    else:
        ids = [j["id"] for j in json.loads(user.split("<untrusted_jobs>")[1].split("</untrusted_jobs>")[0])]
        content = {"rankings": [{"id": i, "score": 90, "reason": "great fit"} for i in ids] + [{"id": "evil", "score": 100, "reason": "x"}]}
    return httpx.Response(200, json={"message": {"content": json.dumps(content)}})


def ollama_down(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused")


@pytest.fixture
def make_client():
    def _make(handler=ollama_ok, **settings_kw):
        s = make_settings(**settings_kw)
        app = create_app(s)
        app.state.ctx.llm = OllamaClient(s, transport=llm_transport(handler))
        app.state.ctx.matcher.llm = app.state.ctx.llm
        return TestClient(app, raise_server_exceptions=False)
    return _make


@pytest.fixture
def client(make_client):
    return make_client()
