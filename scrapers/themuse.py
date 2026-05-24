"""The Muse scraper — free public API."""

from __future__ import annotations
import logging
from models import Job
from .base import BaseScraper

logger = logging.getLogger(__name__)


class TheMuseScraper(BaseScraper):
    SOURCE_NAME = "The Muse"

    async def scrape(self, query: str, location: str = "", max_results: int = 20) -> list[Job]:
        try:
            base = self.config.get("base_url", "https://www.themuse.com/api/public/jobs")
            params: dict = {"page": 1, "descending": "true"}
            if query:
                # The Muse uses category filtering, not free-text search on public API
                params["category"] = "Software Engineer"  # best default

            resp = await self._client.get(base, params=params)
            resp.raise_for_status()
            data = resp.json()

            jobs: list[Job] = []
            for item in data.get("results", []):
                title = item.get("name", "")
                company = item.get("company", {}).get("name", "")
                if not title or not company:
                    continue

                # Locations
                locs = item.get("locations", [])
                loc_str = locs[0].get("name", "Remote") if locs else "Remote"

                # Description from contents array
                contents = item.get("contents", "")
                description = self.strip_html(contents)

                job = Job(
                    title=title,
                    company=company,
                    location=loc_str,
                    description=description,
                    url=item.get("refs", {}).get("landing_page", ""),
                    source=self.SOURCE_NAME,
                    tags=[l.get("name", "") for l in item.get("levels", [])],
                )
                if self.is_relevant(job, query):
                    jobs.append(job)
                if len(jobs) >= max_results:
                    break

            logger.info("TheMuse: %d jobs for query=%r", len(jobs), query)
            return jobs

        except Exception as exc:
            logger.warning("TheMuse failed: %s", exc)
            return []
