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
    text_parts = []
    for d in kaggle_data.get("datasets", []):
        text_parts.append(d.get("title") or "")
        text_parts.extend(d.get("tags") or [])
    for k in kaggle_data.get("kernels", []):
        text_parts.append(k.get("title") or "")
    text = " ".join(text_parts).lower()
    return [domain for domain, kws in taxonomy.ML_DOMAIN_KEYWORDS.items() if any(k in text for k in kws)]


def _kaggle_medal_totals(medal_groups: List[dict]) -> Dict[str, int]:
    totals = {"Gold": 0, "Silver": 0, "Bronze": 0}
    for group in medal_groups or []:
        totals["Gold"] += group.get("gold", 0) or 0
        totals["Silver"] += group.get("silver", 0) or 0
        totals["Bronze"] += group.get("bronze", 0) or 0
    return totals


def _metric_int(value: Any) -> int:
    return value if isinstance(value, int) else 0


def _repo_maturity_distribution(highlights: List[dict]) -> Dict[str, int]:
    counts: Counter = Counter(h["maturity_estimate"] for h in highlights)
    return dict(counts)


def build_profile_summary(
    github_data: Optional[dict],
    leetcode_data: Optional[dict],
    kaggle_data: Optional[dict],
    hackerrank_data: Optional[dict] = None,
    geeksforgeeks_data: Optional[dict] = None,
) -> Dict[str, Any]:
    warnings: List[str] = []
    summary: Dict[str, Any] = {"warnings": warnings}

    # ---- GitHub ----
    if github_data:
        repos = github_data.get("repos", [])
        non_forks = [r for r in repos if not r.get("fork")]
        highlights = _repo_highlights(repos)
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
            "top_repo_highlights": highlights,
            "repo_maturity_distribution": _repo_maturity_distribution(highlights),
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
        for w in kaggle_data.get("warnings", []):
            warnings.append(f"Kaggle: {w}")
        summary["kaggle"] = {
            "username": kaggle_data["username"],
            "display_name": kaggle_data.get("display_name"),
            "bio": kaggle_data.get("bio"),
            "country": kaggle_data.get("country"),
            "tier": kaggle_data.get("tier") or kaggle_data.get("performance_tier"),
            "followers": kaggle_data.get("followers"),
            "following": kaggle_data.get("following"),
            "join_date": kaggle_data.get("join_date"),
            "dataset_count": _metric_int(kaggle_data.get("dataset_count")),
            "kernel_count": _metric_int(kaggle_data.get("kernel_count")),
            "competition_count": _metric_int(kaggle_data.get("competition_count")),
            "discussion_count": _metric_int(kaggle_data.get("discussion_count")),
            "medal_totals": _kaggle_medal_totals(kaggle_data.get("medal_groups", [])),
            "medal_groups": kaggle_data.get("medal_groups", []),
            "top_datasets": sorted(
                kaggle_data.get("datasets", []), key=lambda d: d.get("vote_count", 0), reverse=True
            )[:5],
            "top_kernels": sorted(
                kaggle_data.get("kernels", []), key=lambda k: k.get("total_votes", k.get("vote_count", 0)), reverse=True
            )[:5],
            "detected_ml_domains": _ml_domains_from_kaggle(kaggle_data),
            "note": kaggle_data.get("note"),
        }
    else:
        reason = (kaggle_data or {}).get("reason", "Not provided")
        warnings.append(f"Kaggle data unavailable: {reason}")
        summary["kaggle"] = None

    # ---- HackerRank ----
    if hackerrank_data and hackerrank_data.get("available"):
        summary["hackerrank"] = {
            "username": hackerrank_data["username"],
            "problems_solved": hackerrank_data.get("problems_solved", 0),
            "total_solved": hackerrank_data.get("total_solved", 0),
            "badges": hackerrank_data.get("badges", []),
            "languages": hackerrank_data.get("languages", []),
            "ranking": hackerrank_data.get("ranking"),
            "streak": hackerrank_data.get("streak", 0),
            "solved_by_domain": hackerrank_data.get("solved_by_domain", {}),
        }
    else:
        reason = (hackerrank_data or {}).get("reason", "Not provided")
        warnings.append(f"HackerRank data unavailable: {reason}")
        summary["hackerrank"] = None

    # ---- GeeksForGeeks ----
    if geeksforgeeks_data and geeksforgeeks_data.get("available"):
        summary["geeksforgeeks"] = {
            "username": geeksforgeeks_data["username"],
            "problems_solved": geeksforgeeks_data.get("problems_solved", 0),
            "coding_score": geeksforgeeks_data.get("coding_score", 0),
            "institute_rank": geeksforgeeks_data.get("institute_rank"),
            "streak": geeksforgeeks_data.get("streak", 0),
            "max_streak": geeksforgeeks_data.get("max_streak", 0),
            "languages": geeksforgeeks_data.get("languages", []),
            "difficulty": geeksforgeeks_data.get("difficulty", {}),
            "badges": geeksforgeeks_data.get("badges", []),
            "certificates": geeksforgeeks_data.get("certificates", []),
        }
    else:
        reason = (geeksforgeeks_data or {}).get("reason", "Not provided")
        warnings.append(f"GeeksForGeeks data unavailable: {reason}")
        summary["geeksforgeeks"] = None

    return summary
