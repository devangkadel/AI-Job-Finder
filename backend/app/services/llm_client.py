"""Thin async Ollama client. Always requests JSON, temperature 0, and bounds the response."""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

import httpx

from ..config import Settings
from ..errors import LLMUnavailableError

log = logging.getLogger("jobfinder.llm")


class OllamaClient:
    def __init__(self, settings: Settings, transport: Optional[httpx.AsyncBaseTransport] = None):
        self.s = settings
        self._client = httpx.AsyncClient(
            base_url=settings.ollama_base_url,
            timeout=httpx.Timeout(settings.ollama_timeout_seconds, connect=3.0),
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def is_reachable(self) -> bool:
        if not self.s.llm_enabled:
            return False
        try:
            r = await self._client.get("/api/tags", timeout=2.0)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    async def chat_json(self, system: str, user: str, max_tokens: int = 1200) -> Dict[str, Any]:
        if not self.s.llm_enabled:
            raise LLMUnavailableError("LLM is disabled by configuration.")
        payload = {
            "model": self.s.ollama_model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0, "num_predict": max_tokens},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        try:
            r = await self._client.post("/api/chat", json=payload)
            r.raise_for_status()
            content = r.json()["message"]["content"]
            return json.loads(content)
        except httpx.ConnectError as exc:
            raise LLMUnavailableError("Cannot reach Ollama. Is it running (`ollama serve`)?") from exc
        except httpx.TimeoutException as exc:
            raise LLMUnavailableError("The language model timed out.") from exc
        except httpx.HTTPStatusError as exc:
            log.error("Ollama HTTP %s: %s", exc.response.status_code, exc.response.text[:300])
            hint = f" Pull it with `ollama pull {self.s.ollama_model}`." if exc.response.status_code == 404 else ""
            raise LLMUnavailableError(f"Ollama returned an error.{hint}") from exc
        except (KeyError, ValueError, TypeError) as exc:  # bad JSON envelope or model output
            raise LLMUnavailableError("The language model returned an unreadable response.") from exc
