"""
Central configuration for DeveloperDNA AI backend.
All values are overridable via environment variables (see .env.example).
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
REPORTS_DIR = DATA_DIR / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# --- Cache ---
CACHE_DIR = DATA_DIR / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
CACHE_TTL = int(os.getenv("CACHE_TTL", "86400"))  # 24 hours

# --- Student roster ---
STUDENTS_FILE = DATA_DIR / "students.xlsx"
PREGENERATE_ON_STARTUP = os.getenv("PREGENERATE_ON_STARTUP", "true").lower() in ("true", "1", "yes")

# --- AI provider (Groq) ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
# Good default: fast + strong reasoning. Other options: "llama-3.1-8b-instant" (cheaper/faster),
# "deepseek-r1-distill-llama-70b" (more reasoning-heavy, slower). See https://console.groq.com/docs/models
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# --- GitHub ---
# Unauthenticated GitHub API is limited to 60 requests/hour per IP.
# Providing a personal access token raises this to 5000/hour.
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
GITHUB_API = "https://api.github.com"
MAX_REPOS_FETCHED = int(os.getenv("MAX_REPOS_FETCHED", "60"))
MAX_REPOS_DEEP_ANALYZED = int(os.getenv("MAX_REPOS_DEEP_ANALYZED", "8"))

# --- LeetCode (unofficial public GraphQL endpoint) ---
LEETCODE_GRAPHQL = "https://leetcode.com/graphql"

# --- Kaggle (official API, authenticated with your own token) ---
# Get yours at https://www.kaggle.com/settings -> API -> Create New Token
# (downloads a kaggle.json with {"username": "...", "key": "..."})
KAGGLE_USERNAME = os.getenv("KAGGLE_USERNAME", "")
KAGGLE_KEY = os.getenv("KAGGLE_KEY", "")
KAGGLE_API_BASE = "https://www.kaggle.com/api/v1"
KAGGLE_BASE = "https://www.kaggle.com"

# --- Networking ---
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "20"))
USER_AGENT = "DeveloperDNA-AI/1.0 (+https://github.com; report generator)"

# --- CORS ---
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",")]

# --- Rate limiting (protects your AI API spend) ---
RATE_LIMIT = os.getenv("RATE_LIMIT", "8/hour")