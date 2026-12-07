from __future__ import annotations

import asyncio
import html
import logging
import re
from typing import List

import httpx

from ...errors import JobSourceError
from ...schemas import Job
from ..skills import extract_skills
from .base import JobProvider

log = logging.getLogger("jobfinder.providers.remotive")
API = "https://remotive.com/api/remote-jobs"
_TAG = re.compile(r"<[^>]+>")


def _strip_html(s: str) -> str:
    s = re.sub(r"<(br|/p|/li|/h\d)\s*/?>", "\n", s or "", flags=re.I)
    s = html.unescape(_TAG.sub(" ", s))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


class RemotiveProvider(JobProvider):
    """Remotive public API (remote jobs). Only keywords leave this machine."""

    name = "remotive"

    def __init__(self, transport: httpx.AsyncBaseTransport = None):
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=3.0), transport=transport)

    async def _one(self, term: str, limit: int) -> List[dict]:
        r = await self._client.get(API, params={"search": term, "limit": limit})
        r.raise_for_status()
        return r.json().get("jobs", [])

    async def search(self, terms: List[str], limit: int = 100) -> List[Job]:
        terms = terms[:4] or ["software"]
        try:
            batches = await asyncio.gather(*(self._one(t, limit) for t in terms))
        except (httpx.HTTPError, ValueError) as exc:
            raise JobSourceError("Remotive job source is unavailable right now.") from exc
        seen, jobs = set(), []
        for raw in (j for b in batches for j in b):
            jid = f"remotive-{raw.get('id')}"
            if jid in seen:
                continue
            seen.add(jid)
            desc = _strip_html(raw.get("description", ""))[:4000]
            title = str(raw.get("title", ""))[:200]
            tags = [str(t).lower() for t in raw.get("tags", []) if t][:15]
            jobs.append(Job(
                id=jid,
                title=title,
                company=str(raw.get("company_name", ""))[:120],
                location=str(raw.get("candidate_required_location") or "Remote")[:120],
                remote=True,
                employment_type=str(raw.get("job_type", "")).replace("_", " "),
                date_posted=raw.get("publication_date"),
                description=desc,
                skills=sorted(set(tags) | set(extract_skills(title + " " + desc))),
                url=str(raw.get("url", "")),
                source=self.name,
            ))
        return jobs
