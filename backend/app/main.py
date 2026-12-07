from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api.routes import router
from .config import Settings, get_settings
from .errors import install_error_handlers
from .services.llm_client import OllamaClient
from .services.matcher import JobMatcher
from .services.providers import build_providers
from .services.rate_limit import RateLimiter
from .services.store import ProfileStore

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


@dataclass
class Context:
    settings: Settings
    llm: OllamaClient
    matcher: JobMatcher
    store: ProfileStore
    limiter: RateLimiter


def build_context(settings: Settings) -> Context:
    llm = OllamaClient(settings)
    return Context(
        settings=settings, llm=llm,
        matcher=JobMatcher(settings, build_providers(settings), llm),
        store=ProfileStore(settings.resume_ttl_seconds),
        limiter=RateLimiter(settings.rate_limit_per_minute),
    )


def create_app(settings: Settings = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        await app.state.ctx.llm.aclose()

    app = FastAPI(title="AI Job Finder", version="1.0.0", lifespan=lifespan)
    app.state.ctx = build_context(settings)
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["GET", "POST", "DELETE"], allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'",
        )
        return resp

    install_error_handlers(app)  # registered last => outermost, so request ids cover everything
    app.include_router(router)
    if FRONTEND_DIR.exists():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    return app


app = create_app()
