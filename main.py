"""Career Dude Scraper — FastAPI sidecar service.

Wraps Scrapling + public job APIs into a unified HTTP interface
that the Career Dude Rust backend can call for job discovery.

Endpoints:
  GET  /health
  POST /jobs/scrape   — multi-source job search
  POST /jobs/extract  — extract job description from any URL

Configuration: config.yaml + environment variables (.env)
"""

from __future__ import annotations
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import Any

import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Security, Depends
from fastapi.security.api_key import APIKeyHeader
from fastapi.middleware.cors import CORSMiddleware

from models import ScrapeRequest, ScrapeResponse, ExtractRequest, ExtractResponse, Job
from scrapers import SCRAPER_REGISTRY
from scrapers.generic import JobExtractor

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("career-dude-scraper")

# ── Config ───────────────────────────────────────────────────────────────────

def load_config() -> dict[str, Any]:
    config_path = os.environ.get("SCRAPER_CONFIG", "config.yaml")
    with open(config_path) as f:
        return yaml.safe_load(f)

CONFIG: dict[str, Any] = {}

# ── Auth ─────────────────────────────────────────────────────────────────────

API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)

def verify_api_key(key: str | None = Security(API_KEY_HEADER)):
    expected = os.environ.get("SCRAPER_API_KEY", CONFIG.get("service", {}).get("api_key", ""))
    if not expected:
        return  # no auth configured — dev mode
    if key != expected:
        raise HTTPException(status_code=401, detail="Invalid API key")

# ── Lifespan ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    global CONFIG
    CONFIG = load_config()
    logger.info("Loaded config: %d sources defined", len(CONFIG.get("sources", {})))
    yield

# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Career Dude Scraper",
    description="Multi-source job scraping sidecar for Career Dude. "
                "Integrates Scrapling + public APIs for unified job discovery.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("ALLOWED_ORIGINS", "http://localhost:3001").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# ── Helpers ───────────────────────────────────────────────────────────────────

def get_enabled_sources() -> list[str]:
    sources_cfg = CONFIG.get("sources", {})
    return [name for name, cfg in sources_cfg.items() if cfg.get("enabled", True)]

def build_scraper(source_name: str):
    source_cfg = CONFIG.get("sources", {}).get(source_name, {})
    timeout = CONFIG.get("service", {}).get("request_timeout", 15)
    cls = SCRAPER_REGISTRY.get(source_name)
    if not cls:
        return None
    return cls(config=source_cfg, timeout=timeout)

# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    enabled = get_enabled_sources()
    return {
        "status": "ok",
        "enabled_sources": enabled,
        "source_count": len(enabled),
    }


@app.post("/jobs/scrape", response_model=ScrapeResponse, dependencies=[Depends(verify_api_key)])
async def scrape_jobs(req: ScrapeRequest):
    """
    Scrape jobs across all enabled sources (or specified subset).

    Body:
      query         — search terms, e.g. "senior rust engineer"
      location      — optional, e.g. "London" or "remote"
      sources       — optional list; empty = all enabled
      max_per_source — cap per source (default 20)

    Returns unified list sorted by source, deduped on URL.
    """
    enabled = get_enabled_sources()
    requested = req.sources if req.sources else enabled
    sources_to_run = [s for s in requested if s in enabled]

    if not sources_to_run:
        raise HTTPException(status_code=400, detail=f"No valid sources. Enabled: {enabled}")

    max_results = min(req.max_per_source, CONFIG.get("service", {}).get("max_jobs_per_source", 30))

    # Run all scrapers concurrently
    async def run_scraper(source_name: str) -> tuple[str, list[Job]]:
        scraper = build_scraper(source_name)
        if not scraper:
            return source_name, []
        try:
            jobs = await scraper.scrape(req.query, req.location, max_results)
            await scraper.close()
            return source_name, jobs
        except Exception as exc:
            logger.warning("Scraper %s crashed: %s", source_name, exc)
            return source_name, []

    results = await asyncio.gather(*[run_scraper(s) for s in sources_to_run])

    # Merge + dedup on URL
    seen_urls: set[str] = set()
    all_jobs: list[Job] = []
    sources_used: list[str] = []

    for source_name, jobs in results:
        if jobs:
            sources_used.append(source_name)
        for job in jobs:
            if job.url and job.url in seen_urls:
                continue
            if job.url:
                seen_urls.add(job.url)
            all_jobs.append(job)

    logger.info(
        "scrape: query=%r location=%r sources=%s → %d jobs",
        req.query, req.location, sources_used, len(all_jobs)
    )

    return ScrapeResponse(jobs=all_jobs, sources_used=sources_used, total=len(all_jobs))


@app.post("/jobs/extract", response_model=ExtractResponse, dependencies=[Depends(verify_api_key)])
async def extract_job(req: ExtractRequest):
    """
    Extract job title + description text from any job posting URL.
    Replaces headless_chrome in the Rust backend for URL-based evaluation.
    Tries lightweight fetch first, falls back to Scrapling + Playwright.
    """
    if not req.url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")

    extractor = JobExtractor(config={}, timeout=CONFIG.get("service", {}).get("request_timeout", 15))
    result = await extractor.extract(req.url)
    await extractor.close()

    return ExtractResponse(
        url=req.url,
        title=result.get("title", ""),
        company=result.get("company", ""),
        description=result.get("description", ""),
        success=result.get("success", False),
    )


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    svc = (CONFIG or load_config()).get("service", {})
    uvicorn.run(
        "main:app",
        host=os.environ.get("HOST", svc.get("host", "0.0.0.0")),
        port=int(os.environ.get("PORT", svc.get("port", 8000))),
        reload=os.environ.get("DEV", "false").lower() == "true",
        log_level="info",
    )
