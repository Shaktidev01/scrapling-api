"""Generic Scrapling-powered scraper for arbitrary job board URLs.

Pass any URL + CSS selectors via config and it will extract jobs.
Used for custom sources in config.yaml.
"""

from __future__ import annotations
import logging
from typing import Any
from models import Job
from .base import BaseScraper

logger = logging.getLogger(__name__)


class GenericScraper(BaseScraper):
    SOURCE_NAME = "Generic"

    def __init__(self, config: dict[str, Any], source_name: str = "Custom", timeout: int = 15):
        super().__init__(config, timeout)
        self.SOURCE_NAME = source_name

    async def scrape(self, query: str, location: str = "", max_results: int = 20) -> list[Job]:
        """
        config must have:
          url: str
          selectors:
            job_card: CSS selector for each job card
            title: CSS selector (relative to card)
            company: CSS selector
            location: CSS selector (optional)
            description: CSS selector (optional)
            url: CSS selector for <a> link
        """
        url = self.config.get("url", "")
        selectors = self.config.get("selectors", {})
        if not url or not selectors.get("job_card"):
            logger.warning("GenericScraper: missing url or selectors in config")
            return []

        try:
            from scrapling import PlayWrightFetcher, Fetcher

            # Try lightweight fetcher first
            use_playwright = self.config.get("javascript", False)
            if use_playwright:
                fetcher = PlayWrightFetcher(auto_match=True)
                page = await fetcher.async_fetch(url, headless=True, network_idle=True)
            else:
                fetcher = Fetcher(auto_match=True)
                page = await fetcher.async_fetch(url)

            jobs: list[Job] = []
            cards = page.css(selectors["job_card"])

            for card in cards[:max_results]:
                try:
                    title_el = card.css_first(selectors.get("title", "h2"))
                    company_el = card.css_first(selectors.get("company", ".company"))
                    loc_el = card.css_first(selectors.get("location", ".location")) if selectors.get("location") else None
                    desc_el = card.css_first(selectors.get("description", ".description")) if selectors.get("description") else None
                    link_el = card.css_first(selectors.get("url", "a"))

                    if not title_el or not company_el:
                        continue

                    href = link_el.attrib.get("href", "") if link_el else ""
                    if href and not href.startswith("http"):
                        from urllib.parse import urljoin
                        href = urljoin(url, href)

                    job = Job(
                        title=title_el.text.strip(),
                        company=company_el.text.strip(),
                        location=(loc_el.text.strip() if loc_el else location or "Remote"),
                        description=self.strip_html(desc_el.text if desc_el else ""),
                        url=href,
                        source=self.SOURCE_NAME,
                    )
                    if self.is_relevant(job, query):
                        jobs.append(job)

                except Exception as card_exc:
                    logger.debug("Card parse error: %s", card_exc)
                    continue

            logger.info("%s: %d jobs scraped from %s", self.SOURCE_NAME, len(jobs), url)
            return jobs

        except Exception as exc:
            logger.warning("%s scrape failed: %s", self.SOURCE_NAME, exc)
            return []


class JobExtractor(BaseScraper):
    """Extract job description text from a single URL (replaces headless_chrome)."""
    SOURCE_NAME = "Extractor"

    # Satisfy BaseScraper ABC — JobExtractor is not used as a scraper source.
    async def scrape(self, query: str, location: str = "", max_results: int = 20) -> list:
        return []

    async def extract(self, url: str) -> dict:
        """
        Returns {"title": str, "company": str, "description": str, "success": bool}
        Used by Career Dude backend POST /extract endpoint.
        """
        # 1. Try lightweight reqwest-style fetch first
        try:
            resp = await self._client.get(url)
            text = self.strip_html(resp.text)
            if len(text) > 300:
                return {"title": "", "company": "", "description": text[:3000], "success": True}
        except Exception:
            pass

        # 2. Scrapling with Playwright for JS-rendered pages
        try:
            from scrapling import PlayWrightFetcher
            fetcher = PlayWrightFetcher(auto_match=True)
            page = await fetcher.async_fetch(url, headless=True, network_idle=True)

            # Try common job page selectors
            title = ""
            company = ""
            for sel in ["h1", ".job-title", "[data-testid='job-title']"]:
                el = page.css_first(sel)
                if el and el.text.strip():
                    title = el.text.strip()
                    break

            for sel in [".company-name", "[data-testid='company']", ".employer"]:
                el = page.css_first(sel)
                if el and el.text.strip():
                    company = el.text.strip()
                    break

            # Full page text
            full_text = self.strip_html(page.get_content())
            return {
                "title": title,
                "company": company,
                "description": full_text[:3000],
                "success": True,
            }

        except Exception as exc:
            logger.warning("JobExtractor failed for %s: %s", url, exc)
            return {"title": "", "company": "", "description": "", "success": False}
