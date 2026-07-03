# DeveloperDNA AI

> Understand a developer beyond their resume.

A web app that takes a developer's public **GitHub**, **LeetCode**, and **Kaggle**
profile links, pulls their real public activity, and uses Groq (Llama 3.3 70B) to generate an evidence-grounded
skill report — HTML (viewable in-browser) and matching PDF (downloadable).

This is a real, working MVP: every data point in the report traces back to something actually
fetched from these platforms. Nothing is hard-coded or faked. The scope below is intentionally
focused rather than trying to cover every idea from an original wishlist — see **Limitations /
What's not included** for what would come next.

---

## How it works

```
User pastes URLs
      │
      ▼
┌─────────────────────────────────────────────────────────┐
│ 1. Fetch real data (concurrently, independent failures)  │
│    • GitHub REST API   → repos, languages, stars, READMEs│
│    • LeetCode GraphQL  → problems solved, topic tags     │
│    • Kaggle API        → profile details (token auth)      │
├─────────────────────────────────────────────────────────┤
│ 2. Deterministic aggregation (skill_engine.py)            │
│    language %, framework/tool keyword detection,          │
│    DSA topic strength, repo maturity heuristics            │
├─────────────────────────────────────────────────────────┤
│ 3. AI reasoning (ai_client.py → Groq)                       │
│    Groq receives ONLY the structured evidence above and     │
│    returns skill scores + reasons, strengths/weaknesses,   │
│    career fit, interview readiness, learning roadmap        │
├─────────────────────────────────────────────────────────┤
│ 4. Report rendering (report_builder.py)                    │
│    Charts rendered server-side as PNGs (matplotlib) so      │
│    HTML and PDF (WeasyPrint) look pixel-identical            │
└─────────────────────────────────────────────────────────┘
```

Every AI-written claim in the report is grounded in the structured evidence handed to the model —
the prompt explicitly instructs it not to guess when evidence is thin.

## Project structure

```
developerdna/
├── backend/
│   ├── app/
│   │   ├── main.py                 FastAPI app entrypoint
│   │   ├── routes.py                /api/analyze, /api/reports/*
│   │   ├── config.py                env-driven settings
│   │   ├── models.py                pydantic request/response schemas
│   │   ├── url_utils.py             URL validation + SSRF guard
│   │   ├── fetchers/
│   │   │   ├── github_fetcher.py    real GitHub REST API calls
│   │   │   ├── leetcode_fetcher.py  real LeetCode public GraphQL calls
│   │   │   └── kaggle_fetcher.py    Kaggle API + fallback scraper
│   │   ├── analysis/
│   │   │   ├── taxonomy.py          keyword taxonomy (frameworks, DSA topics, ML domains)
│   │   │   ├── skill_engine.py      deterministic aggregation of raw data
│   │   │   └── ai_client.py         Groq prompt + call + JSON parsing
│   │   └── reports/
│   │       ├── charts.py            matplotlib chart generation (base64 PNG)
│   │       ├── report_builder.py    renders Jinja2 template → HTML + PDF
│   │       └── templates/report.html.jinja
│   ├── tests/                       real unit tests (18 passing)
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── index.html                   single-page UI (Tailwind, no build step)
│   └── app.js
├── docker-compose.yml
├── .env.example
└── README.md
```

## Setup

### 1. Get a Groq API key
Create one at https://console.groq.com/keys — this powers the actual reasoning layer.

### 2. (Recommended) Get a GitHub token
Unauthenticated GitHub API calls are capped at 60/hour, which you'll hit fast. A token with
**no scopes** (public data only) raises that to 5000/hour: https://github.com/settings/tokens

### 3. Configure environment
```bash
cp .env.example .env
# then edit .env and set GROQ_API_KEY (and ideally GITHUB_TOKEN + Kaggle token)
```

### 4. (Optional) Add Kaggle API token
Create/download your Kaggle token from https://www.kaggle.com/settings/account,
then set these in `.env`:

```bash
KAGGLE_USERNAME=your_kaggle_username
KAGGLE_KEY=your_kaggle_api_key
```

### 5. Run with Docker (recommended)
```bash
docker compose up --build
```
Then open **http://localhost:8000**.

### 6. Or run locally without Docker
```bash
cd backend
pip install -r requirements.txt
# WeasyPrint (PDF export) needs system libraries:
#   Ubuntu/Debian: sudo apt-get install libpango-1.0-0 libpangocairo-1.0-0 libcairo2 libgdk-pixbuf2.0-0
#   macOS: brew install pango cairo gdk-pixbuf
export GROQ_API_KEY=gsk_...
export GITHUB_TOKEN=ghp_...
export KAGGLE_USERNAME=your_kaggle_username
export KAGGLE_KEY=your_kaggle_api_key
uvicorn app.main:app --reload --port 8000
```
Then open **http://localhost:8000**.

## Running tests
```bash
cd backend
pytest tests/ -v
```
18 tests covering URL validation (including SSRF guards), framework/tool detection, repo
maturity heuristics, and DSA topic strength scoring.

## API

`POST /api/analyze`
```json
{
  "github_url": "https://github.com/someuser",
  "leetcode_url": "https://leetcode.com/u/someuser",
  "kaggle_url": "https://www.kaggle.com/someuser"
}
```
→ `{"report_id": "...", "html_url": "...", "pdf_url": "...", "summary": {...}, "ai": {...}}`

`GET /api/reports/{id}/html` — the rendered report
`GET /api/reports/{id}/pdf` — downloadable PDF
Interactive docs at `/docs` (Swagger UI, auto-generated by FastAPI).

## Limitations / what's not included

Built and honest about scope, rather than faking coverage of things it doesn't actually do:

- **Kaggle API requires token credentials.** For reliable Kaggle extraction, set
  `KAGGLE_USERNAME` + `KAGGLE_KEY`. If missing/invalid, the app falls back to best-effort
  public profile scraping and may return partial Kaggle data.
- **LeetCode uses an unofficial public GraphQL endpoint.** It's the same one leetcode.com's own
  frontend uses for public profiles, but it isn't a documented/stable public API.
- **No user accounts, saved report history, or job-description matching.** Each analysis is a
  one-off session; reports persist on disk by ID but aren't tied to a logged-in user.
- **No AI chat / interview simulator / developer comparison / leaderboard** — natural next
  features on top of this core, not built in this pass.
- **No OAuth.** Only public data is read, so no login is required from the person being analyzed.
- **Rate limited to 8 analyses/hour per IP by default** (`RATE_LIMIT` in `.env`) to protect your
  Groq API spend — raise it if you're running this for yourself locally.

## Extending

- **Tune Kaggle extraction**: `fetchers/kaggle_fetcher.py` first uses the official Kaggle API and
  then falls back to scraping only if API auth is unavailable.
- **Swap Groq for another provider**: only `analysis/ai_client.py` needs to change; the rest of
  the pipeline is provider-agnostic since it just consumes a JSON dict back.
- **Add resume/portfolio parsing**: add a fetcher that accepts a PDF upload or a URL, extract
  text, feed it into `skill_engine.build_profile_summary` alongside the other sources.
