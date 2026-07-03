"""
Generates charts as base64-encoded PNGs using matplotlib (Agg backend).

We deliberately render charts server-side as static images rather than
using a JS charting library (Chart.js/Recharts) directly in the report,
because the PDF export (WeasyPrint) does not execute JavaScript. Rendering
once as PNG and embedding it as a data URI means the HTML report and the
PDF report are pixel-identical, with zero extra moving parts.
"""
import base64
import io
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "#333333",
        "text.color": "#1f2937",
        "axes.labelcolor": "#1f2937",
        "xtick.color": "#1f2937",
        "ytick.color": "#1f2937",
    }
)

ACCENT = "#6366f1"
ACCENT2 = "#22d3ee"
ACCENT3 = "#f472b6"


def _fig_to_base64(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", transparent=True)
    plt.close(fig)
    buf.seek(0)
    return "data:image/png;base64," + base64.b64encode(buf.read()).decode("ascii")


def radar_chart(skill_scores: List[dict]) -> str:
    labels = [s["name"] for s in skill_scores]
    values = [s["value"] for s in skill_scores]
    if not labels:
        labels, values = ["No data"], [0]

    angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
    values += values[:1]
    angles += angles[:1]

    fig, ax = plt.subplots(figsize=(6, 6), subplot_kw=dict(polar=True))
    ax.plot(angles, values, color=ACCENT, linewidth=2)
    ax.fill(angles, values, color=ACCENT, alpha=0.25)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(labels, size=9)
    ax.set_ylim(0, 100)
    ax.set_yticks([20, 40, 60, 80, 100])
    ax.set_title("Skill Radar", size=13, pad=20, weight="bold")
    return _fig_to_base64(fig)


def bar_chart(data: Dict[str, float], title: str, top_n: int = 8, horizontal: bool = True) -> str:
    items = sorted(data.items(), key=lambda kv: kv[1], reverse=True)[:top_n]
    if not items:
        items = [("No data", 0)]
    labels = [k for k, _ in items]
    values = [v for _, v in items]

    fig, ax = plt.subplots(figsize=(6, max(3, 0.5 * len(labels))))
    if horizontal:
        ax.barh(labels[::-1], values[::-1], color=ACCENT2)
    else:
        ax.bar(labels, values, color=ACCENT2)
        plt.xticks(rotation=30, ha="right")
    ax.set_title(title, size=13, weight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    return _fig_to_base64(fig)


def donut_chart(counts: Dict[str, int], title: str) -> str:
    labels = [k for k, v in counts.items() if v > 0]
    values = [v for v in counts.values() if v > 0]
    if not values:
        labels, values = ["No data"], [1]

    colors = [ACCENT, ACCENT2, ACCENT3, "#a78bfa", "#34d399", "#fbbf24"]
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.pie(
        values,
        labels=labels,
        autopct="%1.0f%%",
        startangle=90,
        colors=colors[: len(values)] if len(values) <= len(colors) else None,
        wedgeprops=dict(width=0.4, edgecolor="white"),
        textprops={"size": 9},
    )
    ax.set_title(title, size=13, weight="bold")
    return _fig_to_base64(fig)


def career_fit_chart(predictions: List[dict]) -> str:
    labels = [p["role"] for p in predictions]
    values = [p["fit_score"] for p in predictions]
    if not labels:
        labels, values = ["No data"], [0]

    fig, ax = plt.subplots(figsize=(6, max(2.5, 0.5 * len(labels))))
    bars = ax.barh(labels[::-1], values[::-1], color=ACCENT3)
    ax.set_xlim(0, 100)
    ax.set_title("Career Fit", size=13, weight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    for bar, val in zip(bars, values[::-1]):
        ax.text(val + 1, bar.get_y() + bar.get_height() / 2, f"{val}%", va="center", size=8)
    return _fig_to_base64(fig)
