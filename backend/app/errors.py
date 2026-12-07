"""Typed application errors + FastAPI handlers.

Every error leaves the API in one shape:
    {"error": {"code": "...", "message": "...", "request_id": "..."}}
Internal details (stack traces, upstream bodies) are logged, never returned.
"""
from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("jobfinder.errors")


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str = "Something went wrong."):
        super().__init__(message)
        self.message = message


class InvalidFileError(AppError):
    status_code = 400
    code = "invalid_file"


class FileTooLargeError(AppError):
    status_code = 413
    code = "file_too_large"


class UnsupportedFileTypeError(AppError):
    status_code = 415
    code = "unsupported_file_type"


class ResumeParseError(AppError):
    status_code = 422
    code = "resume_parse_failed"


class PromptInjectionError(AppError):
    status_code = 422
    code = "prompt_injection_detected"


class InvalidInputError(AppError):
    status_code = 422
    code = "invalid_input"


class ResumeNotFoundError(AppError):
    status_code = 404
    code = "resume_not_found"


class RateLimitError(AppError):
    status_code = 429
    code = "rate_limited"


class LLMUnavailableError(AppError):
    """Ollama unreachable / timed out / bad output. Callers normally degrade gracefully."""

    status_code = 503
    code = "llm_unavailable"


class JobSourceError(AppError):
    status_code = 502
    code = "job_source_failed"


def _body(code: str, message: str, request: Request) -> dict:
    return {"error": {"code": code, "message": message, "request_id": getattr(request.state, "request_id", None)}}


def install_error_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request.state.request_id = uuid.uuid4().hex[:12]
        try:
            response = await call_next(request)
        except Exception:  # last-resort net: never leak a traceback
            log.exception("Unhandled error [%s] %s %s", request.state.request_id, request.method, request.url.path)
            return JSONResponse(
                status_code=500,
                content=_body("internal_error", "Unexpected server error.", request),
            )
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        level = logging.ERROR if exc.status_code >= 500 else logging.INFO
        log.log(level, "[%s] %s: %s", getattr(request.state, "request_id", "-"), exc.code, exc.message)
        return JSONResponse(status_code=exc.status_code, content=_body(exc.code, exc.message, request))

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        msg = f"Invalid request: {loc} - {first.get('msg', 'bad value')}" if loc else "Invalid request."
        return JSONResponse(status_code=422, content=_body("validation_error", msg, request))

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(status_code=exc.status_code, content=_body("http_error", str(exc.detail), request))
