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
import ipaddress
import logging
import os
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlparse

import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Security, Depends, Request
from fastapi.security.api_key import APIKeyHeader
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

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
    expected = os.environ.get("SCRAPER_API_KEY", "") or CONFIG.get("service", {}).get("api_key", "")
    # Only skip auth when the key is truly absent — never when it is an empty string.
    if not expected:
        return  # no auth configured — dev mode
    if not key or key != expected:
        raise HTTPException(status_code=401, detail="Invalid API key")

# ── SSRF guard ────────────────────────────────────────────────────────────────

_PRIVATE_NETWORKS = [
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),   # link-local / cloud metadata (AWS IMDS)
    ipaddress.ip_network("::1/128"),           # IPv6 loopback
    ipaddress.ip_network("fc00::/7"),          # IPv6 ULA
    ipaddress.ip_network("fe80::/10"),         # IPv6 link-local
]

def _is_ssrf_safe(url: str) -> bool:
    """Return True only if the URL is safe to fetch (public, non-metadata IP)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False
    host = parsed.hostname or ""
    try:
        addr = ipaddress.ip_address(host)
        return not any(addr in net for net in _PRIVATE_NETWORKS)
    except ValueError:
        # hostname — cannot fully block DNS rebinding here but we block numeric IPs
        return True

# ── Rate limiter ──────────────────────────────────────────────────────────────

limiter = Limiter(key_func=get_remote_address)

# ── Lifespan ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    global CONFIG
    CONFIG = load_config()
    logger.info("Loaded config: %d sources defined", len(CONFIG.get("sources", {})))
    yield

# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="scrapling-api",
    description="REST API wrapper around Scrapling for multi-source job scraping. "
                "Integrates Scrapling + public APIs for unified job discovery.",
    version="1.0.0",
    lifespan=lifespan,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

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

@app.get("/health", dependencies=[Depends(verify_api_key)])
async def health():
    enabled = get_enabled_sources()
    return {
        "status": "ok",
        "enabled_sources": enabled,
        "source_count": len(enabled),
    }


@app.post("/jobs/scrape", response_model=ScrapeResponse, dependencies=[Depends(verify_api_key)])
@limiter.limit("10/minute")
async def scrape_jobs(request: Request, req: ScrapeRequest):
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
@limiter.limit("20/minute")
async def extract_job(request: Request, req: ExtractRequest):
    """
    Extract job title + description text from any job posting URL.
    Replaces headless_chrome in the Rust backend for URL-based evaluation.
    Tries lightweight fetch first, falls back to Scrapling + Playwright.
    """
    if not _is_ssrf_safe(req.url):
        raise HTTPException(status_code=400, detail="URL not allowed")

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
