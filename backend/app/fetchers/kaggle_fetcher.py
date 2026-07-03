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


def _extract_json_blobs(html: str) -> List[dict]:
    blobs = []
    for match in _STATE_PUSH_RE.finditer(html):
        raw = match.group(1)
        try:
            blobs.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    return blobs


def _dig_first(blobs: List[dict], key: str):
    for blob in blobs:
        if isinstance(blob, dict) and key in blob:
            return blob[key]
    return None


async def _fetch_kaggle_profile_api(username: str) -> Dict[str, Any]:
    if not config.KAGGLE_USERNAME or not config.KAGGLE_KEY:
        return {
            "available": False,
            "username": username,
            "reason": "Kaggle API credentials missing (set KAGGLE_USERNAME and KAGGLE_KEY)",
        }

    headers = {"User-Agent": config.USER_AGENT, "Accept": "application/json"}
    url = f"{config.KAGGLE_API}/users/view/{username}"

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

    # Kaggle response field names can vary by endpoint version; probe common keys.
    followers = payload.get("followers")
    if followers is None:
        followers = payload.get("followersCount")

    performance_tier = (
        payload.get("performanceTier")
        or payload.get("tier")
        or payload.get("userTier")
    )

    return {
        "available": True,
        "username": username,
        "performance_tier": performance_tier,
        "followers": followers,
        "raw_profile_fields": list(payload.keys()) if isinstance(payload, dict) else [],
        "note": "Kaggle data fetched from the authenticated official API.",
    }


async def fetch_kaggle_profile(username: str) -> Dict[str, Any]:
    api_data = await _fetch_kaggle_profile_api(username)
    if api_data.get("available"):
        return api_data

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
        return {
            "available": False,
            "username": username,
            "reason": "Could not parse Kaggle profile page (layout may have changed or access was blocked)",
        }

    user_profile = _dig_first(blobs, "userProfile") or _dig_first(blobs, "profile") or {}

    # Best-effort extraction - Kaggle's internal field names shift over time,
    # so we probe a few plausible shapes rather than assuming one exact schema.
    tier = None
    followers = None
    for blob in blobs:
        if not isinstance(blob, dict):
            continue
        if tier is None:
            tier = blob.get("performanceTier") or blob.get("tier")
        if followers is None and "followerCount" in blob:
            followers = blob.get("followerCount")

    return {
        "available": True,
        "username": username,
        "performance_tier": tier,
        "followers": followers,
        "raw_profile_fields": list(user_profile.keys()) if isinstance(user_profile, dict) else [],
        "note": (
            "Kaggle data fetched via public-page fallback scraping because API "
            "token auth was unavailable or failed. Some fields may be unavailable."
        ),
    }
