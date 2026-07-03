"""
Turns raw fetched data (GitHub / LeetCode / Kaggle) into a normalized,
structured `profile_summary` dict. This is pure deterministic aggregation
and heuristics - no AI calls here. The AI reasoning layer (ai_client.py)
takes this summary as its *evidence* and writes the human-readable
analysis on top of it, so every AI claim is traceable back to real data.
"""
import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

from . import taxonomy


def _searchable_text(repo: dict) -> str:
    parts = [
        repo.get("name", ""),
        repo.get("description") or "",
        " ".join(repo.get("topics", []) or []),
        repo.get("_readme_excerpt", "") or "",
    ]
    return " ".join(parts).lower()


def _detect_frameworks(repos: List[dict]) -> Dict[str, int]:
    counts: Counter = Counter()
    for repo in repos:
        text = _searchable_text(repo)
        for tech, keywords in taxonomy.FRAMEWORKS_AND_TOOLS.items():
            if any(re.search(r"\b" + re.escape(kw) + r"\b", text) for kw in keywords):
                counts[tech] += 1
    return dict(counts.most_common())


def _language_breakdown(repos: List[dict]) -> Dict[str, int]:
    totals: Counter = Counter()
    for repo in repos:
        langs = repo.get("_languages")
        if langs:
            for lang, bytes_count in langs.items():
                totals[lang] += bytes_count
        elif repo.get("language"):
            totals[repo["language"]] += 1
    return dict(totals.most_common())


def _classify_repo_maturity(repo: dict) -> str:
    """Heuristic engineering-maturity classification, used as *evidence*
    (with reasons) rather than a final verdict - the AI layer refines this."""
    root_files = [f.lower() for f in repo.get("_root_files", [])]
    text = _searchable_text(repo)
    signal_hits = sum(1 for sig in taxonomy.PRODUCTION_SIGNALS if any(sig in f for f in root_files) or sig in text)

    stars = repo.get("stargazers_count", 0)
    size_kb = repo.get("size", 0)

    if signal_hits >= 4 and (stars >= 5 or size_kb > 500):
        return "Production-grade"
    if signal_hits >= 2:
        return "Intermediate"
    if size_kb < 50 and signal_hits == 0:
        return "Beginner"
    return "Intermediate"


def _repo_highlights(repos: List[dict]) -> List[dict]:
    highlights = []
    for repo in repos:
        if "_readme_excerpt" not in repo:
            continue  # only deep-analyzed (top) repos have this
        highlights.append(
            {
                "name": repo.get("name"),
                "full_name": repo.get("full_name"),
                "description": repo.get("description"),
                "stars": repo.get("stargazers_count", 0),
                "forks": repo.get("forks_count", 0),
                "primary_language": repo.get("language"),
                "topics": repo.get("topics", []),
                "maturity_estimate": _classify_repo_maturity(repo),
                "url": repo.get("html_url"),
                "created_at": repo.get("created_at"),
                "pushed_at": repo.get("pushed_at"),
            }
        )
    return sorted(highlights, key=lambda r: r["stars"], reverse=True)


def _github_years_active(repos: List[dict], account_created: Optional[str]) -> List[int]:
    years = set()
    if account_created:
        years.add(int(account_created[:4]))
    for repo in repos:
        if repo.get("created_at"):
            years.add(int(repo["created_at"][:4]))
    return sorted(years)


def _leetcode_topic_strength(tag_counts: dict) -> Dict[str, List[dict]]:
    """Returns strong / weak / missing topic lists based on LeetCode's own
    tagProblemCounts breakdown (advanced/intermediate/fundamental)."""
    if not tag_counts:
        return {"strong": [], "weak": [], "missing": list(taxonomy.DSA_TOPICS)}

    solved_by_tag: Dict[str, int] = {}
    for bucket in ("advanced", "intermediate", "fundamental"):
        for entry in tag_counts.get(bucket, []) or []:
            name = entry.get("tagName")
            solved_by_tag[name] = solved_by_tag.get(name, 0) + entry.get("problemsSolved", 0)

    strong, weak, covered = [], [], set()
    for tag, solved in solved_by_tag.items():
        covered.add(tag.lower())
        entry = {"topic": tag, "problems_solved": solved}
        (strong if solved >= 8 else weak).append(entry)

    missing = [t for t in taxonomy.DSA_TOPICS if t.lower() not in covered]

    strong.sort(key=lambda e: e["problems_solved"], reverse=True)
    weak.sort(key=lambda e: e["problems_solved"])
    return {"strong": strong, "weak": weak, "missing": missing}


def _ml_domains_from_kaggle(kaggle_data: dict) -> List[str]:
    if not kaggle_data or not kaggle_data.get("available"):
        return []
    text = " ".join(kaggle_data.get("raw_profile_fields", [])).lower()
    return [domain for domain, kws in taxonomy.ML_DOMAIN_KEYWORDS.items() if any(k in text for k in kws)]


def build_profile_summary(
    github_data: Optional[dict],
    leetcode_data: Optional[dict],
    kaggle_data: Optional[dict],
) -> Dict[str, Any]:
    warnings: List[str] = []
    summary: Dict[str, Any] = {"warnings": warnings}

    # ---- GitHub ----
    if github_data:
        repos = github_data.get("repos", [])
        non_forks = [r for r in repos if not r.get("fork")]
        summary["github"] = {
            "username": github_data["username"],
            "profile": github_data["profile"],
            "total_repos_fetched": len(repos),
            "original_repos": len(non_forks),
            "forked_repos": len(repos) - len(non_forks),
            "total_stars": sum(r.get("stargazers_count", 0) for r in repos),
            "total_forks": sum(r.get("forks_count", 0) for r in repos),
            "language_breakdown": _language_breakdown(repos),
            "frameworks_and_tools": _detect_frameworks(repos),
            "top_repo_highlights": _repo_highlights(repos),
            "years_active": _github_years_active(repos, github_data["profile"].get("created_at")),
        }
    else:
        warnings.append("GitHub data unavailable.")
        summary["github"] = None

    # ---- LeetCode ----
    if leetcode_data and leetcode_data.get("available"):
        submit_stats = {s["difficulty"]: s["count"] for s in leetcode_data.get("submit_stats", [])}
        summary["leetcode"] = {
            "username": leetcode_data["username"],
            "ranking": leetcode_data.get("profile", {}).get("ranking"),
            "problems_solved": submit_stats,
            "total_solved": submit_stats.get("All", 0),
            "contest": leetcode_data.get("contest", {}),
            "topic_strength": _leetcode_topic_strength(leetcode_data.get("tag_problem_counts", {})),
        }
    else:
        reason = (leetcode_data or {}).get("reason", "Not provided")
        warnings.append(f"LeetCode data unavailable: {reason}")
        summary["leetcode"] = None

    # ---- Kaggle ----
    if kaggle_data and kaggle_data.get("available"):
        summary["kaggle"] = {
            "username": kaggle_data["username"],
            "performance_tier": kaggle_data.get("performance_tier"),
            "followers": kaggle_data.get("followers"),
            "detected_ml_domains": _ml_domains_from_kaggle(kaggle_data),
            "note": kaggle_data.get("note"),
        }
    else:
        reason = (kaggle_data or {}).get("reason", "Not provided")
        warnings.append(f"Kaggle data unavailable: {reason}")
        summary["kaggle"] = None

    return summary
