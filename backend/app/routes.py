import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from slowapi import Limiter
from slowapi.util import get_remote_address

from . import config, url_utils
from .models import AnalyzeRequest, AnalyzeResponse
from .fetchers.github_fetcher import fetch_github_profile, GitHubFetchError
from .fetchers.leetcode_fetcher import fetch_leetcode_profile
from .fetchers.kaggle_fetcher import fetch_kaggle_profile
from .analysis.skill_engine import build_profile_summary
from .analysis.ai_client import generate_analysis, AIAnalysisError
from .reports.report_builder import build_report

router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.post("/analyze", response_model=AnalyzeResponse)
@limiter.limit(config.RATE_LIMIT)
async def analyze(request: Request, payload: AnalyzeRequest):
    gh_profile = url_utils.parse_github(payload.github_url)
    lc_profile = url_utils.parse_optional(payload.leetcode_url, url_utils.parse_leetcode)
    kg_profile = url_utils.parse_optional(payload.kaggle_url, url_utils.parse_kaggle)

    # --- Fetch real data from each platform (independent failures don't kill the whole request) ---
    try:
        github_data = await fetch_github_profile(gh_profile.username)
    except GitHubFetchError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    leetcode_data = await fetch_leetcode_profile(lc_profile.username) if lc_profile else None
    kaggle_data = await fetch_kaggle_profile(kg_profile.username) if kg_profile else None

    # --- Deterministic aggregation ---
    summary = build_profile_summary(github_data, leetcode_data, kaggle_data)

    # --- AI reasoning (Claude) ---
    try:
        ai_result = generate_analysis(summary)
    except AIAnalysisError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    # --- Report generation (HTML + PDF) ---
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
