import pytest
from app.url_utils import (
    parse_github, parse_leetcode, parse_kaggle, parse_optional, InvalidProfileURL
)


def test_parse_github_valid():
    p = parse_github("https://github.com/torvalds")
    assert p.platform == "github"
    assert p.username == "torvalds"


def test_parse_github_trailing_slash_and_extra_path():
    p = parse_github("https://github.com/octocat/some-repo")
    assert p.username == "octocat"


def test_parse_leetcode_u_prefixed_url():
    p = parse_leetcode("https://leetcode.com/u/some_user123/")
    assert p.username == "some_user123"


def test_parse_kaggle_valid():
    p = parse_kaggle("https://www.kaggle.com/someuser")
    assert p.username == "someuser"


def test_rejects_wrong_domain():
    with pytest.raises(InvalidProfileURL):
        parse_github("https://gitlab.com/someone")


def test_rejects_non_http_scheme_ssrf_guard():
    with pytest.raises(InvalidProfileURL):
        parse_github("file:///etc/passwd")


def test_rejects_internal_ip_disguised_as_host():
    with pytest.raises(InvalidProfileURL):
        parse_github("http://169.254.169.254/github.com/user")


def test_rejects_invalid_username_characters():
    with pytest.raises(InvalidProfileURL):
        parse_github("https://github.com/../etc")


def test_parse_optional_returns_none_for_empty():
    assert parse_optional(None, parse_github) is None
    assert parse_optional("   ", parse_github) is None


def test_parse_optional_delegates_to_parser():
    result = parse_optional("https://leetcode.com/myuser", parse_leetcode)
    assert result.username == "myuser"
