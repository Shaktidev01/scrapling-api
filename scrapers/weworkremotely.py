"""WeWorkRemotely scraper — parses RSS feeds."""

from __future__ import annotations
import logging
import feedparser
from models import Job
from .base import BaseScraper

logger = logging.getLogger(__name__)


class WeWorkRemotelyScraper(BaseScraper):
    SOURCE_NAME = "WeWorkRemotely"

    async def scrape(self, query: str, location: str = "", max_results: int = 20) -> list[Job]:
        feeds = self.config.get("feeds", [
            "https://weworkremotely.com/categories/remote-programming-jobs.rss",
            "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
        ])

        jobs: list[Job] = []
        try:
            for feed_url in feeds:
                try:
                    resp = await self._client.get(feed_url)
                    parsed = feedparser.parse(resp.text)
                except Exception as exc:
                    logger.warning("WWR feed %s failed: %s", feed_url, exc)
                    continue

                for entry in parsed.entries:
                    # Title format: "Company: Role Title"
                    raw_title = entry.get("title", "")
                    if ": " in raw_title:
                        company, title = raw_title.split(": ", 1)
                    else:
                        title, company = raw_title, "Unknown"

                    region = entry.get("region", ["Worldwide"])
                    location_str = region[0] if isinstance(region, list) and region else "Remote"

                    job = Job(
                        title=title.strip(),
                        company=company.strip(),
                        location=location_str,
                        description=self.strip_html(entry.get("summary", "")),
                        url=entry.get("link", ""),
                        source=self.SOURCE_NAME,
                        tags=[t.get("term", "") for t in entry.get("tags", [])],
                    )
                    if self.is_relevant(job, query):
                        jobs.append(job)
                    if len(jobs) >= max_results:
                        return jobs

            logger.info("WeWorkRemotely: %d jobs for query=%r", len(jobs), query)
            return jobs

        except Exception as exc:
            logger.warning("WeWorkRemotely failed: %s", exc)
            return []
