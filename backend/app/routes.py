import uuid
import logging
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Request, BackgroundTasks
from fastapi.responses import FileResponse
from slowapi import Limiter
from slowapi.util import get_remote_address

from . import config, url_utils, cache
from .models import AnalyzeRequest, AnalyzeResponse, Student, StudentReportResponse
from .students import (
    load_students_from_excel,
    load_students_registry,
    save_students_registry,
    update_student,
    _extract_username,
)
from .fetchers.github_fetcher import fetch_github_profile, GitHubFetchError
from .fetchers.leetcode_fetcher import fetch_leetcode_profile
from .fetchers.kaggle_fetcher import fetch_kaggle_profile
from .fetchers.hackerrank_fetcher import fetch_hackerrank_profile
from .fetchers.geeksforgeeks_fetcher import fetch_geeksforgeeks_profile
from .analysis.skill_engine import build_profile_summary
from .analysis.ai_client import generate_analysis, AIAnalysisError
from .reports.report_builder import build_report

log = logging.getLogger(__name__)

router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


def _cache_is_missing_requested_platforms(student_data: dict, cached_summary: Optional[dict]) -> bool:
    """Force regeneration when the student has a platform URL that is absent from cache."""
    if not cached_summary:
        return True

    if student_data.get("geeksforgeeks") and not cached_summary.get("geeksforgeeks"):
        return True

    return False


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
@router.get("/health")
async def health():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Student roster
# ---------------------------------------------------------------------------
@router.get("/students", response_model=List[Student])
async def list_students():
    """Return all students from the registry."""
    students = load_students_registry()
    if not students:
        # First load from Excel
        students = load_students_from_excel()
        if students:
            save_students_registry(students)
    return [Student(**s) for s in students]


@router.get("/students/{student_id}", response_model=StudentReportResponse)
async def get_student_report(student_id: str):
    """Get a student's full report data (from cache or generate fresh)."""
    students = load_students_registry()
    student_data = next((s for s in students if s["id"] == student_id), None)
    if not student_data:
        raise HTTPException(status_code=404, detail=f"Student '{student_id}' not found")

    student = Student(**student_data)

    # Check cache
    cached_summary = cache.get(student_id, "summary")
    cached_ai = cache.get(student_id, "ai")

    if cached_summary and cached_ai and not _cache_is_missing_requested_platforms(student_data, cached_summary):
        warnings = cached_summary.get("warnings", [])
        html_url = f"/api/students/{student_id}/html"
        pdf_url = f"/api/students/{student_id}/pdf"
        return StudentReportResponse(
            student=student,
            summary=cached_summary,
            ai=cached_ai,
            warnings=warnings,
            html_url=html_url,
            pdf_url=pdf_url,
        )

    # Generate fresh report
    return await _generate_student_report(student_data)


@router.post("/students/{student_id}/regenerate", response_model=StudentReportResponse)
@limiter.limit(config.RATE_LIMIT)
async def regenerate_student_report(request: Request, student_id: str):
    """Force re-analysis for a student (busts cache)."""
    cache.invalidate(student_id)

    students = load_students_registry()
    student_data = next((s for s in students if s["id"] == student_id), None)
    if not student_data:
        raise HTTPException(status_code=404, detail=f"Student '{student_id}' not found")

    return await _generate_student_report(student_data)


@router.get("/students/{student_id}/html")
async def get_student_html(student_id: str):
    """Serve cached HTML report."""
    html = cache.get_html(student_id)
    if html:
        from fastapi.responses import HTMLResponse
        return HTMLResponse(content=html)
    raise HTTPException(status_code=404, detail="Report not generated yet")


@router.get("/students/{student_id}/pdf")
async def get_student_pdf(student_id: str):
    """Serve cached PDF report."""
    pdf_path = cache.get_pdf(student_id)
    if pdf_path:
        return FileResponse(pdf_path, media_type="application/pdf",
                            filename=f"developerdna-{student_id}.pdf")
    raise HTTPException(status_code=404, detail="PDF not generated yet")


# ---------------------------------------------------------------------------
# Core analysis pipeline
# ---------------------------------------------------------------------------
async def _generate_student_report(student_data: dict) -> StudentReportResponse:
    """Full pipeline: fetch -> aggregate -> AI -> report, with cache writes."""
    student_id = student_data["id"]
    warnings: List[str] = []

    # Parse URLs — accept raw URLs or usernames from the Excel sheet
    github_url = student_data.get("github", "")
    leetcode_url = student_data.get("leetcode")
    kaggle_url = student_data.get("kaggle")
    hackerrank_url = student_data.get("hackerrank")
    geeksforgeeks_url = student_data.get("geeksforgeeks")

    # Normalize: if value doesn't look like a URL, construct one
    if github_url and not github_url.startswith("http"):
        github_url = f"https://github.com/{github_url}"
    if leetcode_url and not leetcode_url.startswith("http"):
        leetcode_url = f"https://leetcode.com/{leetcode_url}/"
    if kaggle_url and not kaggle_url.startswith("http"):
        kaggle_url = f"https://www.kaggle.com/{kaggle_url}"
    if hackerrank_url and not hackerrank_url.startswith("http"):
        hackerrank_url = f"https://www.hackerrank.com/{hackerrank_url}"
    if geeksforgeeks_url and not geeksforgeeks_url.startswith("http"):
        geeksforgeeks_url = f"https://www.geeksforgeeks.org/user/{geeksforgeeks_url}/"

    # Fetch GitHub (required)
    gh_username = _extract_username(github_url, "github")
    try:
        github_data = await fetch_github_profile(gh_username)
    except GitHubFetchError as exc:
        raise HTTPException(status_code=502, detail=f"GitHub fetch failed for {gh_username}: {exc}")
    cache.put(student_id, "github", github_data)

    # Fetch LeetCode (optional)
    leetcode_data = None
    if leetcode_url:
        lc_username = _extract_username(leetcode_url, "leetcode")
        leetcode_data = await fetch_leetcode_profile(lc_username)
        if leetcode_data and leetcode_data.get("available"):
            cache.put(student_id, "leetcode", leetcode_data)
        else:
            warnings.append(f"LeetCode data unavailable for {lc_username}")

    # Fetch Kaggle (optional)
    kaggle_data = None
    if kaggle_url:
        kg_username = _extract_username(kaggle_url, "kaggle")
        kaggle_data = await fetch_kaggle_profile(kg_username)
        if kaggle_data and kaggle_data.get("available"):
            cache.put(student_id, "kaggle", kaggle_data)
        else:
            warnings.append(f"Kaggle data unavailable for {kg_username}")

    # Fetch HackerRank (optional)
    hackerrank_data = None
    if hackerrank_url:
        hr_username = _extract_username(hackerrank_url, "hackerrank")
        hackerrank_data = await fetch_hackerrank_profile(hr_username)
        if hackerrank_data and hackerrank_data.get("available"):
            cache.put(student_id, "hackerrank", hackerrank_data)
        else:
            warnings.append(f"HackerRank data unavailable for {hr_username}")

    # Fetch GeeksForGeeks (optional)
    geeksforgeeks_data = None
    if geeksforgeeks_url:
        gfg_username = _extract_username(geeksforgeeks_url, "geeksforgeeks")
        geeksforgeeks_data = await fetch_geeksforgeeks_profile(gfg_username)
        if geeksforgeeks_data and geeksforgeeks_data.get("available"):
            cache.put(student_id, "geeksforgeeks", geeksforgeeks_data)
        else:
            warnings.append(f"GeeksForGeeks data unavailable for {gfg_username}")

    # Deterministic aggregation
    summary = build_profile_summary(
        github_data, leetcode_data, kaggle_data,
        hackerrank_data, geeksforgeeks_data,
    )
    cache.put(student_id, "summary", summary)

    # AI reasoning
    try:
        ai_result = generate_analysis(summary)
    except AIAnalysisError as exc:
        raise HTTPException(status_code=502, detail=f"AI analysis failed: {exc}")
    cache.put(student_id, "ai", ai_result)

    # Build HTML + PDF report
    report_id = student_id
    report_paths = build_report(report_id, summary, ai_result)

    # Write HTML to cache
    html_path = report_paths.get("html_path")
    if html_path:
        import pathlib
        html_content = pathlib.Path(html_path).read_text(encoding="utf-8")
        cache.put_html(student_id, html_content)

    # Update student registry with score + timestamp
    import datetime as dt
    update_student(
        student_id,
        report_ready=True,
        last_updated=dt.datetime.utcnow().isoformat() + "Z",
        overall_score=ai_result.get("overall_engineering_score", {}).get("value"),
    )

    return StudentReportResponse(
        student=Student(**(next((s for s in load_students_registry() if s["id"] == student_id), student_data))),
        summary=summary,
        ai=ai_result,
        warnings=summary.get("warnings", []),
        html_url=f"/api/students/{student_id}/html",
        pdf_url=f"/api/students/{student_id}/pdf",
    )


# ---------------------------------------------------------------------------
# Legacy single-analyze endpoint (kept for backwards compatibility)
# ---------------------------------------------------------------------------
@router.post("/analyze", response_model=AnalyzeResponse)
@limiter.limit(config.RATE_LIMIT)
async def analyze(request: Request, payload: AnalyzeRequest):
    gh_profile = url_utils.parse_github(payload.github_url)
    lc_profile = url_utils.parse_optional(payload.leetcode_url, url_utils.parse_leetcode)
    kg_profile = url_utils.parse_optional(payload.kaggle_url, url_utils.parse_kaggle)
    hr_profile = url_utils.parse_optional(payload.hackerrank_url, url_utils.parse_hackerrank)
    gfg_profile = url_utils.parse_optional(payload.geeksforgeeks_url, url_utils.parse_geeksforgeeks)

    try:
        github_data = await fetch_github_profile(gh_profile.username)
    except GitHubFetchError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    leetcode_data = await fetch_leetcode_profile(lc_profile.username) if lc_profile else None
    kaggle_data = await fetch_kaggle_profile(kg_profile.username) if kg_profile else None
    hackerrank_data = await fetch_hackerrank_profile(hr_profile.username) if hr_profile else None
    geeksforgeeks_data = await fetch_geeksforgeeks_profile(gfg_profile.username) if gfg_profile else None

    summary = build_profile_summary(
        github_data, leetcode_data, kaggle_data,
        hackerrank_data, geeksforgeeks_data,
    )

    try:
        ai_result = generate_analysis(summary)
    except AIAnalysisError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    report_id = uuid.uuid4().hex[:12]
    build_report(report_id, summary, ai_result)

    return AnalyzeResponse(
        report_id=report_id,
        html_url=f"/api/reports/{report_id}/html",
        pdf_url=f"/api/reports/{report_id}/pdf",
        warnings=summary.get("warnings", []),
        summary=summary,
        ai=ai_result,
    )


@router.get("/reports/{report_id}/html")
async def get_report_html(report_id: str):
    path = config.REPORTS_DIR / f"{report_id}.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Report not found")
    return FileResponse(path, media_type="text/html")


@router.get("/reports/{report_id}/pdf")
async def get_report_pdf(report_id: str):
    path = config.REPORTS_DIR / f"{report_id}.pdf"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Report not found")
    return FileResponse(path, media_type="application/pdf", filename=f"developerdna-{report_id}.pdf")
