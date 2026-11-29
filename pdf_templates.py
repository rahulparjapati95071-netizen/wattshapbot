"""Structured CBSE Study Material schema, subject themes, and JSON/Markdown parser."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any

from math_renderer import latex_to_clean_unicode

RGB = tuple[int, int, int]


@dataclass(frozen=True)
class PDFPalette:
    """Consistent Navy Blue, Royal Blue, and Cyan educational colour palette."""

    navy: RGB = (15, 23, 42)          # #0F172A - Header banner, primary titles
    royal_blue: RGB = (29, 78, 216)   # #1D4ED8 - H2 headings, primary accents
    cyan: RGB = (8, 145, 178)         # #0891B2 - Subtle cyan highlights, badges
    cyan_soft: RGB = (236, 254, 255)  # #ECFEFF - Reaction / highlight tint
    ice_blue: RGB = (239, 246, 255)   # #EFF6FF - Definition / Q&A header tint
    card_bg: RGB = (248, 250, 252)    # #F8FAFC - Formula / card background
    alt_row: RGB = (241, 245, 249)    # #F1F5F9 - Table alternating row
    border: RGB = (203, 213, 225)     # #CBD5E1 - Subtle borders
    text: RGB = (30, 41, 59)          # #1E293B - Body text
    muted: RGB = (100, 116, 139)      # #64748B - Captions / footers
    white: RGB = (255, 255, 255)


PALETTE = PDFPalette()


@dataclass(frozen=True)
class ParagraphBlock:
    text: str


@dataclass(frozen=True)
class BulletBlock:
    items: list[str]


@dataclass(frozen=True)
class DefinitionBlock:
    term: str
    definition: str
    example: str = ""


@dataclass(frozen=True)
class FormulaBlock:
    name: str
    latex: str
    note: str = ""


@dataclass(frozen=True)
class ReactionBlock:
    name: str
    equation: str
    conditions: str = ""
    explanation: str = ""


@dataclass(frozen=True)
class TableBlock:
    headers: list[str]
    rows: list[list[str]]
    caption: str = ""


@dataclass(frozen=True)
class TimelineBlock:
    events: list[tuple[str, str]]
    title: str = "Key Timeline"


@dataclass(frozen=True)
class GrammarRuleBlock:
    rule: str
    structure: str = ""
    examples: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class QABlock:
    question: str
    answer: str
    marks: str = ""
    formula: str = ""


@dataclass(frozen=True)
class ExamTipBlock:
    title: str
    content: str


ContentBlock = (
    ParagraphBlock
    | BulletBlock
    | DefinitionBlock
    | FormulaBlock
    | ReactionBlock
    | TableBlock
    | TimelineBlock
    | GrammarRuleBlock
    | QABlock
    | ExamTipBlock
)


@dataclass
class StudySection:
    heading: str
    blocks: list[ContentBlock] = field(default_factory=list)


@dataclass
class StudyDocument:
    title: str
    subject: str
    document_type: str
    overview: str = ""
    sections: list[StudySection] = field(default_factory=list)


_SUBJECT_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    (
        "Mathematics",
        (
            "math", "maths", "mathematics", "quadratic", "polynomial", "trigonometry",
            "triangle", "circle", "arithmetic progression", "coordinate", "probability",
            "statistics", "real number", "surface area", "volume", "linear equation", "formula sheet",
        ),
    ),
    (
        "Science",
        (
            "science", "physics", "chemistry", "biology", "photosynthesis", "chemical",
            "reaction", "acid", "base", "salt", "metal", "carbon", "life process",
            "respiration", "heart", "electricity", "ohm", "magnetic", "light", "lens",
            "mirror", "prism", "heredity", "reproduction", "environment",
        ),
    ),
    (
        "Social Science",
        (
            "social", "sst", "history", "geography", "civics", "economics", "nationalism",
            "gandhi", "revolution", "industrialisation", "resource", "agriculture",
            "federalism", "democracy", "power sharing", "money and credit", "globalisation",
        ),
    ),
    (
        "Hindi",
        (
            "hindi", "alankar", "ras", "samas", "vakya", "pad parichay", "kshitij",
            "kritika", "sparsh", "sanchayan", "मुहावरे", "अलंकार", "समास", "रस", "हिंदी",
        ),
    ),
    (
        "English",
        (
            "english", "grammar", "tense", "modal", "determiner", "reported speech",
            "letter", "analytical paragraph", "first flight", "footprints", "lencho",
            "nelson mandela", "poem", "comprehension",
        ),
    ),
]


def detect_subject(topic: str, content: str = "", explicit: str = "") -> str:
    """Detect CBSE Class 10 subject from explicit value, topic, or content."""
    if explicit and explicit.strip():
        clean = explicit.strip()
        if clean.lower() in {"math", "maths", "mathematics"}:
            return "Mathematics"
        if clean.lower() in {"sst", "social science", "social studies"}:
            return "Social Science"
        return clean

    combined = f"{topic} {content[:500]}".lower()
    if re.search(r"[\u0900-\u097f]", combined):
        return "Hindi"

    for subject, keywords in _SUBJECT_KEYWORDS:
        if any(kw in combined for kw in keywords):
            return subject
    return "CBSE Class 10"


def detect_document_type(topic: str, explicit: str = "") -> str:
    """Classify the PDF type (Formula Sheet, Revision Guide, Question Bank, or Study Notes)."""
    if explicit and explicit.strip():
        return explicit.strip()
    lowered = (topic or "").lower()
    if "formula" in lowered:
        return "Formula Sheet"
    if "pyq" in lowered or "question" in lowered or "test" in lowered or "mcq" in lowered:
        return "Question Bank"
    if "revision" in lowered or "summary" in lowered or "cheat" in lowered:
        return "Revision Guide"
    return "Study Notes"


def clean_inline_prose(text: str) -> str:
    """Clean inline markdown, HTML breaks, and $...$ math inside prose text."""
    out = (text or "").strip()
    if not out:
        return ""
    out = re.sub(r"<br\s*/?>", "\n", out, flags=re.IGNORECASE)
    out = re.sub(r"\$\$([^$]+)\$\$", lambda m: latex_to_clean_unicode(m.group(1)), out)
    out = re.sub(r"\$([^$\n]+)\$", lambda m: latex_to_clean_unicode(m.group(1)), out)
    if "\\" in out:
        out = latex_to_clean_unicode(out)
    out = re.sub(r"\b([A-Za-z])_n\b", r"\1ₙ", out)
    out = out.replace("^{2}", "²").replace("^2", "²")
    out = out.replace("^{3}", "³").replace("^3", "³")
    out = re.sub(r"\^\s*°", "°", out)
    out = re.sub(r"\*+([^*\n]+)\*+", r"\1", out)
    out = out.replace("*", "")
    out = re.sub(r"`([^`\n]+)`", r"\1", out)
    out = out.replace("`", "")
    out = re.sub(r"(?<![\w/])_([^_\n]+)_(?![\w/])", r"\1", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    return "\n".join(line.strip() for line in out.splitlines()).strip()


def _strip_code_fences(raw: str) -> str:
    s = (raw or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    return s.strip()


def _repair_truncated_json_doc(candidate: str) -> dict[str, Any] | None:
    """Recover complete metadata and sections when LLM JSON output is truncated."""
    fixed = re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", candidate)
    decoder = json.JSONDecoder()

    def _extract_str(field: str) -> str:
        m = re.search(rf'"{field}"\s*:\s*"((?:[^"\\]|\\.)*)"', fixed)
        if not m:
            return ""
        try:
            return str(json.loads(f'"{m.group(1)}"'))
        except Exception:
            return m.group(1)

    sections: list[dict[str, Any]] = []
    sec_pos = fixed.find('"sections"')
    if sec_pos != -1:
        arr_start = fixed.find("[", sec_pos)
        pos = arr_start + 1 if arr_start != -1 else -1
        while pos != -1 and pos < len(fixed):
            next_brace = fixed.find("{", pos)
            if next_brace == -1:
                break
            try:
                obj, end_idx = decoder.raw_decode(fixed, next_brace)
                if isinstance(obj, dict) and ("heading" in obj or "blocks" in obj or "type" in obj):
                    sections.append(obj)
                pos = end_idx
            except json.JSONDecodeError:
                # Try recovering complete blocks inside a truncated final section
                rem = fixed[next_brace:]
                blk_pos = rem.find('"blocks"')
                if blk_pos != -1:
                    h_m = re.search(r'"heading"\s*:\s*"((?:[^"\\]|\\.)*)"', rem[:blk_pos])
                    b_start = rem.find("[", blk_pos)
                    partial_blocks: list[dict[str, Any]] = []
                    b_cursor = b_start + 1 if b_start != -1 else -1
                    while b_cursor != -1 and b_cursor < len(rem):
                        nb = rem.find("{", b_cursor)
                        if nb == -1:
                            break
                        try:
                            b_obj, b_end = decoder.raw_decode(rem, nb)
                            if isinstance(b_obj, dict) and "type" in b_obj:
                                partial_blocks.append(b_obj)
                            b_cursor = b_end
                        except json.JSONDecodeError:
                            break
                    if partial_blocks:
                        sections.append(
                            {
                                "heading": h_m.group(1) if h_m else "Continued",
                                "blocks": partial_blocks,
                            }
                        )
                break

    if not sections:
        return None

    return {
        "title": _extract_str("title"),
        "subject": _extract_str("subject"),
        "document_type": _extract_str("document_type"),
        "overview": _extract_str("overview") or _extract_str("intro"),
        "sections": sections,
        "examTip": _extract_str("examTip"),
    }


def _try_parse_json_doc(raw: str) -> dict[str, Any] | None:
    candidate = _strip_code_fences(raw)
    if not candidate.startswith("{"):
        return None
    for attempt in (candidate, re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", candidate)):
        try:
            data = json.loads(attempt)
            if isinstance(data, dict) and ("sections" in data or "title" in data):
                return data
        except json.JSONDecodeError:
            continue
    return _repair_truncated_json_doc(candidate)


def _block_from_dict(item: dict[str, Any]) -> ContentBlock | None:
    btype = str(item.get("type", "")).lower().strip()
    if btype == "paragraph":
        txt = clean_inline_prose(str(item.get("text") or item.get("content") or ""))
        return ParagraphBlock(txt) if txt else None

    if btype in {"bullets", "bullet_list", "list"}:
        items = [clean_inline_prose(str(x)) for x in (item.get("items") or item.get("bullets") or [])]
        items = [x for x in items if x]
        return BulletBlock(items) if items else None

    if btype == "definition":
        term = clean_inline_prose(str(item.get("term", "Definition")))
        defn = clean_inline_prose(str(item.get("definition") or item.get("content") or ""))
        example = clean_inline_prose(str(item.get("example", "")))
        return DefinitionBlock(term, defn, example) if defn else None

    if btype == "formula":
        name = clean_inline_prose(str(item.get("name") or item.get("title") or "Key Formula"))
        latex = str(item.get("latex") or item.get("formula") or "").strip()
        note = clean_inline_prose(str(item.get("note") or item.get("meaning") or ""))
        return FormulaBlock(name, latex, note) if latex else None

    if btype == "reaction":
        name = clean_inline_prose(str(item.get("name") or item.get("title") or "Chemical Reaction"))
        eq = str(item.get("equation") or item.get("equation_latex") or item.get("formula") or "").strip()
        cond = clean_inline_prose(str(item.get("conditions", "")))
        expl = clean_inline_prose(str(item.get("explanation", "")))
        return ReactionBlock(name, eq, cond, expl) if eq else None

    if btype == "table":
        headers = [clean_inline_prose(str(h)) for h in (item.get("headers") or [])]
        rows = [[clean_inline_prose(str(c)) for c in r] for r in (item.get("rows") or []) if isinstance(r, list)]
        caption = clean_inline_prose(str(item.get("caption", "")))
        return TableBlock(headers, rows, caption) if (headers and rows) else None

    if btype == "timeline":
        events: list[tuple[str, str]] = []
        for ev in item.get("events") or []:
            if isinstance(ev, dict):
                yr = clean_inline_prose(str(ev.get("year") or ev.get("date") or ""))
                desc = clean_inline_prose(str(ev.get("event") or ev.get("description") or ""))
                if yr or desc:
                    events.append((yr, desc))
        title = clean_inline_prose(str(item.get("title", "Key Timeline")))
        return TimelineBlock(events, title) if events else None

    if btype in {"grammar", "grammar_rule"}:
        rule = clean_inline_prose(str(item.get("rule") or item.get("title") or ""))
        structure = clean_inline_prose(str(item.get("structure", "")))
        examples = [clean_inline_prose(str(e)) for e in (item.get("examples") or []) if str(e).strip()]
        return GrammarRuleBlock(rule, structure, examples) if rule else None

    if btype in {"qa", "question", "solved_example"}:
        q = clean_inline_prose(str(item.get("question", "")))
        a = clean_inline_prose(str(item.get("answer") or item.get("solution") or ""))
        marks = clean_inline_prose(str(item.get("marks", "")))
        formula = str(item.get("formula") or item.get("latex") or "").strip()
        return QABlock(q, a, marks, formula) if (q and a) else None

    if btype in {"exam_tip", "tip"}:
        title = clean_inline_prose(str(item.get("title", "Examiner Tip")))
        content = clean_inline_prose(str(item.get("content") or item.get("text") or ""))
        return ExamTipBlock(title, content) if content else None

    return None


def _parse_json_to_study_doc(topic: str, data: dict[str, Any]) -> StudyDocument:
    title = clean_inline_prose(str(data.get("title") or topic))
    subject = detect_subject(title, json.dumps(data)[:400], str(data.get("subject", "")))
    doc_type = detect_document_type(title, str(data.get("document_type", "")))
    overview = clean_inline_prose(str(data.get("overview") or data.get("intro") or ""))

    sections: list[StudySection] = []
    for raw_sec in data.get("sections") or []:
        if not isinstance(raw_sec, dict):
            continue
        sec_heading = clean_inline_prose(str(raw_sec.get("heading") or raw_sec.get("title") or ""))
        blocks: list[ContentBlock] = []
        for raw_blk in raw_sec.get("blocks") or []:
            if isinstance(raw_blk, dict):
                blk = _block_from_dict(raw_blk)
                if blk is not None:
                    blocks.append(blk)

        # Also tolerate flat section schema (e.g., formula_group / step_by_step / question)
        if not blocks:
            blk = _block_from_dict(raw_sec)
            if blk is not None:
                blocks.append(blk)
        if sec_heading or blocks:
            sections.append(StudySection(sec_heading or "Notes", blocks))

    exam_tip = clean_inline_prose(str(data.get("examTip", "")))
    if exam_tip:
        sections.append(StudySection("Board Exam Tip", [ExamTipBlock("Examiner Tip", exam_tip)]))

    return StudyDocument(title, subject, doc_type, overview, sections)


def _looks_like_formula_line(line: str) -> tuple[str, str] | None:
    """Detect standalone formula lines (never prose sentences or solved examples)."""
    stripped = line.strip()
    stripped = re.sub(r"^[•*\-]+\s*", "", stripped).strip()
    if not stripped or len(stripped) > 105:
        return None
    if "?" in stripped or re.match(
        r"^(?:solved\s+example|example|question|find|given|so|and|where|note)\b",
        stripped,
        re.IGNORECASE,
    ):
        return None

    if re.search(r"\\(?:frac|sqrt|pm|times|cdot|alpha|beta|theta|pi|Sigma|rightarrow|xrightarrow)", stripped):
        if ":" in stripped and stripped.index(":") < 42:
            name, expr = stripped.split(":", 1)
            return clean_inline_prose(name), expr.strip(" `*")
        return "Formula", stripped.strip(" `*")

    if "=" in stripped and not stripped.endswith("."):
        if ":" in stripped and stripped.index(":") < 42:
            name, expr = stripped.split(":", 1)
            clean_expr = expr.strip(" `*")
            if "=" in clean_expr and len(clean_expr) <= 80:
                return clean_inline_prose(name), clean_expr
        else:
            clean_line = clean_inline_prose(stripped)
            if re.match(r"^[A-Za-z0-9_()\s]+\s*=\s*.+$", clean_line) and len(clean_line.split()) <= 10:
                return "Formula", clean_line
    return None


def _clean_document_title(topic: str, subject: str, doc_type: str) -> str:
    raw = clean_inline_prose(topic)
    if not raw:
        return f"CBSE Class 10 {subject} {doc_type}".strip()
    # If topic looks like an informal prompt with typos (e.g. 'make a all formula in the my taex book'), tidy it
    if re.search(r"\b(make|create|taex|textbook|in\s+the\s+my)\b", raw, re.IGNORECASE):
        return f"CBSE Class 10 {subject} — {doc_type}".strip()
    return raw


def _parse_markdown_to_study_doc(topic: str, raw_text: str) -> StudyDocument:
    """Fallback parser that structures Markdown/plain study text into rich PDF blocks."""
    subject = detect_subject(topic, raw_text)
    doc_type = detect_document_type(topic)
    lines = (raw_text or "").splitlines()

    sections: list[StudySection] = []
    current_section = StudySection(heading="Key Concepts")
    pending_bullets: list[str] = []
    overview = ""

    def flush_bullets() -> None:
        nonlocal pending_bullets
        if pending_bullets:
            current_section.blocks.append(BulletBlock(pending_bullets))
            pending_bullets = []

    idx = 0
    while idx < len(lines):
        raw = lines[idx]
        stripped = raw.strip()

        if not stripped:
            flush_bullets()
            idx += 1
            continue

        # Markdown Table
        if stripped.startswith("|") and "|" in stripped[1:]:
            flush_bullets()
            headers: list[str] = []
            rows: list[list[str]] = []
            while idx < len(lines) and lines[idx].strip().startswith("|"):
                cells = [c.strip() for c in lines[idx].strip().strip("|").split("|")]
                if all(re.fullmatch(r"[:\-\s]+", c) for c in cells if c or len(cells) == 1):
                    idx += 1
                    continue
                cleaned_cells = [clean_inline_prose(c) for c in cells]
                if not headers:
                    headers = cleaned_cells
                else:
                    rows.append(cleaned_cells)
                idx += 1
            if headers and rows:
                current_section.blocks.append(TableBlock(headers, rows))
            continue

        # Headings: ### Title or *Title* or numbered "1. Section"
        h_match = re.match(r"^#{1,4}\s+(.+)$", stripped)
        star_heading = re.fullmatch(r"\*+(.+?)\*+", stripped)
        num_heading = re.match(r"^(\d+\.\s+[A-Z][^\n:]{2,60})$", stripped)
        if h_match or star_heading or num_heading:
            flush_bullets()
            heading_text = clean_inline_prose(
                (h_match.group(1) if h_match else star_heading.group(1) if star_heading else num_heading.group(1))
            )
            # Skip redundant top banner heading (e.g. 'CBSE Class 10 Maths Formulas (2026-27 NCERT Syllabus)')
            if not sections and not current_section.blocks and re.search(r"cbse\s+class\s+10", heading_text, re.IGNORECASE):
                idx += 1
                continue
            if current_section.blocks:
                sections.append(current_section)
            current_section = StudySection(heading=heading_text)
            idx += 1
            continue

        # Examiner Tip line
        if re.match(r"^(?:\*+)?Examiner(?:'s)?\s*Tip[:*]*", stripped, re.IGNORECASE):
            flush_bullets()
            tip_body = re.sub(r"^(?:\*+)?Examiner(?:'s)?\s*Tip[:*\s-]*", "", stripped, flags=re.IGNORECASE)
            if tip_body:
                current_section.blocks.append(ExamTipBlock("Examiner Tip", clean_inline_prose(tip_body)))
            idx += 1
            continue

        # Formula / Reaction detection
        formula_hit = _looks_like_formula_line(stripped)
        if formula_hit:
            flush_bullets()
            f_name, f_expr = formula_hit
            if subject == "Science" and ("->" in f_expr or "→" in f_expr or "xrightarrow" in f_expr):
                current_section.blocks.append(ReactionBlock(f_name, f_expr))
            else:
                current_section.blocks.append(FormulaBlock(f_name, f_expr))
            idx += 1
            continue

        # Bullet points
        if re.match(r"^(?:[-•*]|\d+\.)\s+", stripped):
            item_txt = re.sub(r"^(?:[-•*]|\d+\.)\s+", "", stripped)
            pending_bullets.append(clean_inline_prose(item_txt))
            idx += 1
            continue

        flush_bullets()
        para = clean_inline_prose(stripped)
        if para:
            if not sections and not current_section.blocks and not overview:
                overview = para
            else:
                current_section.blocks.append(ParagraphBlock(para))
        idx += 1

    flush_bullets()
    if current_section.blocks:
        sections.append(current_section)

    clean_title = _clean_document_title(topic, subject, doc_type)
    return StudyDocument(
        title=clean_title,
        subject=subject,
        document_type=doc_type,
        overview=overview,
        sections=sections,
    )


def parse_study_document(topic: str, raw_content: str) -> StudyDocument:
    """Parse structured StudyDocument JSON or Markdown study content."""
    data = _try_parse_json_doc(raw_content)
    if data is not None:
        doc = _parse_json_to_study_doc(topic, data)
        if doc.sections:
            return doc

    stripped = _strip_code_fences(raw_content)
    if stripped.startswith("{"):
        from coach_formatter import format_coach_reply

        return _parse_markdown_to_study_doc(topic, format_coach_reply(stripped))
    return _parse_markdown_to_study_doc(topic, raw_content)
