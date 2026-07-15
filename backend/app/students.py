"""
Student data management.

Reads the student roster from an Excel spreadsheet (.xlsx) and builds a
JSON registry that the frontend can consume quickly.

Expected Excel columns (case-insensitive, flexible matching):
  name          — required
  github        — required (URL or username)
  leetcode      — optional (URL or username)
  kaggle        — optional (URL or username)
  hackerrank    — optional (URL or username)
  codechef      — optional (URL or username)
  geeksforgeeks — optional (URL or username)

Also accepts the legacy header "others" which is ignored in favour of
the individual platform columns.
"""
import hashlib
import json
import re
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import config

log = logging.getLogger(__name__)

# Column aliases — maps lowercase header variants to canonical keys.
_COLUMN_ALIASES = {
    "name": "name",
    "student name": "name",
    "student": "name",
    "github": "github",
    "github link": "github",
    "github url": "github",
    "github profile": "github",
    "leetcode": "leetcode",
    "leetcode link": "leetcode",
    "leetcode url": "leetcode",
    "leetcode profile": "leetcode",
    "lc": "leetcode",
    "kaggle": "kaggle",
    "kaggle link": "kaggle",
    "kaggle url": "kaggle",
    "hackerrank": "hackerrank",
    "hackerrank link": "hackerrank",
    "codechef": "codechef",
    "codechef link": "codechef",
    "geeksforgeeks": "geeksforgeeks",
    "geeksforgeeks link": "geeksforgeeks",
    "gfg": "geeksforgeeks",
    "others": "_others",
}


def _slugify(name: str) -> str:
    """Deterministic slug from a name, used as student_id."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    h = hashlib.md5(name.lower().encode()).hexdigest()[:6]
    return f"{slug}-{h}"


def _extract_username(url: str, platform: str) -> Optional[str]:
    """Try to pull a username from a URL; return as-is if it looks like a username."""
    if not url:
        return None
    url = url.strip()
    if not url:
        return None
    # Already a username (no slashes, no dots except maybe in subdomain)
    if "/" not in url and url.isalnum():
        return url
    # Extract last non-empty path segment
    parts = [p for p in url.rstrip("/").split("/") if p]
    if parts:
        return parts[-1]
    return url


def _map_columns(headers: List[str]) -> Dict[int, str]:
    """Map column indices to canonical keys using alias table."""
    mapping: Dict[int, str] = {}
    for i, header in enumerate(headers):
        key = _COLUMN_ALIASES.get(header.lower().strip())
        if key and not key.startswith("_"):
            mapping[i] = key
    return mapping


def _parse_others_field(value: str) -> Dict[str, str]:
    """Parse the 'others' column which may contain multiple URLs."""
    result: Dict[str, str] = {}
    if not value:
        return result
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        lower = part.lower()
        if "hackerrank" in lower:
            result["hackerrank"] = part
        elif "geeksforgeeks" in lower or "gfg" in lower:
            result["geeksforgeeks"] = part
        elif "codechef" in lower:
            result["codechef"] = part
    return result


def load_students_from_excel(excel_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Read students from an .xlsx file. Returns a list of student dicts."""
    if excel_path is None:
        excel_path = config.STUDENTS_FILE

    if not excel_path.exists():
        log.warning("Students file not found: %s", excel_path)
        return []

    try:
        import openpyxl
    except ImportError:
        log.error("openpyxl not installed. Run: pip install openpyxl")
        return []

    wb = openpyxl.load_workbook(str(excel_path), read_only=True, data_only=True)
    ws = wb.active
    if ws is None:
        log.warning("No active worksheet in %s", excel_path)
        return []

    rows = list(ws.iter_rows(values_only=True))
    wb.close()

    if not rows:
        return []

    # First row = headers
    headers = [str(h).strip() if h else "" for h in rows[0]]
    col_map = _map_columns(headers)

    if not col_map:
        log.warning("No recognised columns found in %s. Headers: %s", excel_path, headers)
        return []

    # Check if 'others' column exists and parse it per row
    others_col = None
    for i, h in enumerate(headers):
        if h.lower().strip() == "others":
            others_col = i
            break

    students: List[Dict[str, Any]] = []
    for row_idx, row in enumerate(rows[1:], start=2):
        cells = list(row) + [None] * (len(col_map) - len(row))  # pad

        name = None
        data: Dict[str, str] = {}

        for col_idx, key in col_map.items():
            val = cells[col_idx] if col_idx < len(cells) else None
            if val is not None:
                val = str(val).strip()
            if key == "name":
                name = val
            elif val:
                data[key] = val

        # Merge 'others' column into individual platform fields
        if others_col is not None and others_col < len(cells):
            others_val = cells[others_col]
            if others_val:
                others = _parse_others_field(str(others_val))
                for k, v in others.items():
                    if k not in data:
                        data[k] = v

        if not name:
            log.warning("Row %d: missing name, skipping", row_idx)
            continue

        student_id = _slugify(name)

        # Validate required fields
        if "github" not in data:
            log.warning("Row %d (%s): missing GitHub, skipping", row_idx, name)
            continue

        student: Dict[str, Any] = {
            "id": student_id,
            "name": name,
            "report_ready": False,
            "last_updated": None,
            "overall_score": None,
        }
        for platform in ("github", "leetcode", "kaggle", "hackerrank", "codechef", "geeksforgeeks"):
            if platform in data:
                student[platform] = data[platform]
            else:
                student[platform] = None

        students.append(student)

    log.info("Loaded %d students from %s", len(students), excel_path)
    return students


def save_students_registry(students: List[Dict[str, Any]]) -> None:
    """Persist the student list to students.json for fast frontend reads."""
    path = config.DATA_DIR / "students.json"
    path.write_text(json.dumps(students, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Saved %d students to %s", len(students), path)


def load_students_registry() -> List[Dict[str, Any]]:
    """Load students from the cached registry JSON."""
    path = config.DATA_DIR / "students.json"
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, IOError):
        return []


def update_student(student_id: str, **updates: Any) -> Optional[Dict[str, Any]]:
    """Update a single student's metadata in the registry."""
    students = load_students_registry()
    for s in students:
        if s["id"] == student_id:
            s.update(updates)
            save_students_registry(students)
            return s
    return None
