"""Fetches Kaggle profile details via official API token auth.

Primary path: authenticated request to Kaggle API using `KAGGLE_USERNAME`
and `KAGGLE_KEY` from environment variables.

Fallback path: public profile-page scraping for compatibility when token
credentials are not configured.
"""
import json
import re
from typing import Any, Dict, List

import httpx

from .. import config

_STATE_PUSH_RE = re.compile(r"Kaggle\.State\.push\((\{.*?\})\);", re.DOTALL)
_NEXT_DATA_RE = re.compile(
    r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)
_TIER_LABELS = [
    "Competitions Grandmaster",
    "Datasets Grandmaster",
    "Code Grandmaster",
    "Discussion Grandmaster",
    "Notebooks Grandmaster",
    "Notebooks Legacy Grandmaster",
    "Competitions Expert",
    "Datasets Expert",
    "Code Expert",
    "Discussion Expert",
    "Notebooks Expert",
    "Competitions Master",
    "Datasets Master",
    "Code Master",
    "Discussion Master",
    "Notebooks Master",
    "Competitions Contributor",
    "Datasets Contributor",
    "Code Contributor",
    "Discussion Contributor",
    "Notebooks Contributor",
]

_ALIASES = {
    "display_name": ("displayName", "display_name", "fullName", "name"),
    "bio": ("bio", "userBio", "about", "description"),
    "country": ("country", "countryName", "location"),
    "tier": ("performanceTier", "tier", "userTier", "rankTier"),
    "followers": ("followers", "followersCount", "followerCount"),
    "following": ("following", "followingCount"),
    "join_date": ("joinDate", "joinedDate", "dateJoined", "createdAt", "creationDate"),
    "dataset_count": ("datasetCount", "datasetsCount", "totalDatasets"),
    "kernel_count": ("kernelCount", "kernelsCount", "notebookCount", "notebooksCount", "totalKernels", "totalNotebooks"),
    "competition_count": ("competitionCount", "competitionsCount", "totalCompetitions"),
    "discussion_count": ("discussionCount", "discussionsCount", "totalDiscussions"),
}


def _extract_json_blobs(html: str) -> List[dict]:
    blobs = []
    for match in _STATE_PUSH_RE.finditer(html):
        raw = match.group(1)
        try:
            blobs.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    next_match = _NEXT_DATA_RE.search(html)
    if next_match:
        try:
            blobs.append(json.loads(next_match.group(1)))
        except json.JSONDecodeError:
            pass
    return blobs


def _walk(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _first_value(blobs: List[dict], aliases: tuple[str, ...]):
    lowered = {alias.lower() for alias in aliases}
    for blob in blobs:
        for node in _walk(blob):
            for key, value in node.items():
                if key.lower() in lowered and value not in (None, "", []):
                    return value
    return None


def _html_to_text(html: str) -> str:
    text = re.sub(r"<script\b.*?</script>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<style\b.*?</style>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _coerce_int(value: Any):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        match = re.search(r"[0-9][0-9,]*", value)
        if match:
            return int(match.group(0).replace(",", ""))
    return None


def _first_text_match(text: str, patterns: List[str]):
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def _profile_meta(html: str, attr: str) -> str | None:
    pattern = rf'<meta[^>]+(?:name|property)=["\']{re.escape(attr)}["\'][^>]+content=["\']([^"\']+)["\']'
    match = re.search(pattern, html, flags=re.IGNORECASE)
    return match.group(1).strip() if match else None


def _medal_totals_from_text(text: str) -> Dict[str, int]:
    medals = {}
    for medal in ("Gold", "Silver", "Bronze"):
        value = _first_text_match(
            text,
            [
                rf"{medal}\s+Medals?\s*\(?([0-9,]+)\)?",
                rf"([0-9,]+)\s+{medal}\s+Medals?",
                rf"{medal}\s*\(?([0-9,]+)\)?",
            ],
        )
        medals[medal] = _coerce_int(value) or 0
    return medals


def _extract_public_profile_fields(html: str) -> Dict[str, Any]:
    text = _html_to_text(html)
    followers = _coerce_int(
        _first_text_match(
            text,
            [
                r"Followers\s*\(([0-9,]+)\)",
                r"([0-9,]+)\s+Followers",
                r"Followers\s+([0-9,]+)",
            ],
        )
    )
    following = _coerce_int(
        _first_text_match(text, [r"Following\s*\(([0-9,]+)\)", r"([0-9,]+)\s+Following"])
    )

    performance_tier = next((label for label in _TIER_LABELS if label in text), None)
    display_name = _profile_meta(html, "og:title")
    if display_name and " | Kaggle" in display_name:
        display_name = display_name.split(" | Kaggle", 1)[0].strip()
    bio = _profile_meta(html, "og:description") or _profile_meta(html, "description")

    dataset_count = _coerce_int(_first_text_match(text, [r"Datasets\s*\(([0-9,]+)\)", r"([0-9,]+)\s+Datasets"]))
    kernel_count = _coerce_int(
        _first_text_match(text, [r"Notebooks\s*\(([0-9,]+)\)", r"([0-9,]+)\s+Notebooks", r"Code\s*\(([0-9,]+)\)"])
    )
    competition_count = _coerce_int(
        _first_text_match(text, [r"Competitions\s*\(([0-9,]+)\)", r"([0-9,]+)\s+Competitions"])
    )
    discussion_count = _coerce_int(
        _first_text_match(text, [r"Discussions\s*\(([0-9,]+)\)", r"([0-9,]+)\s+Discussions"])
    )
    medal_totals = _medal_totals_from_text(text)

    raw_fields = []
    if followers is not None:
        raw_fields.append(f"followers={followers}")
    if following is not None:
        raw_fields.append(f"following={following}")
    if performance_tier:
        raw_fields.append(f"tier={performance_tier}")
    for label, value in (
        ("datasets", dataset_count),
        ("notebooks", kernel_count),
        ("competitions", competition_count),
        ("discussions", discussion_count),
    ):
        if value is not None:
            raw_fields.append(f"{label}={value}")

    return {
        "available": bool(raw_fields or display_name or bio),
        "display_name": display_name,
        "bio": bio,
        "followers": followers,
        "following": following,
        "dataset_count": dataset_count or 0,
        "kernel_count": kernel_count or 0,
        "competition_count": competition_count or 0,
        "discussion_count": discussion_count or 0,
        "medal_groups": [{"category": "Overall", **medal_totals}],
        "performance_tier": performance_tier,
        "tier": performance_tier,
        "raw_profile_fields": raw_fields,
    }


def _normalize_api_payload(username: str, payload: Dict[str, Any], note: str) -> Dict[str, Any]:
    blobs = [payload]
    medal_totals = {
        "Gold": _coerce_int(_first_value(blobs, ("goldMedals", "goldMedalCount", "gold"))) or 0,
        "Silver": _coerce_int(_first_value(blobs, ("silverMedals", "silverMedalCount", "silver"))) or 0,
        "Bronze": _coerce_int(_first_value(blobs, ("bronzeMedals", "bronzeMedalCount", "bronze"))) or 0,
    }
    datasets = _first_value(blobs, ("datasets", "topDatasets")) or []
    kernels = _first_value(blobs, ("kernels", "notebooks", "topKernels", "topNotebooks")) or []

    return {
        "available": True,
        "username": username,
        "display_name": _first_value(blobs, _ALIASES["display_name"]),
        "bio": _first_value(blobs, _ALIASES["bio"]),
        "country": _first_value(blobs, _ALIASES["country"]),
        "tier": _first_value(blobs, _ALIASES["tier"]),
        "performance_tier": _first_value(blobs, _ALIASES["tier"]),
        "followers": _coerce_int(_first_value(blobs, _ALIASES["followers"])),
        "following": _coerce_int(_first_value(blobs, _ALIASES["following"])),
        "join_date": _first_value(blobs, _ALIASES["join_date"]),
        "dataset_count": _coerce_int(_first_value(blobs, _ALIASES["dataset_count"])) or len(datasets),
        "kernel_count": _coerce_int(_first_value(blobs, _ALIASES["kernel_count"])) or len(kernels),
        "competition_count": _coerce_int(_first_value(blobs, _ALIASES["competition_count"])) or 0,
        "discussion_count": _coerce_int(_first_value(blobs, _ALIASES["discussion_count"])) or 0,
        "medal_groups": [{"category": "Overall", **medal_totals}],
        "datasets": datasets if isinstance(datasets, list) else [],
        "kernels": kernels if isinstance(kernels, list) else [],
        "raw_profile_fields": list(payload.keys()) if isinstance(payload, dict) else [],
        "note": note,
    }


async def _fetch_kaggle_profile_api(username: str) -> Dict[str, Any]:
    if not config.KAGGLE_USERNAME or not config.KAGGLE_KEY:
        return {
            "available": False,
            "username": username,
            "reason": "Kaggle API credentials missing (set KAGGLE_USERNAME and KAGGLE_KEY)",
        }

    headers = {"User-Agent": config.USER_AGENT, "Accept": "application/json"}
    url = f"{config.KAGGLE_API_BASE}/users/view/{username}"

    try:
        async with httpx.AsyncClient(follow_redirects=True) as client:
            resp = await client.get(
                url,
                headers=headers,
                auth=(config.KAGGLE_USERNAME, config.KAGGLE_KEY),
                timeout=config.REQUEST_TIMEOUT,
            )
            if resp.status_code == 404:
                return {"available": False, "username": username, "reason": "Kaggle user not found"}
            if resp.status_code in (401, 403):
                return {
                    "available": False,
                    "username": username,
                    "reason": "Kaggle API authentication failed (verify KAGGLE_USERNAME/KAGGLE_KEY)",
                }
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        return {"available": False, "username": username, "reason": f"Kaggle API fetch failed: {exc}"}

    return _normalize_api_payload(
        username,
        payload,
        "Kaggle data fetched from the authenticated official API.",
    )


async def fetch_kaggle_profile(username: str) -> Dict[str, Any]:
    api_data = await _fetch_kaggle_profile_api(username)
    if api_data.get("available"):
        return api_data
    api_reason = api_data.get("reason", "Unknown Kaggle API failure")

    # If API auth is unavailable/failed, keep legacy fallback to avoid hard failure.
    url = f"{config.KAGGLE_BASE}/{username}"
    headers = {"User-Agent": config.USER_AGENT, "Accept": "text/html"}

    try:
        async with httpx.AsyncClient(follow_redirects=True) as client:
            resp = await client.get(url, headers=headers, timeout=config.REQUEST_TIMEOUT)
            if resp.status_code == 404:
                return {"available": False, "username": username, "reason": "Kaggle user not found"}
            resp.raise_for_status()
            html = resp.text
    except Exception as exc:
        return {"available": False, "username": username, "reason": f"Fetch failed: {exc}"}

    blobs = _extract_json_blobs(html)
    if not blobs:
        public_data = _extract_public_profile_fields(html)
        if not public_data["available"]:
            return {
                "available": False,
                "username": username,
                "reason": (
                    f"Kaggle API failed: {api_reason}. "
                    "Fallback scraping also failed (layout may have changed or access was blocked)"
                ),
            }

        return {
            "available": True,
            "username": username,
            **public_data,
            "note": (
                "Kaggle data fetched via public-page text parsing because the API lookup "
                "did not return usable profile data. Some fields may be unavailable."
            ),
        }

    normalized = _normalize_api_payload(
        username,
        {"page": blobs},
        "Kaggle data fetched via embedded public-page JSON because API token auth was unavailable or failed. Some fields may be unavailable.",
    )
    if not any(
        normalized.get(key)
        for key in ("display_name", "bio", "tier", "followers", "dataset_count", "kernel_count", "competition_count")
    ):
        public_data = _extract_public_profile_fields(html)
        normalized.update({key: value for key, value in public_data.items() if value not in (None, "", [])})
    return normalized
