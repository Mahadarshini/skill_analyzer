"""
Fetches real public data from the GitHub REST API for a given username.
No auth required for public data, but GITHUB_TOKEN (if set) raises the
rate limit from 60/hr to 5000/hr and is strongly recommended.
"""
import asyncio
import base64
from typing import Any, Dict, List, Optional

import httpx

from .. import config


class GitHubFetchError(Exception):
    pass


def _headers() -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": config.USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if config.GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {config.GITHUB_TOKEN}"
    return headers


async def _get(client: httpx.AsyncClient, url: str, params: Optional[dict] = None):
    resp = await client.get(url, params=params, headers=_headers(), timeout=config.REQUEST_TIMEOUT)
    if resp.status_code == 404:
        raise GitHubFetchError("GitHub user not found")
    if resp.status_code == 403:
        raise GitHubFetchError(
            "GitHub API rate limit hit. Set GITHUB_TOKEN in .env to raise the limit."
        )
    resp.raise_for_status()
    return resp.json()


async def _fetch_all_repos(client: httpx.AsyncClient, username: str) -> List[dict]:
    repos: List[dict] = []
    page = 1
    while len(repos) < config.MAX_REPOS_FETCHED:
        batch = await _get(
            client,
            f"{config.GITHUB_API}/users/{username}/repos",
            params={"per_page": 100, "page": page, "sort": "updated", "type": "owner"},
        )
        if not batch:
            break
        repos.extend(batch)
        page += 1
        if len(batch) < 100:
            break
    return repos[: config.MAX_REPOS_FETCHED]


async def _fetch_languages(client: httpx.AsyncClient, full_name: str) -> Dict[str, int]:
    try:
        return await _get(client, f"{config.GITHUB_API}/repos/{full_name}/languages")
    except Exception:
        return {}


async def _fetch_readme(client: httpx.AsyncClient, full_name: str) -> str:
    try:
        data = await _get(client, f"{config.GITHUB_API}/repos/{full_name}/readme")
        content = data.get("content", "")
        if not content:
            return ""
        decoded = base64.b64decode(content).decode("utf-8", errors="ignore")
        return decoded[:4000]
    except Exception:
        return ""


async def _fetch_root_contents(client: httpx.AsyncClient, full_name: str) -> List[str]:
    try:
        data = await _get(client, f"{config.GITHUB_API}/repos/{full_name}/contents/")
        if isinstance(data, list):
            return [item.get("name", "") for item in data]
    except Exception:
        pass
    return []


async def fetch_github_profile(username: str) -> Dict[str, Any]:
    async with httpx.AsyncClient() as client:
        user = await _get(client, f"{config.GITHUB_API}/users/{username}")
        repos = await _fetch_all_repos(client, username)

        # Rank repos by a simple "importance" score to decide which get deep analysis
        def importance(r: dict) -> int:
            return (r.get("stargazers_count", 0) * 3) + r.get("forks_count", 0)

        non_forks = [r for r in repos if not r.get("fork")]
        top_repos = sorted(non_forks, key=importance, reverse=True)[: config.MAX_REPOS_DEEP_ANALYZED]

        # Deep-fetch languages, README, and root file listing for top repos concurrently
        async def enrich(repo: dict) -> dict:
            full_name = repo["full_name"]
            languages, readme, root_files = await asyncio.gather(
                _fetch_languages(client, full_name),
                _fetch_readme(client, full_name),
                _fetch_root_contents(client, full_name),
            )
            repo["_languages"] = languages
            repo["_readme_excerpt"] = readme
            repo["_root_files"] = root_files
            return repo

        enriched_top = await asyncio.gather(*[enrich(r) for r in top_repos])
        enriched_by_name = {r["full_name"]: r for r in enriched_top}
        repos = [enriched_by_name.get(r["full_name"], r) for r in repos]

        return {
            "username": username,
            "profile": {
                "name": user.get("name") or username,
                "avatar_url": user.get("avatar_url"),
                "bio": user.get("bio"),
                "company": user.get("company"),
                "location": user.get("location"),
                "public_repos": user.get("public_repos", 0),
                "followers": user.get("followers", 0),
                "following": user.get("following", 0),
                "created_at": user.get("created_at"),
                "blog": user.get("blog"),
            },
            "repos": repos,
            "repo_count_fetched": len(repos),
        }
