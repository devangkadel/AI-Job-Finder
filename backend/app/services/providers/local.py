from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import List

from ...errors import JobSourceError
from ...schemas import Job
from .base import JobProvider

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "jobs.json"
log = logging.getLogger("jobfinder.providers.local")


class LocalJobsProvider(JobProvider):
    """Bundled sample dataset so the app works offline."""

    name = "local"

    def __init__(self, path: Path = DATA_FILE):
        self._path = path
        self._jobs: List[Job] = []

    def _load(self) -> List[Job]:
        if not self._jobs:
            try:
                self._jobs = [Job(**j) for j in json.loads(self._path.read_text(encoding="utf-8"))]
            except (OSError, ValueError) as exc:
                raise JobSourceError("Local jobs dataset is missing or invalid.") from exc
        return self._jobs

    async def search(self, terms: List[str], limit: int = 100) -> List[Job]:
        return self._load()  # small dataset: return everything, the matcher filters/ranks
