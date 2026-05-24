"""Base scraper interface. All scrapers inherit from this."""

from __future__ import annotations
import re
from abc import ABC, abstractmethod
from typing import Any
import httpx
from models import Job


class BaseScraper(ABC):
    SOURCE_NAME: str = "Unknown"

    def __init__(self, config: dict[str, Any], timeout: int = 15):
        self.config = config
        self.timeout = timeout
        self._client = httpx.AsyncClient(
            timeout=timeout,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json, text/html, */*",
                "Accept-Language": "en-US,en;q=0.9",
            },
            follow_redirects=True,
        )

    async def close(self):
        await self._client.aclose()

    @abstractmethod
    async def scrape(self, query: str, location: str = "", max_results: int = 20) -> list[Job]:
        """Return normalised Job list. Never raise — return [] on failure."""
        ...

    # ── Helpers ──────────────────────────────────────────────────────────────

    @staticmethod
    def strip_html(text: str) -> str:
        """Remove HTML tags and collapse whitespace."""
        text = re.sub(r"<[^>]+>", " ", text or "")
        text = re.sub(r"&amp;", "&", text)
        text = re.sub(r"&lt;", "<", text)
        text = re.sub(r"&gt;", ">", text)
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"&#\d+;", "", text)
        return re.sub(r"\s{2,}", " ", text).strip()

    @staticmethod
    def is_relevant(job: Job, query: str) -> bool:
        """Basic keyword relevance filter."""
        if not query:
            return True
        q_words = query.lower().split()
        combined = (job.title + " " + job.description + " " + " ".join(job.tags)).lower()
        return any(w in combined for w in q_words)
