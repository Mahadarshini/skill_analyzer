import logging
import asyncio
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from . import config
from .routes import router, limiter
from .url_utils import InvalidProfileURL

log = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

app = FastAPI(
    title="DeveloperDNA AI",
    description="Understand a developer beyond their resume.",
    version="2.0.0",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(InvalidProfileURL)
async def invalid_url_handler(request: Request, exc: InvalidProfileURL):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


app.include_router(router, prefix="/api")

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    async def serve_frontend():
        return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.on_event("startup")
async def _startup():
    """Load student roster from Excel and optionally pre-generate uncached reports."""
    from .students import load_students_from_excel, save_students_registry, load_students_registry
    from . import cache

    # Load students from Excel
    students = load_students_from_excel()
    if students:
        save_students_registry(students)
        log.info("Loaded %d students from Excel", len(students))
    else:
        students = load_students_registry()
        log.info("Using existing registry (%d students)", len(students))

    # Background: pre-generate reports for students without cached data
    if students and config.PREGENERATE_ON_STARTUP:
        asyncio.create_task(_pregenerate_reports(students))


async def _pregenerate_reports(students: list) -> None:
    """Generate reports for all students that aren't cached yet."""
    from . import cache
    from .fetchers.github_fetcher import fetch_github_profile, GitHubFetchError
    from .fetchers.leetcode_fetcher import fetch_leetcode_profile
    from .fetchers.kaggle_fetcher import fetch_kaggle_profile
    from .fetchers.geeksforgeeks_fetcher import fetch_geeksforgeeks_profile
    from .analysis.skill_engine import build_profile_summary
    from .analysis.ai_client import generate_analysis
    from .reports.report_builder import build_report
    from .students import update_student, _extract_username
    import datetime as dt

    log.info("Starting background pre-generation for uncached students...")
    generated = 0

    for s in students:
        sid = s["id"]
        if cache.has_full_cache(sid):
            continue

        log.info("Pre-generating report for %s...", s["name"])
        try:
            # Parse and normalize URLs
            github_url = s.get("github") or ""
            if github_url and not github_url.startswith("http"):
                github_url = f"https://github.com/{github_url}"
            leetcode_url = s.get("leetcode")
            if leetcode_url and not leetcode_url.startswith("http"):
                leetcode_url = f"https://leetcode.com/{leetcode_url}/"
            kaggle_url = s.get("kaggle")
            if kaggle_url and not kaggle_url.startswith("http"):
                kaggle_url = f"https://www.kaggle.com/{kaggle_url}"
            geeksforgeeks_url = s.get("geeksforgeeks")
            if geeksforgeeks_url and not geeksforgeeks_url.startswith("http"):
                geeksforgeeks_url = f"https://www.geeksforgeeks.org/user/{geeksforgeeks_url}/"

            # Fetch
            gh_data = await fetch_github_profile(_extract_username(github_url, "github"))
            lc_data = await fetch_leetcode_profile(_extract_username(leetcode_url, "leetcode")) if leetcode_url else None
            kg_data = await fetch_kaggle_profile(_extract_username(kaggle_url, "kaggle")) if kaggle_url else None
            gfg_data = await fetch_geeksforgeeks_profile(_extract_username(geeksforgeeks_url, "geeksforgeeks")) if geeksforgeeks_url else None

            # Aggregate
            summary = build_profile_summary(gh_data, lc_data, kg_data, None, gfg_data)
            cache.put(sid, "summary", summary)

            # AI
            ai_result = generate_analysis(summary)
            cache.put(sid, "ai", ai_result)

            # Report
            report_paths = build_report(sid, summary, ai_result)
            html_path = report_paths.get("html_path")
            if html_path:
                html_content = Path(html_path).read_text(encoding="utf-8")
                cache.put_html(sid, html_content)

            update_student(sid, report_ready=True,
                          last_updated=dt.datetime.utcnow().isoformat() + "Z",
                          overall_score=ai_result.get("overall_engineering_score", {}).get("value"))
            generated += 1
            log.info("Done: %s (score: %s)", s["name"],
                     ai_result.get("overall_engineering_score", {}).get("value", "?"))

        except Exception as e:
            log.warning("Pre-generation failed for %s: %s", s["name"], e)

    log.info("Pre-generation complete: %d/%d reports generated", generated, len(students))
