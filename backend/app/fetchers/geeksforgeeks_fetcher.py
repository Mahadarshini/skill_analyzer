"""
Fetches public GeeksForGeeks profile data via HTML scraping.

Strategy:
1. Try the unofficial GFG API endpoint (fast, JSON)
2. Fall back to scraping the profile page HTML

GFG profiles: https://www.geeksforgeeks.org/user/{username}/
"""
import re
from typing import Any, Dict

import httpx

from .. import config

_GFG_API = "https://authapi.geeksforgeeks.org/api-get/user-profile-info/"
_GFG_PROFILE_URL = "https://www.geeksforgeeks.org/user/{username}/"


def _normalize_profile_url(username: str, profile_url: str | None = None) -> str:
    """Return the best URL to scrape for a GFG profile.

    Prefer the caller-provided URL so activity tabs and other profile views
    are preserved; fall back to the canonical /user/ path when no URL is
    available.
    """
    if profile_url:
        return profile_url
    return _GFG_PROFILE_URL.format(username=username)


def _extract_json_from_html(html: str, username: str) -> Dict[str, Any]:
    """Extract profile data from the GFG profile page HTML."""
    result: Dict[str, Any] = {
        "available": True,
        "username": username,
        "problems_solved": 0,
        "coding_score": 0,
        "institute_rank": None,
        "streak": 0,
        "max_streak": 0,
        "languages": [],
        "difficulty": {"School": 0, "Basic": 0, "Easy": 0, "Medium": 0, "Hard": 0},
        "badges": [],
        "certificates": [],
    }

    # Strategy 1: Extract from embedded JSON in HTML
    # Look for patterns like "total_problems_solved":28
    import json
    json_matches = re.findall(r'\{[^{}]*"total_problems_solved"[^{}]*\}', html)
    for jm in json_matches:
        try:
            data = json.loads(jm)
            if "total_problems_solved" in data:
                result["problems_solved"] = int(data.get("total_problems_solved", 0) or 0)
                result["coding_score"] = int(data.get("score", data.get("coding_score", 0)) or 0)
                ir = data.get("institute_rank")
                if ir and str(ir).isdigit():
                    result["institute_rank"] = int(ir)
                result["streak"] = int(data.get("pod_solved_current_streak", data.get("current_streak", 0)) or 0)
                result["max_streak"] = int(data.get("pod_solved_longest_streak", data.get("max_streak", 0)) or 0)
                break
        except (json.JSONDecodeError, ValueError):
            continue

    # Strategy 2: Fall back to regex patterns in HTML text
    if result["problems_solved"] == 0:
        # Total problems solved - matches "Problems Solved 003" or "Problems Solved 3"
        m = re.search(r'Problems Solved[^0-9]*([0-9,]+)', html)
        if m:
            result["problems_solved"] = int(m.group(1).replace(',', ''))

        # Coding score - matches "Coding Score 1234"
        m = re.search(r'Coding Score[^0-9]*([0-9,]+)', html)
        if m:
            result["coding_score"] = int(m.group(1).replace(',', ''))

        # Institute rank - matches "Institute Rank 123"
        m = re.search(r'Institute Rank[^0-9]*([0-9,]+)', html)
        if m:
            result["institute_rank"] = int(m.group(1).replace(',', ''))

        # Current streak - matches "Current Streak 5"
        m = re.search(r'Current Streak[^0-9]*([0-9]+)', html)
        if m:
            result["streak"] = int(m.group(1))

        # Max streak - matches "Max Streak 10"
        m = re.search(r'Max Streak[^0-9]*([0-9]+)', html)
        if m:
            result["max_streak"] = int(m.group(1))

    # Languages used - matches "Languages Used: Python, C++, Java"
    m = re.search(r'Languages Used[^:]*:\s*([^<\n]+)', html)
    if m:
        result["languages"] = [l.strip() for l in m.group(1).split(",") if l.strip()]

    # Difficulty breakdown - matches "School 1", "Basic 3", "Easy 2", "Medium 5", "Hard 0"
    for diff in ("School", "Basic", "Easy", "Medium", "Hard"):
        m = re.search(rf'{diff}[^0-9]*([0-9,]+)', html)
        if m:
            result["difficulty"][diff] = int(m.group(1).replace(',', ''))

    return result


async def fetch_geeksforgeeks_profile(username: str, profile_url: str | None = None) -> Dict[str, Any]:
    """Fetch GFG profile via API or HTML scraping."""
    headers = {
        "User-Agent": config.USER_AGENT,
        "Accept": "application/json, text/html",
    }

    # Strategy 1: Try the unofficial API
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                _GFG_API,
                params={"handle": username, "article_count": "false", "redirect": "true"},
                headers=headers,
                timeout=config.REQUEST_TIMEOUT,
            )
            if resp.status_code == 200:
                data = resp.json()
                if data and data.get("handle"):
                    return {
                        "available": True,
                        "username": username,
                        "problems_solved": int(data.get("solved_problem_count", 0) or 0),
                        "coding_score": int(data.get("score", 0) or 0),
                        "institute_rank": int(data.get("rank", 0) or 0) or None,
                        "streak": int(data.get("current_streak", 0) or 0),
                        "max_streak": int(data.get("max_streak", 0) or 0),
                        "languages": [l.strip() for l in (data.get("languages_used", "") or "").split(",") if l.strip()],
                        "difficulty": {
                            "School": int(data.get("school", 0) or 0),
                            "Basic": int(data.get("basic", 0) or 0),
                            "Easy": int(data.get("easy", 0) or 0),
                            "Medium": int(data.get("medium", 0) or 0),
                            "Hard": int(data.get("hard", 0) or 0),
                        },
                        "badges": [],
                        "certificates": [],
                    }
    except Exception:
        pass  # Fall through to HTML scraping

    # Strategy 2: Scrape the profile page
    try:
        async with httpx.AsyncClient(follow_redirects=True) as client:
            resp = await client.get(
                _normalize_profile_url(username, profile_url),
                headers={**headers, "Accept": "text/html"},
                timeout=config.REQUEST_TIMEOUT,
            )
            if resp.status_code == 200:
                return _extract_json_from_html(resp.text, username)
            return {
                "available": False,
                "username": username,
                "reason": f"GFG profile not found (HTTP {resp.status_code})",
            }
    except Exception as exc:
        return {
            "available": False,
            "username": username,
            "reason": str(exc),
        }
