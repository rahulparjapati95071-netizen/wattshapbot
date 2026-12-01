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
    (r"\\mp", "∓"),
    (r"\\times", "×"),
    (r"\\div", "÷"),
    (r"\\neq", "≠"),
    (r"\\leq?", "≤"),
    (r"\\geq?", "≥"),
    (r"\\approx", "≈"),
    (r"\\equiv", "≡"),
    (r"\\cong", "≅"),
    (r"\\sim", "∼"),
    (r"\\nparallel", "∦"),
    (r"\\parallel", "∥"),
    (r"\\perp", "⊥"),
    (r"\\measuredangle", "∡"),
    (r"\\angle\s*", "∠"),
    (r"\\triangle\s*", "△"),
    (r"\\therefore", "∴"),
    (r"\\because", "∵"),
    (r"\\alpha", "α"),
    (r"\\beta", "β"),
    (r"\\gamma", "γ"),
    (r"\\theta", "θ"),
    (r"\\phi", "φ"),
    (r"\\lambda", "λ"),
    (r"\\mu", "μ"),
    (r"\\rho", "ρ"),
    (r"\\sigma", "σ"),
    (r"\\omega", "ω"),
    (r"\\Omega", "Ω"),
    (r"\\pi", "π"),
    (r"\\Delta", "Δ"),
    (r"\\Sigma|\\sum", "Σ"),
    (r"\\infty", "∞"),
    (r"\\in\b", "∈"),
    (r"\\notin\b", "∉"),
    (r"\\subset(?:eq)?\b", "⊂"),
    (r"\\cup\b", "∪"),
    (r"\\cap\b", "∩"),
    (r"\\forall\b", "∀"),
    (r"\\exists\b", "∃"),
    (r"\\implies|\\Rightarrow", "⇒"),
    (r"\\iff|\\Leftrightarrow", "⇔"),
    (r"\\leftrightarrow", "⇌"),
    (r"\\longleftarrow|\\leftarrow", "←"),
    (r"\\longrightarrow|\\rightarrow|\\to\b", "→"),
    (r"\\quad|\\qquad|\\,|\\;|\\:", " "),
    (r"\\!", ""),
    (r"\\cdot", "·"),
]


SUBSCRIPT_MAP = str.maketrans(
    "0123456789+-=()aehijklmnoprstuvx",
    "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ",
)
SUPERSCRIPT_MAP = str.maketrans(
    "0123456789+-=()ni",
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ",
)


def _replace_subscript(match: re.Match[str]) -> str:
    content = match.group(1) or match.group(2) or match.group(3) or ""
    return content.translate(SUBSCRIPT_MAP)


def _replace_superscript(match: re.Match[str]) -> str:
    content = match.group(1) or match.group(2) or match.group(3) or ""
    return content.translate(SUPERSCRIPT_MAP)


def _expand_ce_chat(text: str) -> str:
    """Convert \\ce{...} chemical notation into clean Unicode reaction text."""
    pattern = re.compile(r"\\ce\{((?:[^{}]|\{[^{}]*\})*)\}")

    def _fmt(match: re.Match[str]) -> str:
        body = match.group(1).strip()
        body = body.replace("<=>", " ⇌ ").replace("<->", " ⇌ ")
        body = body.replace("->", " → ").replace("<-", " ← ")
        body = re.sub(r"(?<=[A-Za-z)\]])(\d+)", lambda dm: dm.group(1).translate(SUBSCRIPT_MAP), body)
        body = re.sub(r"\^\{([0-9]*[+-])\}", lambda cm: cm.group(1).translate(SUPERSCRIPT_MAP), body)
        return body

    prev = None
    out = text
    while prev != out:
        prev = out
        out = pattern.sub(_fmt, out)
    return out


def _format_frac(match: re.Match[str]) -> str:
    num = match.group(1).strip()
    den = match.group(2).strip()
    num_fmt = num if re.match(r"^[A-Za-z0-9.]+$", num) else f"({num})"
    den_fmt = den if re.match(r"^[A-Za-z0-9.]+$", den) else f"({den})"
    return f"{num_fmt}/{den_fmt}"


def days_until_board_exam(now_ist: datetime | None = None) -> int:
    """Return non-negative days remaining until CBSE Class 10 Boards (Feb 16, 2027)."""
    current = (now_ist or datetime.now(IST)).date()
    return max(0, (BOARD_EXAM_DATE - current).days)


def latex_to_unicode(text: str) -> str:
    """Convert common KaTeX/LaTeX math snippets into clean chat-readable text."""
    if not text:
        return ""

    cleaned = text.replace("$", "")
    cleaned = re.sub(r"\\\[|\\\]|\\\(|\\\)", "", cleaned)
    cleaned = re.sub(
        r"\\(?:begin|end)\{(?:aligned|align\*?|gather\*?|cases|array)\}(?:\{[^{}]*\})?",
        "",
        cleaned,
    )
    if r"\ce{" in cleaned:
        cleaned = _expand_ce_chat(cleaned)

    cleaned = re.sub(r"\\left\s*([(\[{|.])", r"\1", cleaned)
    cleaned = re.sub(r"\\right\s*([)\]}|.])", r"\1", cleaned)
    cleaned = re.sub(r"\\(?:left|right)\b", "", cleaned)

    # Unwrap \text{...}, \mathrm{...}, etc. iteratively so nested braces flatten cleanly.
    for _ in range(4):
        cleaned = re.sub(
            r"\\(?:text|mathrm|mathbf|textbf|textit|operatorname)\{([^{}]*)\}",
            r"\1",
            cleaned,
        )

    cleaned = re.sub(
        r"\\xrightarrow\[([^\]]*)\]\{([^{}]*)\}",
        lambda m: f" → ({m.group(2).strip()} / {m.group(1).strip()}) "
        if m.group(1).strip() and m.group(2).strip()
        else f" → ({(m.group(2) or m.group(1)).strip()}) ",
        cleaned,
    )
    cleaned = re.sub(r"\\xrightarrow\{([^{}]*)\}", r" → (\1) ", cleaned)

    cleaned = cleaned.replace(r"\tfrac", r"\frac").replace(r"\dfrac", r"\frac")
    cleaned = re.sub(r"\\displaystyle\b", "", cleaned)

    # Convert fractions and square roots iteratively for nested expressions.
    for _ in range(4):
        cleaned = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", _format_frac, cleaned)
        cleaned = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", cleaned)

    cleaned = re.sub(r"\^\s*\{\s*\\circ\s*\}|\^\s*\\circ|\\circ|\\degree\b", "°", cleaned)
    cleaned = re.sub(
        r"\\(sin|cos|tan|cosec|csc|sec|cot|log|ln|lim|max|min)\b",
        r"\1",
        cleaned,
    )

    for pattern, symbol in LATEX_REPLACEMENTS:
        cleaned = re.sub(pattern, symbol, cleaned)

    cleaned = re.sub(r"\\bar\{([A-Za-z0-9])\}", lambda m: f"{m.group(1)}\u0304", cleaned)
    cleaned = re.sub(r"\\(?:overline|vec|hat|bar)\{([^{}]+)\}", r"\1", cleaned)

    cleaned = re.sub(
        r"_\{([0-9+\-=()aehijklmnoprstuvx]+)\}|_([0-9])|(?<=[A-Za-z0-9)\]])_([ni])(?![A-Za-z0-9_])",
        _replace_subscript,
        cleaned,
    )
    cleaned = re.sub(
        r"\^\{([0-9+\-=()ni]+)\}|\^([0-9])|\^([ni])(?![A-Za-z0-9_])",
        _replace_superscript,
        cleaned,
    )

    cleaned = cleaned.replace(r"\{", "{").replace(r"\}", "}")
    cleaned = re.sub(r"\\[a-zA-Z]+", "", cleaned)
    cleaned = re.sub(r"\{([A-Za-z0-9+\-*/=.]+)\}", r"\1", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    return cleaned.strip()


def _format_markdown_table(table_lines: list[str]) -> list[str]:
    """Convert Markdown pipe tables into mobile-friendly structured lines or compact monospace."""
    rows: list[list[str]] = []
    for raw in table_lines:
        stripped = raw.strip().strip("|")
        cells = [c.strip() for c in stripped.split("|")]
        if all(re.match(r"^:?-{2,}:?$", c) or c == "" for c in cells):
            continue
        rows.append(cells)

    if not rows:
        return table_lines

    headers = rows[0]
    data_rows = rows[1:]
    if not data_rows:
        return [f"• {' | '.join(headers)}"]

    col_count = max(len(r) for r in rows)
    padded = [r + [""] * (col_count - len(r)) for r in rows]
    col_widths = [max(len(r[i]) for r in padded) for i in range(col_count)]
    total_width = sum(col_widths) + (3 * max(0, col_count - 1))

    if total_width <= 38:
        rendered = ["```"]
        for idx, row in enumerate(padded):
            rendered.append(" | ".join(cell.ljust(col_widths[i]) for i, cell in enumerate(row)).rstrip())
            if idx == 0:
                rendered.append("-+-".join("-" * w for w in col_widths))
        rendered.append("```")
        return rendered

    out: list[str] = []
    for row in data_rows:
        lead = row[0] if row else ""
        details = []
        for idx in range(1, len(row)):
            hdr = headers[idx] if idx < len(headers) and headers[idx] else f"Col {idx + 1}"
            if row[idx]:
                details.append(f"{hdr}: {row[idx]}")
        if lead and details:
            out.append(f"• *{lead}* — {'; '.join(details)}")
        elif lead:
            out.append(f"• *{lead}*")
        elif details:
            out.append(f"• {'; '.join(details)}")
    return out


def _convert_markdown_tables(text: str) -> str:
    """Detect Markdown tables in text and convert them into chat-safe blocks."""
    lines = text.splitlines()
    out: list[str] = []
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if "|" in line and line.strip().startswith("|"):
            tbl: list[str] = []
            while idx < len(lines) and "|" in lines[idx] and lines[idx].strip().startswith("|"):
                tbl.append(lines[idx])
                idx += 1
            if len(tbl) >= 2:
                out.extend(_format_markdown_table(tbl))
            else:
                out.extend(tbl)
            continue
        out.append(line)
        idx += 1
    return "\n".join(out)


def _normalize_plain_markdown(text: str) -> str:
    """Convert standard Markdown headings/bold/bullets/tables into clean chat formatting."""
    cleaned = _convert_markdown_tables(text)
    cleaned = re.sub(r"\*\*([^*\n]+)\*\*", r"*\1*", cleaned)
    cleaned = re.sub(r"^[ \t]*-{3,}[ \t]*$", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(
        r"^#{1,6}[ \t]+(.+?)[ \t]*$",
        lambda m: f"*{m.group(1).strip().strip('*').strip()}*",
        cleaned,
        flags=re.MULTILINE,
    )
    cleaned = re.sub(r"^[ \t]*[\*\-][ \t]+", "• ", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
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
        example = latex_to_unicode(str(section.get("example", "")))
        key_point = latex_to_unicode(str(section.get("keyPoint", "")))
        lines.append(f"*{term}:* {defn}")
        if formula:
            lines.append(f"Formula: `{formula}`")
        if example:
            lines.append(f"Example: {example}")
        if key_point:
            lines.append(f"_Key Point:_ {key_point}")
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


def _strip_code_fences(text: str) -> str:
    """Remove surrounding markdown code fences like ```json ... ``` if present."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    return stripped.strip()


def _parse_json_lenient(text: str) -> dict[str, Any] | None:
    """Parse Study Coach JSON even if wrapped in code fences or containing unescaped LaTeX."""
    candidate = _strip_code_fences(text)
    if not candidate.startswith("{"):
        return None

    for attempt in (
        candidate,
        re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", candidate),
    ):
        try:
            parsed = json.loads(attempt)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    return None


def _extract_partial_json_text(text: str) -> str:
    """Recover readable text if the backend returned truncated/malformed JSON."""
    fields = re.findall(
        r'"(?:title|intro|term|definition|formula|content|question|answer|step|summary|examTip)"\s*:\s*"((?:[^"\\]|\\.)*)"',
        text,
    )
    if fields:
        cleaned_parts: list[str] = []
        for raw_val in fields:
            unescaped = raw_val.replace('\\"', '"').replace("\\n", "\n")
            val = latex_to_unicode(unescaped)
            if val and val not in cleaned_parts:
                cleaned_parts.append(val)
        if cleaned_parts:
            return "\n\n".join(cleaned_parts)
    return latex_to_unicode(text)


def format_coach_reply(raw_reply: str) -> str:
    """Convert Study Coach JSON or plain-text reply into formatted chat text."""
    text = (raw_reply or "").strip()
    if not text:
        return "Sorry, I received an empty response. Please send your question again."

    payload = _parse_json_lenient(text)
    if payload is None:
        if _strip_code_fences(text).startswith("{"):
            return _extract_partial_json_text(text)
        return _normalize_plain_markdown(latex_to_unicode(text))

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
    return rendered or _extract_partial_json_text(text)


def split_whatsapp_message(text: str, max_chars: int = WHATSAPP_CHUNK_LIMIT) -> list[str]:
    """Split a long reply cleanly along logical section/paragraph boundaries."""
    cleaned = text.strip()
    if len(cleaned) <= max_chars:
        return [cleaned] if cleaned else []

    sections = [sec.strip() for sec in re.split(r"\n{2,}", cleaned) if sec.strip()]
    chunks: list[str] = []
    current = ""

    def _flush_lines(block: str) -> None:
        nonlocal current
        for line in block.splitlines():
            candidate = f"{current}\n{line}".strip() if current else line
            if len(candidate) <= max_chars:
                current = candidate
                continue
            if current:
                chunks.append(current)
                current = ""
            while len(line) > max_chars:
                chunks.append(line[:max_chars])
                line = line[max_chars:]
            current = line

    for sec in sections:
        candidate = f"{current}\n\n{sec}" if current else sec
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        if len(sec) <= max_chars:
            current = sec
        else:
            _flush_lines(sec)

    if current:
        chunks.append(current)

    return chunks
