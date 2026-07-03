"""
Sends the deterministic `profile_summary` (real evidence from GitHub /
LeetCode / Kaggle) to a Groq-hosted LLM and asks it to produce the actual
reasoning: skill scores with justification, strengths/weaknesses, career
fit, an interview-readiness verdict, and a learning roadmap.

Every score the model returns is grounded in the evidence we hand it - the
prompt explicitly instructs it to only draw conclusions the data supports
and to say so when evidence is thin, rather than inventing detail.
"""
import json
import re
from typing import Any, Dict

from groq import Groq

from .. import config


class AIAnalysisError(Exception):
    pass


SYSTEM_PROMPT = """You are a senior technical hiring assessor and engineering mentor.
You will be given structured, factual evidence about a developer, gathered from their
public GitHub, LeetCode, and Kaggle activity. Your job is to reason about their real
skill level and produce an honest, evidence-grounded assessment.

Rules:
- Base every claim on the evidence provided. If evidence for an area is thin or missing,
  say so explicitly and lower your confidence rather than guessing.
- Do not flatter. Be constructive and honest about weaknesses.
- Scores are 0-100. Confidence is 0-100 (how much evidence supports the score).
- Output ONLY valid JSON matching the schema below. No markdown, no code fences, no prose
  outside the JSON.

JSON schema:
{
  "executive_summary": "2-4 sentence overview of this developer's technical profile",
  "overall_engineering_score": {"value": 0-100, "reason": "..."},
  "skill_scores": [
    {"name": "e.g. Backend Engineering", "value": 0-100, "reason": "...", "confidence": 0-100}
  ],
  "strengths": ["specific, evidence-based strength statements"],
  "weaknesses": ["specific, evidence-based weakness statements"],
  "career_predictions": [
    {"role": "e.g. ML Engineer", "fit_score": 0-100, "reason": "..."}
  ],
  "interview_readiness": {
    "level": "Intern Ready | Junior Ready | Mid-Level Ready | Senior Potential",
    "reason": "..."
  },
  "learning_roadmap": [
    {"skill": "...", "priority": "High|Medium|Low", "estimated_weeks": 0, "why": "..."}
  ]
}

Include 6-12 skill_scores covering whatever is supported by the evidence (e.g. Programming
Languages, Problem Solving/DSA, Backend Engineering, Frontend, Machine Learning, DevOps,
System Design, Documentation/Code Quality - only include areas you have real evidence for).
Include exactly 5 career_predictions, ranked by fit_score descending.
"""


def _build_user_prompt(profile_summary: Dict[str, Any]) -> str:
    return (
        "Here is the evidence gathered about this developer. Analyze it and respond with "
        "the JSON described in your instructions.\n\n"
        f"EVIDENCE:\n{json.dumps(profile_summary, indent=2, default=str)}"
    )


def _extract_json(text: str) -> Dict[str, Any]:
    text = text.strip()
    text = re.sub(r"^```(json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    return json.loads(text)


def _call_groq(client: Groq, messages: list) -> str:
    completion = client.chat.completions.create(
        model=config.GROQ_MODEL,
        messages=messages,
        max_tokens=4000,
        temperature=0.3,
        # Groq supports OpenAI-style JSON mode on most current models - this makes the
        # model far more likely to return clean JSON on the first try.
        response_format={"type": "json_object"},
    )
    return completion.choices[0].message.content or ""


def generate_analysis(profile_summary: Dict[str, Any]) -> Dict[str, Any]:
    if not config.GROQ_API_KEY:
        raise AIAnalysisError(
            "GROQ_API_KEY is not set. Add it to your .env file to enable AI analysis."
        )

    client = Groq(api_key=config.GROQ_API_KEY)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _build_user_prompt(profile_summary)},
    ]

    try:
        raw_text = _call_groq(client, messages)
    except Exception as exc:  # network / auth / model errors from the Groq API
        raise AIAnalysisError(f"Groq API request failed: {exc}") from exc

    try:
        return _extract_json(raw_text)
    except json.JSONDecodeError:
        # One retry with an explicit correction nudge before giving up.
        messages.append({"role": "assistant", "content": raw_text})
        messages.append(
            {"role": "user", "content": "That was not valid JSON. Respond with ONLY the valid JSON object, nothing else."}
        )
        try:
            retry_text = _call_groq(client, messages)
            return _extract_json(retry_text)
        except (json.JSONDecodeError, Exception) as exc:
            raise AIAnalysisError(f"Groq did not return valid JSON: {exc}") from exc
