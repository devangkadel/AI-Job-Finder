from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

from ...schemas import Job


class JobProvider(ABC):
    """A source of jobs. Implementations must not raise on 'no results'; raise JobSourceError on failure."""

    name: str = "provider"

    @abstractmethod
    async def search(self, terms: List[str], limit: int = 100) -> List[Job]:
        """Return candidate jobs loosely related to `terms`. Ranking happens later in the matcher."""
