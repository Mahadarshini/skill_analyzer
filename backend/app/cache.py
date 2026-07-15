"""
JSON-file cache for student reports and fetched data.

Cache structure under data/cache/{student_id}/:
  github.json    — raw GitHub fetch result
  leetcode.json  — raw LeetCode fetch result
  kaggle.json    — raw Kaggle fetch result
  summary.json   — deterministic profile summary
  ai.json        — AI analysis result
  report.html    — rendered HTML report
  report.pdf     — rendered PDF report

Each cached platform file stores a ``_cached_at`` timestamp.
A cache entry is considered fresh if it was written within CACHE_TTL seconds.
"""
import json
import time
from pathlib import Path
from typing import Any, Dict, Optional

from . import config

CACHE_TTL = int(config.CACHE_TTL)


def _cache_dir(student_id: str) -> Path:
    d = config.CACHE_DIR / student_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _cache_path(student_id: str, key: str) -> Path:
    return _cache_dir(student_id) / f"{key}.json"


def _html_path(student_id: str) -> Path:
    return _cache_dir(student_id) / "report.html"


def _pdf_path(student_id: str) -> Path:
    return _cache_dir(student_id) / "report.pdf"


# ---------------------------------------------------------------------------
# Read / write
# ---------------------------------------------------------------------------
def get(student_id: str, key: str) -> Optional[Dict[str, Any]]:
    """Return cached data if fresh, else None."""
    path = _cache_path(student_id, key)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        cached_at = data.get("_cached_at", 0)
        if time.time() - cached_at > CACHE_TTL:
            return None  # expired
        return data.get("payload")
    except (json.JSONDecodeError, KeyError):
        return None


def put(student_id: str, key: str, payload: Any) -> None:
    """Write payload to cache with timestamp."""
    path = _cache_path(student_id, key)
    wrapper = {"_cached_at": time.time(), "payload": payload}
    path.write_text(json.dumps(wrapper, default=str, ensure_ascii=False), encoding="utf-8")


def get_html(student_id: str) -> Optional[str]:
    path = _html_path(student_id)
    if path.exists():
        return path.read_text(encoding="utf-8")
    return None


def put_html(student_id: str, html: str) -> None:
    _html_path(student_id).write_text(html, encoding="utf-8")


def get_pdf(student_id: str) -> Optional[Path]:
    path = _pdf_path(student_id)
    return path if path.exists() else None


def put_pdf(student_id: str, pdf_bytes: bytes) -> Path:
    path = _pdf_path(student_id)
    path.write_bytes(pdf_bytes)
    return path


# ---------------------------------------------------------------------------
# Invalidation
# ---------------------------------------------------------------------------
def invalidate(student_id: str) -> None:
    """Remove all cached data for a student."""
    d = _cache_dir(student_id)
    if d.exists():
        for f in d.iterdir():
            f.unlink(missing_ok=True)
        d.rmdir()


def has_full_cache(student_id: str) -> bool:
    """Check if summary + AI + report HTML are all cached."""
    return all(
        _cache_path(student_id, k).exists()
        for k in ("summary", "ai")
    ) and _html_path(student_id).exists()
