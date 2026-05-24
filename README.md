# career-dude-scraper

A lightweight Python microservice that scrapes jobs from multiple public sources and exposes them via a clean REST API. Built on [Scrapling](https://github.com/D4Vinci/Scrapling) + FastAPI.

Designed as a sidecar for [Career Dude](https://github.com/your-org/career-dude) but works standalone — any job board app can call it.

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
git clone https://github.com/your-org/career-dude-scraper
cd career-dude-scraper

pip install -r requirements.txt
playwright install chromium

cp .env.example .env
python main.py
```

API available at `http://localhost:8000`. Docs at `http://localhost:8000/docs`.

---

## Docker

```bash
docker compose up
```

Or single container:

```bash
docker build -t career-dude-scraper .
docker run -p 8000:8000 -e SCRAPER_API_KEY=secret career-dude-scraper
```

---

## API

### `GET /health`
```json
{ "status": "ok", "enabled_sources": ["remoteok", "weworkremotely"], "source_count": 6 }
```

### `POST /jobs/scrape`
```json
{
  "query": "senior backend engineer",
  "location": "remote",
  "sources": [],
  "max_per_source": 20
}
```
Returns:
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
Extract job description from any URL (replaces headless Chrome):
```json
{ "url": "https://boards.greenhouse.io/stripe/jobs/12345" }
```
Returns:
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

Edit `config.yaml` to enable/disable sources, adjust rate limits, or add custom sources with CSS selectors:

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

## Integration with Career Dude Backend

Add to `backend/.env`:
```env
SCRAPING_SERVICE_URL=http://localhost:8000
SCRAPING_SERVICE_KEY=your-secret-key
```

The Rust backend automatically calls:
- `POST /jobs/scrape` — during discovery scan (adds RemoteOK, WWR, HN, etc.)
- `POST /jobs/extract` — when evaluating a job URL (replaces headless Chrome)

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

## Adding a New Source

1. Create `scrapers/mysource.py` inheriting `BaseScraper`
2. Implement `async def scrape(self, query, location, max_results) -> list[Job]`
3. Register in `scrapers/__init__.py` → `SCRAPER_REGISTRY`
4. Add entry to `config.yaml` under `sources:`

See `scrapers/remoteok.py` for a simple API example or `scrapers/generic.py` for Scrapling-based scraping.

---

## License

MIT — free to use, modify, and deploy.
