"""Format CBSE Class 10 AI Study Coach JSON & LaTeX output for WhatsApp."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import re
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))
BOARD_EXAM_DATE = date(2027, 2, 16)
WHATSAPP_CHUNK_LIMIT = 3800

LATEX_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\\propto", "∝"),
    (r"\\pm", "±"),
    (r"\\times", "×"),
    (r"\\div", "÷"),
    (r"\\neq", "≠"),
    (r"\\leq?", "≤"),
    (r"\\geq?", "≥"),
    (r"\\approx", "≈"),
    (r"\\theta", "θ"),
    (r"\\pi", "π"),
    (r"\\Delta", "Δ"),
    (r"\\implies", "⇒"),
    (r"\\iff", "⇔"),
    (r"\\rightarrow|\\to", "→"),
    (r"\\quad|\\qquad", " "),
    (r"\\cdot", "·"),
]


def days_until_board_exam(now_ist: datetime | None = None) -> int:
    """Return non-negative days remaining until CBSE Class 10 Boards (Feb 16, 2027)."""
    current = (now_ist or datetime.now(IST)).date()
    return max(0, (BOARD_EXAM_DATE - current).days)


def latex_to_unicode(text: str) -> str:
    """Convert common KaTeX/LaTeX math snippets into clean WhatsApp-readable text."""
    if not text:
        return ""

    cleaned = text.replace("$", "")
    cleaned = re.sub(r"\\text\{([^{}]*)\}", r"\1", cleaned)

    # Convert simple fractions and square roots iteratively for nested expressions.
    for _ in range(3):
        cleaned = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", cleaned)
        cleaned = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", cleaned)

    for pattern, symbol in LATEX_REPLACEMENTS:
        cleaned = re.sub(pattern, symbol, cleaned)

    cleaned = cleaned.replace("^2", "²").replace("^{2}", "²")
    cleaned = cleaned.replace("^3", "³").replace("^{3}", "³")
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip()


def _format_section(section: dict[str, Any]) -> list[str]:
    """Render a single structured Study Coach section into WhatsApp lines."""
    sec_type = section.get("type", "")
    lines: list[str] = []

    if sec_type == "heading":
        content = latex_to_unicode(str(section.get("content", "")))
        if content:
            lines.append(f"*{content}*")
        return lines

    if sec_type == "paragraph":
        content = latex_to_unicode(str(section.get("content", "")))
        if content:
            lines.append(content)
        return lines

    if sec_type == "definition":
        term = section.get("term", "Definition")
        defn = latex_to_unicode(str(section.get("definition", "")))
        formula = latex_to_unicode(str(section.get("formula", "")))
        lines.append(f"*{term}:* {defn}")
        if formula:
            lines.append(f"Formula: `{formula}`")
        return lines

    if sec_type == "formula_group":
        title = section.get("title", "Key Formulas")
        lines.append(f"*{title}*")
        for item in section.get("items") or []:
            name = item.get("name", "Formula")
            formula = latex_to_unicode(str(item.get("formula", "")))
            meaning = latex_to_unicode(str(item.get("meaning", "")))
            note = latex_to_unicode(str(item.get("note", "")))
            lines.append(f"• *{name}:* `{formula}`")
            if meaning:
                lines.append(f"  {meaning}")
            if note:
                lines.append(f"  _Note:_ {note}")
        return lines

    if sec_type == "question":
        marks = section.get("marks")
        marks_tag = f" ({marks}M)" if marks else ""
        q_text = latex_to_unicode(str(section.get("question", "")))
        ans = latex_to_unicode(str(section.get("answer", "")))
        lines.append(f"*Question{marks_tag}:* {q_text}")
        if ans:
            lines.append(f"*Answer:* {ans}")
        return lines

    if sec_type == "step_by_step":
        title = section.get("title", "Step-by-Step Solution")
        lines.append(f"*{title}*")
        for idx, step in enumerate(section.get("steps") or [], start=1):
            num = step.get("number", idx)
            s_title = latex_to_unicode(str(step.get("title", "")))
            body = latex_to_unicode(str(step.get("step", "")))
            formula = latex_to_unicode(str(step.get("formula", "")))
            header = f"{num}. *{s_title}:* " if s_title else f"{num}. "
            lines.append(f"{header}{body}".strip())
            if formula:
                lines.append(f"   `{formula}`")
        return lines

    if sec_type == "exam_tip":
        title = section.get("title", "Board Exam Tip")
        content = latex_to_unicode(str(section.get("content", "")))
        if content:
            lines.append(f"*{title}:* {content}")
        return lines

    # Generic fallback for any additional section schema (lists, tables, notes).
    title = section.get("title")
    if title:
        lines.append(f"*{latex_to_unicode(str(title))}*")
    for key in ("content", "description", "text"):
        val = section.get(key)
        if val:
            lines.append(latex_to_unicode(str(val)))
    for item in section.get("items") or section.get("bullets") or []:
        lines.append(f"• {latex_to_unicode(str(item))}")
    return lines


def format_coach_reply(raw_reply: str) -> str:
    """Convert Study Coach JSON or plain-text reply into formatted WhatsApp text."""
    text = (raw_reply or "").strip()
    if not text:
        return "Sorry, empty response mila. Kripya apna sawal dobara bhejein."

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return latex_to_unicode(text)

    if not isinstance(payload, dict):
        return latex_to_unicode(text)

    blocks: list[str] = []
    title = latex_to_unicode(str(payload.get("title", "")))
    if title:
        blocks.append(f"*{title}*")

    intro = latex_to_unicode(str(payload.get("intro", "")))
    if intro:
        blocks.append(intro)

    for section in payload.get("sections") or []:
        if isinstance(section, dict):
            sec_lines = _format_section(section)
            if sec_lines:
                blocks.append("\n".join(sec_lines))

    summary = latex_to_unicode(str(payload.get("summary", "")))
    if summary:
        blocks.append(f"*Quick Summary:* {summary}")

    exam_tip = latex_to_unicode(str(payload.get("examTip", "")))
    if exam_tip:
        blocks.append(f"*Examiner Tip:* {exam_tip}")

    rendered = "\n\n".join(blocks).strip()
    return rendered or latex_to_unicode(text)


def split_whatsapp_message(text: str, max_chars: int = WHATSAPP_CHUNK_LIMIT) -> list[str]:
    """Split a long reply into WhatsApp-safe chunks along line boundaries."""
    cleaned = text.strip()
    if len(cleaned) <= max_chars:
        return [cleaned] if cleaned else []

    chunks: list[str] = []
    current = ""
    for line in cleaned.splitlines():
        candidate = f"{current}\n{line}".strip() if current else line
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if current:
            chunks.append(current)
            current = ""

        # Hard-wrap an unusually long single line.
        while len(line) > max_chars:
            chunks.append(line[:max_chars])
            line = line[max_chars:]
        current = line

    if current:
        chunks.append(current)

    return chunks
