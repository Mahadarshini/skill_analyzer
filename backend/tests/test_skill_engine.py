from app.analysis.skill_engine import (
    build_profile_summary, _detect_frameworks, _classify_repo_maturity, _leetcode_topic_strength
)


def make_repo(**overrides):
    base = {
        "name": "sample-repo",
        "full_name": "user/sample-repo",
        "description": "A FastAPI backend with Docker deployment",
        "topics": ["fastapi", "docker"],
        "stargazers_count": 12,
        "forks_count": 3,
        "language": "Python",
        "size": 800,
        "fork": False,
        "created_at": "2023-05-01T00:00:00Z",
        "pushed_at": "2024-01-01T00:00:00Z",
        "html_url": "https://github.com/user/sample-repo",
        "_languages": {"Python": 12000},
        "_readme_excerpt": "This project uses FastAPI, Docker, and pytest for testing.",
        "_root_files": ["Dockerfile", "tests", ".github", "requirements.txt"],
    }
    base.update(overrides)
    return base


def test_detect_frameworks_finds_known_keywords():
    repos = [make_repo()]
    detected = _detect_frameworks(repos)
    assert "FastAPI" in detected
    assert "Docker" in detected
    assert "Testing" in detected


def test_detect_frameworks_no_false_positive():
    repo = make_repo(description="a simple calculator", topics=[], _readme_excerpt="just numbers")
    detected = _detect_frameworks([repo])
    assert "FastAPI" not in detected


def test_classify_repo_maturity_production_signals():
    repo = make_repo()
    assert _classify_repo_maturity(repo) == "Production-grade"


def test_classify_repo_maturity_beginner_signals():
    repo = make_repo(size=10, _root_files=[], _readme_excerpt="", description="", topics=[])
    assert _classify_repo_maturity(repo) == "Beginner"


def test_leetcode_topic_strength_splits_strong_and_weak():
    tag_counts = {
        "fundamental": [{"tagName": "Array", "problemsSolved": 40}],
        "intermediate": [{"tagName": "Dynamic Programming", "problemsSolved": 2}],
        "advanced": [],
    }
    result = _leetcode_topic_strength(tag_counts)
    strong_names = [e["topic"] for e in result["strong"]]
    weak_names = [e["topic"] for e in result["weak"]]
    assert "Array" in strong_names
    assert "Dynamic Programming" in weak_names
    assert "Trie" in result["missing"]  # never touched


def test_leetcode_topic_strength_handles_empty():
    result = _leetcode_topic_strength({})
    assert result["strong"] == []
    assert len(result["missing"]) > 0


def test_build_profile_summary_handles_missing_optional_sources():
    github_data = {
        "username": "someone",
        "profile": {"name": "Someone", "created_at": "2020-01-01T00:00:00Z"},
        "repos": [make_repo()],
    }
    summary = build_profile_summary(github_data, None, None)
    assert summary["github"] is not None
    assert summary["leetcode"] is None
    assert summary["kaggle"] is None
    assert any("LeetCode" in w for w in summary["warnings"])
    assert any("Kaggle" in w for w in summary["warnings"])


def test_build_profile_summary_handles_all_missing():
    summary = build_profile_summary(None, None, None)
    assert summary["github"] is None
    assert len(summary["warnings"]) == 3
