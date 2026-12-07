from __future__ import annotations

from typing import List

from ...config import Settings
from .base import JobProvider
from .local import LocalJobsProvider
from .remotive import RemotiveProvider


def build_providers(settings: Settings) -> List[JobProvider]:
    """Register new providers here (see .claude/skills/add-job-provider)."""
    providers: List[JobProvider] = []
    if settings.enable_local_jobs:
        providers.append(LocalJobsProvider())
    if settings.enable_remotive:
        providers.append(RemotiveProvider())
    return providers
