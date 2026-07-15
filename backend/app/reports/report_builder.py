"""
Renders the report template with the aggregated summary + AI analysis,
and writes both an .html and a .pdf version to disk.

When a ``report_id`` matches a student slug, the PDF is also saved to
the student cache directory so it can be served without hitting the
legacy reports folder.
"""
import datetime as dt
from pathlib import Path
from typing import Any, Dict

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from .. import config
from . import charts

_TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=select_autoescape(["html"]),
)


def _build_charts(summary: Dict[str, Any], ai: Dict[str, Any]) -> Dict[str, str]:
    result = {
        "radar": charts.radar_chart(ai.get("skill_scores", [])),
        "career_fit": charts.career_fit_chart(ai.get("career_predictions", [])),
    }
    gh = summary.get("github")
    result["languages"] = charts.bar_chart(gh["language_breakdown"], "Language Usage (bytes)") if gh else charts.bar_chart({}, "Language Usage (bytes)")
    result["frameworks"] = charts.bar_chart(gh["frameworks_and_tools"], "Frameworks & Tools Detected") if gh and gh.get("frameworks_and_tools") else charts.bar_chart({}, "Frameworks & Tools Detected")

    lc = summary.get("leetcode")
    if lc:
        strength = lc["topic_strength"]
        counts = {e["topic"]: e["problems_solved"] for e in strength["strong"][:6]}
        result["dsa_topics"] = charts.donut_chart(counts, "Strong DSA Topics")
    else:
        result["dsa_topics"] = charts.donut_chart({}, "Strong DSA Topics")

    return result


def build_report(report_id: str, summary: Dict[str, Any], ai: Dict[str, Any]) -> Dict[str, str]:
    display_name = "Developer"
    if summary.get("github") and summary["github"]["profile"].get("name"):
        display_name = summary["github"]["profile"]["name"]
    elif summary.get("github"):
        display_name = summary["github"]["username"]

    context = {
        "display_name": display_name,
        "tagline": "Understand a developer beyond their resume.",
        "generated_at": dt.datetime.utcnow().strftime("%d %b %Y, %H:%M UTC"),
        "summary": summary,
        "ai": ai,
        "charts": _build_charts(summary, ai),
    }

    template = _env.get_template("report.html.jinja")
    html_string = template.render(**context)

    # Save to legacy reports dir
    html_path = config.REPORTS_DIR / f"{report_id}.html"
    pdf_path = config.REPORTS_DIR / f"{report_id}.pdf"

    html_path.write_text(html_string, encoding="utf-8")
    HTML(string=html_string, base_url=str(config.REPORTS_DIR)).write_pdf(str(pdf_path))

    # Also save to student cache dir if this looks like a student ID
    cache_pdf = config.CACHE_DIR / report_id / "report.pdf"
    cache_pdf.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html_string, base_url=str(config.REPORTS_DIR)).write_pdf(str(cache_pdf))

    return {"html_path": str(html_path), "pdf_path": str(pdf_path)}
