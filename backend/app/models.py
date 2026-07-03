from typing import Optional, List, Dict, Any
from pydantic import BaseModel, field_validator

from . import url_utils


class AnalyzeRequest(BaseModel):
    github_url: str
    leetcode_url: Optional[str] = None
    kaggle_url: Optional[str] = None

    @field_validator("github_url")
    @classmethod
    def _validate_github(cls, v: str) -> str:
        url_utils.parse_github(v)  # raises InvalidProfileURL -> 422 via handler
        return v

    @field_validator("leetcode_url")
    @classmethod
    def _validate_leetcode(cls, v: Optional[str]) -> Optional[str]:
        url_utils.parse_optional(v, url_utils.parse_leetcode)
        return v

    @field_validator("kaggle_url")
    @classmethod
    def _validate_kaggle(cls, v: Optional[str]) -> Optional[str]:
        url_utils.parse_optional(v, url_utils.parse_kaggle)
        return v


class AnalyzeResponse(BaseModel):
    report_id: str
    html_url: str
    pdf_url: str
    warnings: List[str]
    summary: Dict[str, Any]
    ai: Dict[str, Any]
