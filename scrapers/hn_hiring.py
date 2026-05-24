"""Hacker News 'Who is Hiring?' scraper via Algolia HN API."""

from __future__ import annotations
import logging
import re
from datetime import datetime
from models import Job
from .base import BaseScraper

logger = logging.getLogger(__name__)

HN_ALGOLIA = "https://hn.algolia.com/api/v1/search"


class HNHiringScraper(BaseScraper):
    SOURCE_NAME = "HN Who's Hiring"

    async def scrape(self, query: str, location: str = "", max_results: int = 20) -> list[Job]:
        try:
            # 1. Find current month's "Ask HN: Who is hiring?" post
            month = datetime.now().strftime("%B %Y")
            search_resp = await self._client.get(HN_ALGOLIA, params={
                "query": f"Ask HN: Who is hiring? ({month})",
                "tags": "story,ask_hn",
                "hitsPerPage": 1,
            })
            search_resp.raise_for_status()
            hits = search_resp.json().get("hits", [])
            if not hits:
                # Fallback: grab latest hiring thread
                search_resp = await self._client.get(HN_ALGOLIA, params={
                    "query": "Ask HN: Who is hiring?",
                    "tags": "story,ask_hn",
                    "hitsPerPage": 1,
                })
                search_resp.raise_for_status()
                hits = search_resp.json().get("hits", [])
            if not hits:
                return []

            thread_id = hits[0]["objectID"]

            # 2. Fetch top-level comments (individual job posts)
            comments_resp = await self._client.get(HN_ALGOLIA, params={
                "tags": f"comment,story_{thread_id}",
                "hitsPerPage": max_results * 2,  # fetch more, filter down
                "query": query or "",
            })
            comments_resp.raise_for_status()
            comments = comments_resp.json().get("hits", [])

            jobs: list[Job] = []
            for c in comments:
                text = self.strip_html(c.get("comment_text", ""))
                if not text or len(text) < 30:
                    continue

                # Parse "Company | Role | Location | ..." from first line
                first_line = text.split("\n")[0]
                parts = [p.strip() for p in re.split(r"\|", first_line)]
                company = parts[0] if parts else "Unknown"
                title = parts[1] if len(parts) > 1 else "Software Engineer"
                loc = parts[2] if len(parts) > 2 else (location or "Remote")

                job = Job(
                    title=title[:120],
                    company=company[:100],
                    location=loc[:80],
                    description=text[:1000],
                    url=f"https://news.ycombinator.com/item?id={c.get('objectID', '')}",
                    source=self.SOURCE_NAME,
                )
                if self.is_relevant(job, query):
                    jobs.append(job)
                if len(jobs) >= max_results:
                    break

            logger.info("HN Hiring: %d jobs for query=%r thread=%s", len(jobs), query, thread_id)
            return jobs

        except Exception as exc:
            logger.warning("HN Hiring failed: %s", exc)
            return []
