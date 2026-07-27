"""
Token-optimized AI analysis layer.

Sends a compressed evidence snapshot to Groq and returns a compact JSON
assessment.  Every score is grounded in real data — the prompt forbids
guessing when evidence is thin.

Token budget (approx):
  system prompt  ≈ 180 tokens
  evidence JSON  ≈ 800-1 500 tokens  (was 2 000-6 000)
  output         ≈ 1 500-2 500 tokens (was up to 4 000)
"""
import hashlib
import json
import re
from typing import Any, Dict, List, Optional

from groq import Groq

from .. import config


class AIAnalysisError(Exception):
    pass


# ---------------------------------------------------------------------------
# Compact system prompt — keeps instructions tight, avoids preamble fluff.
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = (
    "Assess this developer's skill from the evidence below.\n"
    "Rules:\n"
    "- Evidence-based only. Say 'insufficient evidence' when data is thin.\n"
    "- No flattery. Be constructive on weaknesses.\n"
    "- Scores 0-100. Confidence 0-100.\n"
    "- Output ONLY valid JSON matching this schema. No markdown, no prose outside JSON.\n\n"
    "Schema:\n"
    "{\n"
    '  "summary": "2-3 sentence overview",\n'
    '  "overall_score": {"value": 0-100, "reason": "short"},\n'
    '  "skills": [\n'
    '    {"name": "e.g. Backend", "value": 0-100, "confidence": 0-100, "reason": "short"}\n'
    "  ],\n"
    '  "strengths": ["short, evidence-based"],\n'
    '  "weaknesses": ["short, evidence-based"],\n'
    '  "careers": [\n'
    '    {"role": "e.g. ML Engineer", "fit": 0-100, "reason": "short"}\n'
    "  ],\n"
    '  "readiness": {"level": "Intern|Junior|Mid|Senior", "reason": "short"},\n'
    '  "roadmap": [\n'
    '    {"skill": "...", "priority": "H|M|L", "weeks": 0, "why": "short"}\n'
    "  ]\n"
    "}\n\n"
    "6-12 skills covering areas with real evidence.\n"
    "Exactly 5 careers ranked by fit descending.\n"
    "Keep all reason/why fields under 15 words."
)

# Field mapping: compact keys -> full keys for the report template.
# This lets the AI output shorter keys while the template gets full names.
_FIELD_MAP = {
    "summary": "executive_summary",
    "overall_score": "overall_engineering_score",
    "skills": "skill_scores",
    "careers": "career_predictions",
    "readiness": "interview_readiness",
    "roadmap": "learning_roadmap",
}


# ---------------------------------------------------------------------------
# Evidence compression — strips raw repo objects down to signals only.
# ---------------------------------------------------------------------------
def _compress_evidence(summary: Dict[str, Any]) -> Dict[str, Any]:
    """Reduce the profile_summary to the compact signals the AI needs."""
    compressed: Dict[str, Any] = {}

    gh = summary.get("github")
    if gh:
        top_repos: List[Dict[str, Any]] = []
        for r in gh.get("top_repo_highlights", [])[:5]:
            top_repos.append({
                "name": r.get("name"),
                "lang": r.get("primary_language"),
                "stars": r.get("stars", 0),
                "forks": r.get("forks", 0),
                "maturity": r.get("maturity_estimate"),
                "topics": (r.get("topics") or [])[:5],
            })
        compressed["github"] = {
            "username": gh.get("username"),
            "original_repos": gh.get("original_repos", 0),
            "forked_repos": gh.get("forked_repos", 0),
            "total_stars": gh.get("total_stars", 0),
            "total_forks": gh.get("total_forks", 0),
            "top_languages": list((gh.get("language_breakdown") or {}).keys())[:6],
            "frameworks": list((gh.get("frameworks_and_tools") or {}).keys())[:8],
            "years_active": gh.get("years_active", []),
            "repo_maturity": gh.get("repo_maturity_distribution", {}),
            "top_repos": top_repos,
        }

    lc = summary.get("leetcode")
    if lc and lc.get("available") is not False:
        ps = lc.get("problems_solved", {})
        topic = lc.get("topic_strength", {})
        strong = topic.get("strong", [])
        weak = topic.get("weak", [])
        missing = topic.get("missing", [])
        compressed["leetcode"] = {
            "total_solved": lc.get("total_solved", 0),
            "easy": ps.get("Easy", 0),
            "medium": ps.get("Medium", 0),
            "hard": ps.get("Hard", 0),
            "ranking": lc.get("ranking"),
            "contest": lc.get("contest", {}),
            "strong_topics": [e.get("topic") for e in strong[:6]],
            "weak_topics": [e.get("topic") for e in weak[:6]],
            "missing_topics": missing[:8],
        }

    kg = summary.get("kaggle")
    if kg:
        medals = kg.get("medal_totals", {})
        compressed["kaggle"] = {
            "username": kg.get("username"),
            "tier": kg.get("tier"),
            "datasets": kg.get("dataset_count", 0),
            "kernels": kg.get("kernel_count", 0),
            "competitions": kg.get("competition_count", 0),
            "medals": f"G{medals.get('Gold',0)} S{medals.get('Silver',0)} B{medals.get('Bronze',0)}",
            "ml_domains": kg.get("detected_ml_domains", []),
        }

    hr = summary.get("hackerrank")
    if hr:
        compressed["hackerrank"] = {
            "total_solved": hr.get("total_solved", 0),
            "badges_count": len(hr.get("badges", [])),
            "languages": hr.get("languages", [])[:5],
            "ranking": hr.get("ranking"),
            "domains": list(hr.get("solved_by_domain", {}).keys())[:8],
        }

    gfg = summary.get("geeksforgeeks")
    if gfg:
        diff = gfg.get("difficulty", {})
        compressed["geeksforgeeks"] = {
            "total_solved": gfg.get("problems_solved", 0),
            "coding_score": gfg.get("coding_score", 0),
            "institute_rank": gfg.get("institute_rank"),
            "streak": gfg.get("streak", 0),
            "languages": gfg.get("languages", [])[:5],
            "difficulty": f"E{diff.get('Easy',0)} M{diff.get('Medium',0)} H{diff.get('Hard',0)}",
        }

    return compressed


def evidence_hash(compressed: Dict[str, Any]) -> str:
    """Deterministic hash of compressed evidence for cache keying."""
    raw = json.dumps(compressed, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------
def _build_user_prompt(compressed: Dict[str, Any]) -> str:
    return (
        "EVIDENCE:\n"
        + json.dumps(compressed, separators=(",", ":"), default=str)
    )


# ---------------------------------------------------------------------------
# Groq call
# ---------------------------------------------------------------------------
def _extract_json(text: str) -> Dict[str, Any]:
    text = text.strip()
    text = re.sub(r"^```(json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    return json.loads(text)


def _call_groq(client: Groq, messages: list) -> str:
    completion = client.chat.completions.create(
        model=config.GROQ_MODEL,
        messages=messages,
        max_tokens=2500,
        temperature=0.2,
        response_format={"type": "json_object"},
    )
    return completion.choices[0].message.content or ""


def _normalize_ai_output(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Map compact AI keys to full template keys and fill defaults."""
    result: Dict[str, Any] = {}
    for compact_key, full_key in _FIELD_MAP.items():
        result[full_key] = raw.get(compact_key, raw.get(full_key))

    # Handle nested renames inside overall_score
    score = result.get("overall_engineering_score")
    if isinstance(score, dict) and "v" in score:
        score["value"] = score.pop("v")
        if "r" in score:
            score["reason"] = score.pop("r")

    # Handle nested renames inside skills
    skills = result.get("skill_scores") or []
    for s in skills:
        if "v" in s:
            s["value"] = s.pop("v")
        if "r" in s:
            s["reason"] = s.pop("r")
        if "c" in s:
            s["confidence"] = s.pop("c")
    result["skill_scores"] = skills

    # Handle nested renames inside careers
    careers = result.get("career_predictions") or []
    for c in careers:
        if "fit" in c:
            c["fit_score"] = c.pop("fit")
        if "r" in c:
            c["reason"] = c.pop("r")
    result["career_predictions"] = careers

    # Handle nested renames inside readiness
    readiness = result.get("interview_readiness") or {}
    if isinstance(readiness, dict) and "r" in readiness:
        readiness["reason"] = readiness.pop("r")
    result["interview_readiness"] = readiness

    # Handle nested renames inside roadmap
    roadmap = result.get("learning_roadmap") or []
    for item in roadmap:
        if "pri" in item:
            p = item.pop("pri").upper()
            item["priority"] = {"H": "High", "M": "Medium", "L": "Low"}.get(p, p)
    result["learning_roadmap"] = roadmap

    # Defaults for missing sections
    result.setdefault("executive_summary", "")
    result.setdefault("overall_engineering_score", {"value": 0, "reason": ""})
    result.setdefault("skill_scores", [])
    result.setdefault("strengths", [])
    result.setdefault("weaknesses", [])
    result.setdefault("career_predictions", [])
    result.setdefault("interview_readiness", {"level": "Junior Ready", "reason": ""})
    result.setdefault("learning_roadmap", [])

    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def generate_analysis(profile_summary: Dict[str, Any]) -> Dict[str, Any]:
    """Run AI analysis on a profile summary.  Returns normalized dict."""
    if not config.GROQ_API_KEY:
        raise AIAnalysisError(
            "GROQ_API_KEY is not set. Add it to your .env file to enable AI analysis."
        )

    client = Groq(api_key=config.GROQ_API_KEY)
    compressed = _compress_evidence(profile_summary)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _build_user_prompt(compressed)},
    ]

    try:
        raw_text = _call_groq(client, messages)
    except Exception as exc:
        raise AIAnalysisError(f"Groq API request failed: {exc}") from exc

    try:
        raw_json = _extract_json(raw_text)
    except json.JSONDecodeError:
        messages.append({"role": "assistant", "content": raw_text})
        messages.append(
            {"role": "user", "content": "Invalid JSON. Reply with ONLY the valid JSON object."}
        )
        try:
            retry_text = _call_groq(client, messages)
            raw_json = _extract_json(retry_text)
        except (json.JSONDecodeError, Exception) as exc:
            raise AIAnalysisError(f"Groq did not return valid JSON: {exc}") from exc

    return _normalize_ai_output(raw_json)
