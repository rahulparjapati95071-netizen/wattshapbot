"""Structured CBSE Study Material schema, subject detection, and JSON/Markdown parser."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any

from math_renderer import latex_to_clean_unicode

RGB = tuple[int, int, int]


@dataclass(frozen=True)
class PDFPalette:
    """Academic Navy (#142B4F), Royal Blue (#2563EB), and Teal (#0D9488) palette."""

    navy: RGB = (20, 43, 79)          # #142B4F - Primary
    royal_blue: RGB = (37, 99, 235)   # #2563EB - Secondary
    teal: RGB = (13, 148, 136)        # #0D9488 - Accent
    cyan: RGB = (13, 148, 136)        # Backward-compat alias to Teal accent
    white: RGB = (255, 255, 255)      # #FFFFFF - Background
    light_bg: RGB = (241, 245, 249)   # #F1F5F9 - Light section background
    card_bg: RGB = (248, 250, 252)    # #F8FAFC - Subtle card fill
    ice_blue: RGB = (239, 246, 255)   # #EFF6FF - Soft blue tint
    teal_soft: RGB = (240, 253, 250)  # #F0FDFA - Soft teal tint
    cyan_soft: RGB = (240, 253, 250)  # Backward-compat alias
    alt_row: RGB = (241, 245, 249)    # #F1F5F9 - Alternating table row
    border: RGB = (203, 213, 225)     # #CBD5E1 - Subtle borders
    text: RGB = (30, 41, 59)          # #1E293B - Main text
    muted: RGB = (100, 116, 139)      # #64748B - Secondary text
    warning: RGB = (220, 38, 38)      # #DC2626 - Important warning
    warning_soft: RGB = (254, 242, 242)  # #FEF2F2 - Soft warning tint


PALETTE = PDFPalette()


@dataclass(frozen=True)
class SubheadingBlock:
    title: str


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
    eq_number: str = ""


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
class LetterFormatBlock:
    title: str
    sender: str = ""
    date: str = ""
    receiver: str = ""
    subject: str = ""
    salutation: str = "Sir/Madam,"
    body: list[str] = field(default_factory=list)
    sign_off: str = "Yours sincerely,\n[Name]"


@dataclass(frozen=True)
class DiagramBlock:
    title: str
    diagram_key: str = ""
    caption: str = ""
    labels: list[str] = field(default_factory=list)
    image_data_uri: str = ""
    source_name: str = ""
    creator: str = ""
    license_name: str = ""
    source_url: str = ""
    access_date: str = ""
    origin_type: str = ""
    figure_number: int = 0
    relevance_score: int = 0


@dataclass(frozen=True)
class QABlock:
    question: str
    answer: str
    marks: str = ""
    formula: str = ""
    steps: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ExamTipBlock:
    title: str
    content: str


@dataclass(frozen=True)
class WarningBlock:
    title: str
    content: str


@dataclass(frozen=True)
class RevisionBoxBlock:
    title: str
    points: list[str]


ContentBlock = (
    SubheadingBlock
    | ParagraphBlock
    | BulletBlock
    | DefinitionBlock
    | FormulaBlock
    | ReactionBlock
    | TableBlock
    | TimelineBlock
    | GrammarRuleBlock
    | LetterFormatBlock
    | DiagramBlock
    | QABlock
    | ExamTipBlock
    | WarningBlock
    | RevisionBoxBlock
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
    sub_discipline: str = ""


_SUBJECT_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    (
        "Mathematics",
        (
            "math", "maths", "mathematics", "quadratic", "polynomial", "trigonometry",
            "triangle", "circle", "arithmetic progression", "coordinate", "probability",
            "statistics", "real number", "surface area", "volume", "linear equation", "formula sheet",
            "गणित", "त्रिकोणमिति", "द्विघात", "बहुपद", "समांतर श्रेणी", "त्रिभुज", "वृत्त", "सांख्यिकी", "प्रायिकता",
        ),
    ),
    (
        "Science",
        (
            "science", "physics", "chemistry", "biology", "photosynthesis", "chemical",
            "reaction", "acid", "base", "salt", "metal", "carbon", "life process",
            "respiration", "heart", "electricity", "ohm", "magnetic", "light", "lens",
            "mirror", "prism", "heredity", "reproduction", "environment",
            "विज्ञान", "भौतिक", "रसायन", "जीव विज्ञान", "प्रकाश संश्लेषण", "जैव प्रक्रम",
            "विद्युत", "चुंबकीय", "अम्ल", "क्षार", "लवण", "आनुवंशिकता",
        ),
    ),
    (
        "Social Science",
        (
            "social", "sst", "history", "geography", "civics", "political science",
            "economics", "nationalism", "gandhi", "revolution", "industrialisation",
            "resource", "agriculture", "federalism", "democracy", "power sharing",
            "money and credit", "globalisation", "इतिहास", "भूगोल", "नागरिक शास्त्र",
            "अर्थशास्त्र", "भारत में राष्ट्रवाद", "यूरोप में राष्ट्रवाद", "राष्ट्रवाद",
            "असहयोग", "सविनय अवज्ञा", "नमक यात्रा", "दांडी", "सत्याग्रह", "जलियाँवाला",
            "जलियांवाला", "रॉलेट", "खिलाफत", "भारत माता", "मुद्रण संस्कृति",
            "राजनीतिक दल", "संसाधन एवं विकास", "लोकतंत्र", "सत्ता की साझेदारी", "संघवाद", "वैश्वीकरण",
        ),
    ),
    (
        "Information Technology",
        (
            "information technology", "it 402", "digital documentation", "electronic spreadsheet",
            "database management", "dbms", "sql", "libreoffice", "employability skills",
        ),
    ),
    (
        "Computer Applications",
        (
            "computer application", "html", "css", "cyber ethics", "networking",
            "internet basics", "e-commerce", "python programming",
        ),
    ),
    (
        "Sanskrit",
        (
            "sanskrit", "संस्कृत", "shemushi", "शेमुषी", "sandhi", "सन्धि", "प्रत्यय", "अव्यय",
        ),
    ),
    (
        "Hindi",
        (
            "hindi", "alankar", "ras", "samas", "vakya", "pad parichay", "kshitij",
            "kritika", "sparsh", "sanchayan", "मुहावरे", "अलंकार", "समास", "रस", "हिंदी",
            "पद परिचय", "वाक्य", "व्याकरण", "सूरदास", "तुलसीदास",
        ),
    ),
    (
        "English",
        (
            "english", "grammar", "tense", "modal", "determiner", "reported speech",
            "letter", "analytical paragraph", "first flight", "footprints", "lencho",
            "nelson mandela", "poem", "comprehension", "extract",
        ),
    ),
]


def detect_subject(topic: str, content: str = "", explicit: str = "") -> str:
    """Detect CBSE Class 10 subject from explicit value, topic, or content."""
    combined = f"{topic} {content[:700]}".lower()
    if explicit and explicit.strip():
        clean = explicit.strip()
        lowered = clean.lower()
        if lowered in {"math", "maths", "mathematics", "mathematics (standard)", "maths standard"}:
            return "Mathematics"
        if lowered in {"sst", "social science", "social studies", "history", "geography", "political science", "civics", "economics"}:
            return "Social Science"
        if lowered in {"physics", "chemistry", "biology"}:
            return "Science"
        if lowered in {"it", "information technology", "it (402)"}:
            return "Information Technology"
        if lowered in {"ca", "computer applications", "computer"}:
            return "Computer Applications"
        # If LLM set subject to the output language ("Hindi"/"English") for a History/Science/Maths chapter,
        # prefer the actual academic subject detected from topic/content.
        if lowered in {"hindi", "english"}:
            for subject, keywords in _SUBJECT_KEYWORDS:
                if subject in {"Hindi", "English", "Sanskrit"}:
                    continue
                if any(kw in combined for kw in keywords):
                    return subject
        return clean

    for subject, keywords in _SUBJECT_KEYWORDS:
        if any(kw in combined for kw in keywords):
            return subject

    if re.search(r"[\u0900-\u097f]", combined):
        return "Hindi"
    return "CBSE Class 10"


def detect_sub_discipline(subject: str, topic: str, content: str = "") -> str:
    """Detect optional subject sub-discipline (e.g., History/Geography/Civics/Economics or Physics/Chemistry/Biology)."""
    combined = f"{topic} {content[:600]}".lower()
    if subject == "Social Science":
        if any(k in combined for k in (
            "history", "nationalism", "gandhi", "revolution", "print culture",
            "राष्ट्रवाद", "इतिहास", "असहयोग", "सविनय अवज्ञा", "नमक यात्रा", "सत्याग्रह", "जलियाँवाला", "जलियांवाला", "गांधी", "मुद्रण",
        )):
            return "History"
        if any(k in combined for k in ("geography", "resource", "agriculture", "mineral", "manufacturing", "भूगोल", "संसाधन", "कृषि", "खनिज")):
            return "Geography"
        if any(k in combined for k in ("civics", "political", "federalism", "power sharing", "democracy", "नागरिक शास्त्र", "राजनीतिक", "सत्ता", "संघवाद", "लोकतंत्र")):
            return "Political Science"
        if any(k in combined for k in ("economics", "development", "money", "credit", "globalisation", "sectors", "अर्थशास्त्र", "विकास", "मुद्रा", "वैश्वीकरण")):
            return "Economics"
    elif subject == "Science":
        if any(k in combined for k in ("physics", "ohm", "light", "mirror", "lens", "electricity", "magnetic", "prism", "भौतिक", "प्रकाश", "विद्युत")):
            return "Physics"
        if any(k in combined for k in ("chemistry", "reaction", "acid", "base", "salt", "metal", "carbon", "nahco", "co2", "रसायन", "अम्ल", "क्षार")):
            return "Chemistry"
        if any(k in combined for k in ("biology", "photosynthesis", "heart", "respiration", "life process", "heredity", "reproduction", "जीव विज्ञान", "जैव प्रक्रम")):
            return "Biology"
    return ""


def detect_document_type(topic: str, explicit: str = "") -> str:
    """Classify the PDF type (Formula Sheet, Revision Notes, Question Bank, or Complete Notes)."""
    if explicit and explicit.strip():
        return explicit.strip()
    lowered = (topic or "").lower()
    if "formula" in lowered:
        return "Formula Sheet"
    if "pyq" in lowered or "question" in lowered or "test" in lowered or "mcq" in lowered or "bank" in lowered:
        return "Question Bank"
    if "revision" in lowered or "summary" in lowered or "cheat" in lowered:
        return "Revision Notes"
    return "Study Notes"


def clean_inline_prose(text: str) -> str:
    """Clean inline markdown, HTML breaks, and $...$ math inside prose text while preserving Unicode & Devanagari."""
    out = (text or "").strip()
    if not out:
        return ""
    out = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), out)
    out = out.replace("\u00a0", " ")
    out = re.sub(r"<br\s*/?>", "\n", out, flags=re.IGNORECASE)
    out = re.sub(r"\$\$([^$]+)\$\$", lambda m: latex_to_clean_unicode(m.group(1)), out)
    out = re.sub(r"\$([^$\n]+)\$", lambda m: latex_to_clean_unicode(m.group(1)), out)
    if "\\" in out:
        out = latex_to_clean_unicode(out)
    else:
        # Handle bare superscripts/subscripts like a_n, H_2O, 10^{-3}, x^2 even without backslashes
        out = latex_to_clean_unicode(out) if re.search(r"_[0-9{ni]|\^[0-9{ni\-+]", out) else out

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
        "sub_discipline": _extract_str("sub_discipline"),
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
    if btype in {"subheading", "h3"}:
        title = clean_inline_prose(str(item.get("title") or item.get("text") or ""))
        return SubheadingBlock(title) if title else None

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
        eq_num = clean_inline_prose(str(item.get("eq_number") or ""))
        return FormulaBlock(name, latex, note, eq_num) if latex else None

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

    if btype in {"letter", "letter_format"}:
        title = clean_inline_prose(str(item.get("title") or "Formal Letter Format"))
        body = [clean_inline_prose(str(p)) for p in (item.get("body") or []) if str(p).strip()]
        return LetterFormatBlock(
            title=title,
            sender=clean_inline_prose(str(item.get("sender", ""))),
            date=clean_inline_prose(str(item.get("date", ""))),
            receiver=clean_inline_prose(str(item.get("receiver", ""))),
            subject=clean_inline_prose(str(item.get("subject", ""))),
            salutation=clean_inline_prose(str(item.get("salutation", "Sir/Madam,"))),
            body=body,
            sign_off=clean_inline_prose(str(item.get("sign_off", "Yours sincerely,\n[Name]"))),
        )

    if btype in {"diagram", "image"}:
        title = clean_inline_prose(str(item.get("title") or item.get("caption") or "Diagram"))
        diagram_key = str(item.get("diagram_key") or item.get("key") or title).strip()
        caption = clean_inline_prose(str(item.get("caption", "")))
        labels = [clean_inline_prose(str(lb)) for lb in (item.get("labels") or []) if str(lb).strip()]
        data_uri = str(item.get("image_data_uri") or item.get("data_uri") or "").strip()
        return DiagramBlock(
            title=title,
            diagram_key=diagram_key,
            caption=caption,
            labels=labels,
            image_data_uri=data_uri,
            source_name=clean_inline_prose(str(item.get("source_name", ""))),
            creator=clean_inline_prose(str(item.get("creator", ""))),
            license_name=clean_inline_prose(str(item.get("license_name", ""))),
            source_url=str(item.get("source_url", "")).strip(),
            access_date=str(item.get("access_date", "")).strip(),
            origin_type=str(item.get("origin_type", "")).strip(),
            figure_number=int(item.get("figure_number") or 0),
            relevance_score=int(item.get("relevance_score") or 0),
        )

    if btype in {"qa", "question", "solved_example"}:
        q = clean_inline_prose(str(item.get("question", "")))
        a = clean_inline_prose(str(item.get("answer") or item.get("solution") or ""))
        marks = clean_inline_prose(str(item.get("marks", "")))
        formula = str(item.get("formula") or item.get("latex") or "").strip()
        steps = [clean_inline_prose(str(s)) for s in (item.get("steps") or []) if str(s).strip()]
        return QABlock(q, a, marks, formula, steps) if (q and (a or steps)) else None

    if btype in {"exam_tip", "tip"}:
        title = clean_inline_prose(str(item.get("title", "Examiner Tip")))
        content = clean_inline_prose(str(item.get("content") or item.get("text") or ""))
        return ExamTipBlock(title, content) if content else None

    if btype in {"warning", "mistake", "caution"}:
        title = clean_inline_prose(str(item.get("title", "Common Mistake to Avoid")))
        content = clean_inline_prose(str(item.get("content") or item.get("text") or ""))
        return WarningBlock(title, content) if content else None

    if btype in {"revision", "revision_box", "summary"}:
        title = clean_inline_prose(str(item.get("title", "Quick Revision Summary")))
        pts = [clean_inline_prose(str(p)) for p in (item.get("points") or item.get("items") or []) if str(p).strip()]
        return RevisionBoxBlock(title, pts) if pts else None

    return None


def _parse_json_to_study_doc(topic: str, data: dict[str, Any]) -> StudyDocument:
    title = clean_inline_prose(str(data.get("title") or topic))
    raw_preview = json.dumps(data, ensure_ascii=False)[:600]
    subject = detect_subject(title, raw_preview, str(data.get("subject", "")))
    sub_disc = clean_inline_prose(str(data.get("sub_discipline", ""))) or detect_sub_discipline(subject, title, raw_preview)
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

        if not blocks:
            blk = _block_from_dict(raw_sec)
            if blk is not None:
                blocks.append(blk)
        if sec_heading or blocks:
            sections.append(StudySection(sec_heading or "Notes", blocks))

    exam_tip = clean_inline_prose(str(data.get("examTip", "")))
    if exam_tip:
        sections.append(StudySection("Board Exam Tip", [ExamTipBlock("Examiner Tip", exam_tip)]))

    return StudyDocument(title, subject, doc_type, overview, sections, sub_discipline=sub_disc)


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

    if re.search(r"\\(?:frac|sqrt|pm|times|cdot|alpha|beta|theta|pi|Sigma|rightarrow|xrightarrow|ce)", stripped):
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
    if re.search(r"\b(make|create|taex|textbook|in\s+the\s+my)\b", raw, re.IGNORECASE):
        return f"CBSE Class 10 {subject} — {doc_type}".strip()
    return raw


def _parse_markdown_to_study_doc(topic: str, raw_text: str) -> StudyDocument:
    """Fallback parser that structures Markdown/plain study text into rich PDF blocks."""
    subject = detect_subject(topic, raw_text)
    sub_disc = detect_sub_discipline(subject, topic, raw_text)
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

        # Subheading ### or #### inside a section
        sub_h = re.match(r"^#{3,4}\s+(.+)$", stripped)
        if sub_h and (sections or current_section.blocks):
            flush_bullets()
            sub_txt = clean_inline_prose(sub_h.group(1))
            if sub_txt:
                current_section.blocks.append(SubheadingBlock(sub_txt))
            idx += 1
            continue

        # Section Headings: # / ## Title or *Title* or numbered "1. Section"
        h_match = re.match(r"^#{1,2}\s+(.+)$", stripped)
        star_heading = re.fullmatch(r"\*+(.+?)\*+", stripped)
        num_heading = re.match(r"^(\d+\.\s+[^\n:]{2,60})$", stripped)
        if h_match or star_heading or num_heading:
            flush_bullets()
            heading_text = clean_inline_prose(
                (h_match.group(1) if h_match else star_heading.group(1) if star_heading else num_heading.group(1))
            )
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
            if subject == "Science" and ("->" in f_expr or "→" in f_expr or "xrightarrow" in f_expr or "\\ce" in f_expr):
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
        sub_discipline=sub_disc,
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
