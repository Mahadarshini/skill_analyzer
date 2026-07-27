from typing import Optional, List, Dict, Any
from pydantic import BaseModel, field_validator

from . import url_utils


class AnalyzeRequest(BaseModel):
    github_url: str
    leetcode_url: Optional[str] = None
    kaggle_url: Optional[str] = None
    hackerrank_url: Optional[str] = None
    geeksforgeeks_url: Optional[str] = None

    @field_validator("github_url")
    @classmethod
    def _validate_github(cls, v: str) -> str:
        url_utils.parse_github(v)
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

    @field_validator("hackerrank_url")
    @classmethod
    def _validate_hackerrank(cls, v: Optional[str]) -> Optional[str]:
        url_utils.parse_optional(v, url_utils.parse_hackerrank)
        return v

    @field_validator("geeksforgeeks_url")
    @classmethod
    def _validate_geeksforgeeks(cls, v: Optional[str]) -> Optional[str]:
        url_utils.parse_optional(v, url_utils.parse_geeksforgeeks)
        return v


class AnalyzeResponse(BaseModel):
    report_id: str
    html_url: str
    pdf_url: str
    warnings: List[str]
    summary: Dict[str, Any]
    ai: Dict[str, Any]


class Student(BaseModel):
    id: str
    name: str
    github: Optional[str] = None
    leetcode: Optional[str] = None
    kaggle: Optional[str] = None
    hackerrank: Optional[str] = None
    codechef: Optional[str] = None
    geeksforgeeks: Optional[str] = None
    report_ready: bool = False
    last_updated: Optional[str] = None
    overall_score: Optional[int] = None


class StudentReportResponse(BaseModel):
    student: Student
    summary: Dict[str, Any]
    ai: Dict[str, Any]
    warnings: List[str] = []
    html_url: Optional[str] = None
    pdf_url: Optional[str] = None
