"""
Fetches public HackerRank profile data via HTML scraping.

HackerRank has no official public API for user profiles. We scrape the
profile page to extract:
  - Problems solved by track/domain
  - Badges earned
  - Basic profile info

HackerRank profiles: https://www.hackerrank.com/{username}
"""
import re
from typing import Any, Dict

import httpx

from .. import config

_HR_PROFILE_URL = "https://www.hackerrank.com/{username}"
_HR_BADGES_URL = "https://www.hackerrank.com/rest/containers/users/{username}/badges"
_HR_PROFILE_JSON_URL = "https://www.hackerrank.com/rest/containers/users/{username}"


def _extract_profile_from_html(html: str, username: str) -> Dict[str, Any]:
    """Extract profile data from HackerRank profile page HTML."""
    result: Dict[str, Any] = {
        "available": True,
        "username": username,
        "problems_solved": 0,
        "total_solved": 0,
        "badges": [],
        "languages": [],
        "ranking": None,
        "streak": 0,
    }

    # Problems solved from profile page
    m = re.search(r'"total_count"\s*:\s*(\d+)', html)
    if m:
        result["problems_solved"] = int(m.group(1))
        result["total_solved"] = int(m.group(1))

    # Languages used
    lang_matches = re.findall(r'"name"\s*:\s*"([A-Za-z#]++)"', html)
    if lang_matches:
        seen = set()
        for lang in lang_matches:
            if lang not in seen and lang.lower() not in ("name", "type", "label"):
                seen.add(lang)
                result["languages"].append(lang)

    # Ranking
    m = re.search(r'"position"\s*:\s*(\d+)', html)
    if m:
        result["ranking"] = int(m.group(1))

    # Streak
    m = re.search(r'"current_streak"\s*:\s*(\d+)', html)
    if m:
        result["streak"] = int(m.group(1))

    # Badge names
    badge_matches = re.findall(r'"badge_name"\s*:\s*"([^"]+)"', html)
    result["badges"] = list(set(badge_matches))[:30]

    # Solved by language/domain from the page
    solved_sections = re.findall(
        r'"label"\s*:\s*"([^"]+)"[^}]*?"total_count"\s*:\s*(\d+)',
        html,
    )
    result["solved_by_domain"] = {label: int(count) for label, count in solved_sections}

    return result


async def fetch_hackerrank_profile(username: str) -> Dict[str, Any]:
    """Fetch HackerRank profile via JSON API + HTML scraping fallback."""
    headers = {
        "User-Agent": config.USER_AGENT,
        "Accept": "application/json, text/html",
    }

    # Strategy 1: Try the JSON REST endpoint
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                _HR_PROFILE_JSON_URL.format(username=username),
                headers={**headers, "Accept": "application/json"},
                timeout=config.REQUEST_TIMEOUT,
            )
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    model = data.get("models", [])
                    if model:
                        profile = model[0] if isinstance(model, list) else model
                        return {
                            "available": True,
                            "username": username,
                            "problems_solved": int(profile.get("total_count", 0) or 0),
                            "total_solved": int(profile.get("total_count", 0) or 0),
                            "badges": [],
                            "languages": [l.get("name", "") for l in profile.get("languages", []) if l.get("name")],
                            "ranking": profile.get("position"),
                            "streak": int(profile.get("current_streak", 0) or 0),
                            "solved_by_domain": {},
                        }
                except (KeyError, ValueError, TypeError):
                    pass
    except Exception:
        pass

    # Strategy 2: Try badges endpoint
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                _HR_BADGES_URL.format(username=username),
                headers={**headers, "Accept": "application/json"},
                timeout=config.REQUEST_TIMEOUT,
            )
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    badges_raw = data.get("badges") or data.get("models", [])
                    badges = []
                    for b in badges_raw or []:
                        name = b.get("badge_name") or b.get("name", "")
                        if name:
                            badges.append(name)
                    if badges:
                        return {
                            "available": True,
                            "username": username,
                            "problems_solved": 0,
                            "total_solved": 0,
                            "badges": badges[:30],
                            "languages": [],
                            "ranking": None,
                            "streak": 0,
                            "solved_by_domain": {},
                        }
                except (KeyError, ValueError):
                    pass
    except Exception:
        pass

    # Strategy 3: Scrape the profile page HTML
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                _HR_PROFILE_URL.format(username=username),
                headers={**headers, "Accept": "text/html"},
                timeout=config.REQUEST_TIMEOUT,
            )
            if resp.status_code == 200:
                return _extract_profile_from_html(resp.text, username)
            return {
                "available": False,
                "username": username,
                "reason": f"HackerRank profile not found (HTTP {resp.status_code})",
            }
    except Exception as exc:
        return {
            "available": False,
            "username": username,
            "reason": str(exc),
        }
