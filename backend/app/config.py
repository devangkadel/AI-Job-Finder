from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout_seconds: float = 90.0
    llm_enabled: bool = True
    llm_rerank_top_n: int = 15

    enable_local_jobs: bool = True
    enable_remotive: bool = True

    max_upload_mb: int = 5
    max_resume_chars: int = 20000
    max_query_chars: int = 200
    max_results: int = 200
    rate_limit_per_minute: int = 30
    resume_ttl_seconds: int = 3600

    cors_origins: str = "http://localhost:8000"
    log_level: str = "INFO"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
