"""Arbeitnow scraper — free public API, strong EU + remote coverage."""

from __future__ import annotations
import logging
from models import Job
from .base import BaseScraper

logger = logging.getLogger(__name__)


class ArbeitnowScraper(BaseScraper):
    SOURCE_NAME = "Arbeitnow"

    async def scrape(self, query: str, location: str = "", max_results: int = 20) -> list[Job]:
        try:
            base = self.config.get("base_url", "https://www.arbeitnow.com/api/job-board-api")
            params: dict = {"page": 1}
            if query:
                params["search"] = query
            if location:
                params["location"] = location

            resp = await self._client.get(base, params=params)
            resp.raise_for_status()
            data = resp.json()

            jobs: list[Job] = []
            for item in data.get("data", []):
                title = item.get("title", "")
                company = item.get("company_name", "")
                if not title or not company:
                    continue

                job = Job(
                    title=title,
                    company=company,
                    location=item.get("location") or ("Remote" if item.get("remote") else ""),
                    description=self.strip_html(item.get("description", "")),
                    url=item.get("url", ""),
                    source=self.SOURCE_NAME,
                    tags=item.get("tags", []),
                )
                jobs.append(job)
                if len(jobs) >= max_results:
                    break

            logger.info("Arbeitnow: %d jobs for query=%r", len(jobs), query)
            return jobs

        except Exception as exc:
            logger.warning("Arbeitnow failed: %s", exc)
            return []
