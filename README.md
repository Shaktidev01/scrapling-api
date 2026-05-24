# scrapling-api

**Language:** Python 3.11+  
**Stack:** FastAPI · Scrapling · Playwright · httpx · feedparser

A lightweight REST API that wraps [Scrapling](https://github.com/D4Vinci/Scrapling) — turning it into a general-purpose web scraping microservice. Built for job discovery but works for any scraping use case via configurable CSS selectors.

Designed as a drop-in sidecar for [Career Dude](https://github.com/Shaktidev01/career-dude) but fully standalone. Any application can call it.

---

## What it does

Exposes three endpoints:

| Endpoint | Description |
|----------|-------------|
| `GET /health` | Status + enabled sources list |
| `POST /jobs/scrape` | Scrape jobs from multiple sources concurrently |
| `POST /jobs/extract` | Extract structured text from any URL |

---

## Sources (all free, no API keys needed)

| Source | Type | Coverage |
|--------|------|----------|
| RemoteOK | JSON API | Remote tech jobs globally |
| WeWorkRemotely | RSS | Remote engineering jobs |
| Arbeitnow | JSON API | EU + remote jobs |
| HN Who's Hiring | HN Algolia API | Startup jobs (monthly thread) |
| The Muse | JSON API | US + remote, company-focused |
| Remotive | API + Scrapling fallback | Remote-only, 20+ categories |
| Generic | Scrapling + Playwright | Any site via config selectors |

---

## Quick Start

```bash
git clone https://github.com/Shaktidev01/scrapling-api
cd scrapling-api

pip install -r requirements.txt
playwright install chromium

cp .env.example .env
python main.py
```

API available at `http://localhost:8000`. Interactive docs at `http://localhost:8000/docs`.

---

## Docker

```bash
docker compose up
```

Or single container:

```bash
docker build -t scrapling-api .
docker run -p 8000:8000 -e SCRAPER_API_KEY=secret scrapling-api
```

---

## API Reference

### `GET /health`
```json
{ "status": "ok", "enabled_sources": ["remoteok", "weworkremotely"], "source_count": 6 }
```

### `POST /jobs/scrape`

Scrape jobs from configured sources concurrently.

```json
{
  "query": "senior backend engineer",
  "location": "remote",
  "sources": [],
  "max_per_source": 20
}
```

Response:
```json
{
  "jobs": [
    {
      "title": "Senior Rust Engineer",
      "company": "Acme Corp",
      "location": "Remote",
      "salary_min": null,
      "salary_max": null,
      "description": "...",
      "url": "https://remoteok.com/...",
      "source": "RemoteOK",
      "tags": ["rust", "backend"]
    }
  ],
  "sources_used": ["remoteok", "weworkremotely"],
  "total": 42
}
```

### `POST /jobs/extract`

Extract job description from any URL. Uses lightweight httpx first, falls back to Playwright for JS-heavy pages.

```json
{ "url": "https://boards.greenhouse.io/stripe/jobs/12345" }
```

Response:
```json
{
  "url": "...",
  "title": "Senior Engineer",
  "company": "Stripe",
  "description": "Full job description text...",
  "success": true
}
```

---

## Configuration

Edit `config.yaml` to enable/disable sources, adjust rate limits, or add custom scrapers with CSS selectors:

```yaml
sources:
  my_job_board:
    enabled: true
    type: scrapling
    url: "https://myjobboard.com/jobs"
    javascript: true       # use Playwright for JS-rendered pages
    selectors:
      job_card: "div.job-listing"
      title: "h2.title"
      company: ".company-name"
      location: ".location"
      url: "a.apply-link"
    rate_limit_secs: 5
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SCRAPER_API_KEY` | (empty) | Shared secret for `X-API-Key` header. Empty = no auth (dev only). |
| `SCRAPER_CONFIG` | `config.yaml` | Path to config file |
| `ALLOWED_ORIGINS` | `http://localhost:3001` | CORS allowed origins (comma-separated) |
| `PORT` | `8000` | Listen port |
| `DEV` | `false` | Enable auto-reload |

---

## Integration with Career Dude

Add to `backend/.env`:
```env
SCRAPING_SERVICE_URL=http://localhost:8000
SCRAPING_SERVICE_KEY=your-secret-key
```

The Rust backend calls:
- `POST /jobs/scrape` — during Smart Discovery scan
- `POST /jobs/extract` — when evaluating a job URL (replaces headless Chrome)

---

## Adding a New Source

1. Create `scrapers/mysource.py` inheriting `BaseScraper`
2. Implement `async def scrape(self, query, location, max_results) -> list[Job]`
3. Register in `scrapers/__init__.py` → `SCRAPER_REGISTRY`
4. Add entry to `config.yaml` under `sources:`

See `scrapers/remoteok.py` for a JSON API example or `scrapers/generic.py` for Scrapling-based scraping.

---

## Tech Stack

- **[FastAPI](https://fastapi.tiangolo.com/)** — async REST API framework
- **[Scrapling](https://github.com/D4Vinci/Scrapling)** — stealth web scraping with auto-adapting selectors
- **[Playwright](https://playwright.dev/python/)** — headless browser for JS-heavy pages
- **[httpx](https://www.python-httpx.org/)** — async HTTP client for JSON/RSS APIs
- **[feedparser](https://feedparser.readthedocs.io/)** — RSS/Atom feed parsing
- **Python 3.11+**

---

## License

MIT — free to use, modify, and deploy.
