"""
Fetches real public data for a LeetCode username via LeetCode's own public
GraphQL endpoint (the same one leetcode.com's frontend uses to render a
public profile page). No login/API key required for public profiles.

This is an unofficial endpoint - LeetCode can change or rate-limit it at
any time. We fail soft: on any error we return {"available": False, ...}
so the rest of the report still generates.
"""
from typing import Any, Dict

import httpx

from .. import config

_QUERY = """
query getUserProfile($username: String!) {
  matchedUser(username: $username) {
    username
    profile {
      realName
      ranking
      reputation
      starRating
    }
    submitStatsGlobal {
      acSubmissionNum { difficulty count }
    }
    tagProblemCounts {
      advanced { tagName problemsSolved }
      intermediate { tagName problemsSolved }
      fundamental { tagName problemsSolved }
    }
  }
  userContestRanking(username: $username) {
    attendedContestsCount
    rating
    globalRanking
    topPercentage
  }
}
"""


async def fetch_leetcode_profile(username: str) -> Dict[str, Any]:
    headers = {
        "Content-Type": "application/json",
        "User-Agent": config.USER_AGENT,
        "Referer": f"https://leetcode.com/u/{username}/",
    }
    payload = {"query": _QUERY, "variables": {"username": username}}

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                config.LEETCODE_GRAPHQL,
                json=payload,
                headers=headers,
                timeout=config.REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json().get("data", {})
    except Exception as exc:  # network error, non-200, malformed json, etc.
        return {"available": False, "username": username, "reason": str(exc)}

    matched = data.get("matchedUser")
    if not matched:
        return {"available": False, "username": username, "reason": "LeetCode user not found"}

    contest = data.get("userContestRanking") or {}

    return {
        "available": True,
        "username": username,
        "profile": matched.get("profile", {}),
        "submit_stats": matched.get("submitStatsGlobal", {}).get("acSubmissionNum", []),
        "tag_problem_counts": matched.get("tagProblemCounts", {}),
        "contest": {
            "attended": contest.get("attendedContestsCount"),
            "rating": contest.get("rating"),
            "global_ranking": contest.get("globalRanking"),
            "top_percentage": contest.get("topPercentage"),
        },
    }
