"""
URL validation + username extraction.

Security note: we only ever allow http(s) requests to a fixed allow-list of
hostnames (github.com/api.github.com, leetcode.com, kaggle.com). This closes
off SSRF vectors where a user could otherwise submit a URL pointing at an
internal service (e.g. http://169.254.169.254/...).
"""
import re
from urllib.parse import urlparse
from dataclasses import dataclass
from typing import Optional


class InvalidProfileURL(ValueError):
    pass


ALLOWED_HOSTS = {
    "github": {"github.com", "www.github.com"},
    "leetcode": {"leetcode.com", "www.leetcode.com"},
    "kaggle": {"kaggle.com", "www.kaggle.com"},
    "hackerrank": {"hackerrank.com", "www.hackerrank.com"},
    "geeksforgeeks": {"geeksforgeeks.org", "www.geeksforgeeks.org"},
}

_USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-_]{0,38})$")


@dataclass
class ParsedProfile:
    platform: str
    username: str
    original_url: str


def _extract_username(url: str, platform: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise InvalidProfileURL(f"{platform} URL must start with http:// or https://")

    host = (parsed.netloc or "").lower().split("@")[-1].split(":")[0]
    if host not in ALLOWED_HOSTS[platform]:
        raise InvalidProfileURL(f"URL is not a valid {platform}.com profile URL")

    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        raise InvalidProfileURL(f"Could not find a username in the {platform} URL")

    # leetcode profile urls look like /u/<username>/ or just /<username>/
    if platform == "leetcode" and parts[0] == "u" and len(parts) > 1:
        username = parts[1]
    # hackerrank/geeksforgeeks profile urls look like /profile/<username> or /user/<username>
    elif platform in ("hackerrank", "geeksforgeeks") and parts[0] in ("profile", "user") and len(parts) > 1:
        username = parts[1]
    else:
        username = parts[0]

    # Strip query parameters from username
    username = username.split("?")[0]

    username = username.strip()
    if not _USERNAME_RE.match(username):
        raise InvalidProfileURL(f"'{username}' is not a valid {platform} username")

    return username


def parse_github(url: str) -> ParsedProfile:
    return ParsedProfile("github", _extract_username(url, "github"), url)


def parse_leetcode(url: str) -> ParsedProfile:
    return ParsedProfile("leetcode", _extract_username(url, "leetcode"), url)


def parse_kaggle(url: str) -> ParsedProfile:
    return ParsedProfile("kaggle", _extract_username(url, "kaggle"), url)


def parse_hackerrank(url: str) -> ParsedProfile:
    return ParsedProfile("hackerrank", _extract_username(url, "hackerrank"), url)


def parse_geeksforgeeks(url: str) -> ParsedProfile:
    return ParsedProfile("geeksforgeeks", _extract_username(url, "geeksforgeeks"), url)


def parse_optional(url: Optional[str], parser) -> Optional[ParsedProfile]:
    if not url or not url.strip():
        return None
    return parser(url)
