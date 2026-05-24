"""RemoteOK scraper — uses their public JSON API."""

from __future__ import annotations
import logging
from models import Job
from .base import BaseScraper

logger = logging.getLogger(__name__)


class RemoteOKScraper(BaseScraper):
    SOURCE_NAME = "RemoteOK"

    async def scrape(self, query: str, location: str = "", max_results: int = 20) -> list[Job]:
        try:
            url = self.config.get("base_url", "https://remoteok.com/api")
            # RemoteOK API: GET /api?tag=<tag>
            # First result is always a metadata object — skip it
            params = {}
            if query:
                # Use first keyword as tag (RemoteOK is tag-based)
                params["tag"] = query.split()[0].lower()

            resp = await self._client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

            jobs: list[Job] = []
            for item in data[1:]:  # skip metadata entry
                if not isinstance(item, dict):
                    continue
                title = item.get("position", "")
                company = item.get("company", "")
                if not title or not company:
                    continue

                job = Job(
                    title=title,
                    company=company,
                    location=item.get("location") or "Remote",
                    description=self.strip_html(item.get("description", "")),
                    url=item.get("url") or f"https://remoteok.com/remote-jobs/{item.get('id', '')}",
                    source=self.SOURCE_NAME,
                    tags=item.get("tags", []),
                )
                if self.is_relevant(job, query):
                    jobs.append(job)
                if len(jobs) >= max_results:
                    break

            logger.info("RemoteOK: %d jobs for query=%r", len(jobs), query)
            return jobs

        except Exception as exc:
            logger.warning("RemoteOK failed: %s", exc)
            return []
