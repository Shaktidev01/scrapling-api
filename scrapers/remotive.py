"""Remotive scraper — uses Scrapling for JS-rendered page + public API fallback."""

from __future__ import annotations
import logging
from models import Job
from .base import BaseScraper

logger = logging.getLogger(__name__)


class RemotiveScraper(BaseScraper):
    SOURCE_NAME = "Remotive"

    async def scrape(self, query: str, location: str = "", max_results: int = 20) -> list[Job]:
        # Try public API first (no scraping needed)
        try:
            api_url = "https://remotive.com/api/remote-jobs"
            params: dict = {"limit": max_results}
            if query:
                params["search"] = query

            resp = await self._client.get(api_url, params=params)
            if resp.status_code == 200:
                data = resp.json()
                jobs: list[Job] = []
                for item in data.get("jobs", []):
                    title = item.get("title", "")
                    company = item.get("company_name", "")
                    if not title or not company:
                        continue

                    job = Job(
                        title=title,
                        company=company,
                        location=item.get("candidate_required_location") or "Remote",
                        description=self.strip_html(item.get("description", "")),
                        url=item.get("url", ""),
                        source=self.SOURCE_NAME,
                        tags=item.get("tags", []),
                    )
                    if self.is_relevant(job, query):
                        jobs.append(job)
                    if len(jobs) >= max_results:
                        break

                logger.info("Remotive: %d jobs via API for query=%r", len(jobs), query)
                return jobs

        except Exception as exc:
            logger.warning("Remotive API failed, trying Scrapling: %s", exc)

        # Scrapling fallback for JS-rendered page
        return await self._scrape_with_scrapling(query, max_results)

    async def _scrape_with_scrapling(self, query: str, max_results: int) -> list[Job]:
        try:
            from scrapling import PlayWrightFetcher

            url = self.config.get("url", "https://remotive.com/remote-jobs")
            if query:
                slug = query.lower().replace(" ", "-")
                url = f"https://remotive.com/remote-jobs/software-dev?search={query}"

            fetcher = PlayWrightFetcher(auto_match=True)
            page = await fetcher.async_fetch(url, headless=True, network_idle=True)

            jobs: list[Job] = []
            job_cards = page.css("li.job-list-item")
            for card in job_cards[:max_results]:
                title = card.css_first("h2.position")
                company = card.css_first("span.company")
                link = card.css_first("a[href]")
                if not title or not company:
                    continue

                job = Job(
                    title=title.text,
                    company=company.text,
                    location="Remote",
                    description="",
                    url="https://remotive.com" + (link.attrib.get("href", "") if link else ""),
                    source=self.SOURCE_NAME,
                )
                jobs.append(job)

            logger.info("Remotive Scrapling: %d jobs", len(jobs))
            return jobs

        except Exception as exc:
            logger.warning("Remotive Scrapling failed: %s", exc)
            return []
