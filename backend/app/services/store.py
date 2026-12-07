"""In-memory, TTL-bounded profile store. Resume text is never stored - only the derived profile."""
from __future__ import annotations

import time
from typing import Dict, Tuple

from ..errors import ResumeNotFoundError
from ..schemas import ResumeProfile


class ProfileStore:
    def __init__(self, ttl_seconds: int, max_items: int = 1000):
        self.ttl, self.max_items = ttl_seconds, max_items
        self._d: Dict[str, Tuple[float, ResumeProfile]] = {}

    def _evict(self) -> None:
        now = time.time()
        for k in [k for k, (t, _) in self._d.items() if now - t > self.ttl]:
            del self._d[k]
        while len(self._d) >= self.max_items:
            del self._d[min(self._d, key=lambda k: self._d[k][0])]

    def put(self, profile: ResumeProfile) -> None:
        self._evict()
        self._d[profile.resume_id] = (time.time(), profile)

    def get(self, resume_id: str) -> ResumeProfile:
        self._evict()
        item = self._d.get(resume_id)
        if not item:
            raise ResumeNotFoundError("Resume session expired. Please upload your resume again.")
        return item[1]

    def delete(self, resume_id: str) -> None:
        self._d.pop(resume_id, None)
