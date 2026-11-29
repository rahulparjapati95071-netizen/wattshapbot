"""Clean A4 PDF generator for CBSE Class 10 AI Study Coach notes & answers."""

from __future__ import annotations

from datetime import datetime
import re
import unicodedata

from fpdf import FPDF
from fpdf.fonts import FontFace

from coach_formatter import IST, days_until_board_exam

PDF_CHAR_MAP: dict[str, str] = {
    "\u2022": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2192": "->",
    "\u21d2": "=>",
    "\u21d4": "<=>",
    "\u221a": "sqrt",
    "\u221d": "proportional to",
    "\u22a5": "perpendicular to",
    "\u2225": "||",
    "\u2220": "angle ",
    "\u221e": "infinity",
    "\u2208": "in",
    "\u222a": "U",
    "\u2229": "intersection",
    "\u2211": "Sigma ",
    "\u03a3": "Sigma ",
    "\u03b1": "alpha",
    "\u03b2": "beta",
    "\u03b3": "gamma",
    "\u03b8": "theta",
    "\u03c0": "pi",
    "\u0394": "Delta ",
    "\u2260": "!=",
    "\u2264": "<=",
    "\u2265": ">=",
    "\u2248": "~=",
    "\u0304": "_bar",
    "\u2080": "0",
    "\u2081": "1",
    "\u2082": "2",
    "\u2083": "3",
    "\u2084": "4",
    "\u2085": "5",
    "\u2086": "6",
    "\u2087": "7",
    "\u2088": "8",
    "\u2089": "9",
    "\u2099": "_n",
    "\u1d62": "_i",
    "\u2093": "_x",
    "\u2070": "^0",
    "\u00b9": "^1",
    "\u2074": "^4",
    "\u2075": "^5",
    "\u2076": "^6",
    "\u2077": "^7",
    "\u2078": "^8",
    "\u2079": "^9",
    "\u207f": "^n",
}


def to_pdf_safe_text(text: str) -> str:
    """Convert Unicode math/Greek symbols & emojis into Latin-1-safe text for Helvetica."""
    out = unicodedata.normalize("NFC", text or "")
    for src, dst in PDF_CHAR_MAP.items():
        out = out.replace(src, dst)
    # Strip remaining non-latin-1 glyphs (e.g., emojis) cleanly.
    out = out.encode("latin-1", "ignore").decode("latin-1")
    out = re.sub(r"[ \t]{2,}", " ", out)
    return out.strip()


def make_pdf_filename(topic: str) -> str:
    """Build a safe downloadable PDF filename from a topic string."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", (topic or "Study_Notes")).strip("_")
    slug = slug[:48] or "Study_Notes"
    return f"CBSE_Class10_{slug}.pdf"


def _is_table_separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r"[:\-\s]+", c) for c in cells)


def _parse_table_row(line: str) -> list[str]:
    inner = line.strip().strip("|")
    return [c.strip() for c in inner.split("|")]


def _strip_inline_md(text: str) -> str:
    cleaned = re.sub(r"\*+([^*\n]+)\*+", r"\1", text)
    cleaned = re.sub(r"`([^`\n]+)`", r"\1", cleaned)
    cleaned = re.sub(r"(?<![\w/])_([^_\n]+)_(?![\w/])", r"\1", cleaned)
    return cleaned.strip()


class _CoachPDF(FPDF):
    """Branded A4 PDF document for CBSE Class 10 Study Coach."""

    def __init__(self, title_text: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.title_text = to_pdf_safe_text(title_text)
        self.set_auto_page_break(auto=True, margin=16)

    def header(self) -> None:
        if self.page_no() == 1:
            self.set_fill_color(15, 23, 42)
            self.rect(0, 0, 210, 26, style="F")
            self.set_text_color(255, 255, 255)
            self.set_font("Helvetica", "B", 13)
            self.set_xy(14, 6)
            self.cell(0, 7, "CBSE Class 10 AI Study Coach (2026-27)")
            self.set_font("Helvetica", "", 9)
            self.set_xy(14, 14)
            date_str = datetime.now(IST).strftime("%d %b %Y")
            days_left = days_until_board_exam()
            self.cell(0, 6, f"Board Countdown: {days_left} days left  |  Generated: {date_str}")
            self.set_y(32)
        else:
            self.set_y(14)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            6,
            f"CBSE Class 10 AI Study Coach  |  Page {self.page_no()}/{{nb}}",
            align="C",
        )


def _render_markdown_table(pdf: _CoachPDF, table_lines: list[str]) -> None:
    """Render contiguous markdown pipe-table lines as a styled PDF table."""
    rows: list[list[str]] = []
    for raw_line in table_lines:
        cells = _parse_table_row(raw_line)
        if _is_table_separator(cells):
            continue
        rows.append([_strip_inline_md(to_pdf_safe_text(c)) for c in cells])

    if not rows:
        return

    max_cols = max(len(r) for r in rows)
    normalized_rows = [r + [""] * (max_cols - len(r)) for r in rows]

    pdf.ln(2)
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(30, 41, 59)
    headings_style = FontFace(emphasis="BOLD", color=(15, 23, 42), fill_color=(226, 232, 240))
    with pdf.table(
        headings_style=headings_style,
        line_height=5.5,
        padding=2,
        width=int(pdf.epw),
    ) as table:
        for row_vals in normalized_rows:
            row = table.row()
            for cell_val in row_vals:
                row.cell(cell_val)
    pdf.ln(3)


def build_study_pdf(topic: str, body_text: str) -> tuple[bytes, str]:
    """Render formatted Study Coach text into A4 PDF bytes and return (bytes, filename)."""
    clean_topic = _strip_inline_md(to_pdf_safe_text(topic)) or "Study Notes"
    pdf = _CoachPDF(clean_topic)
    pdf.alias_nb_pages()
    pdf.set_margins(14, 14, 14)
    pdf.add_page()

    # Document Title
    pdf.set_x(pdf.l_margin)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 15)
    pdf.multi_cell(pdf.epw, 7.5, clean_topic, new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(203, 213, 225)
    pdf.line(14, pdf.get_y() + 1.5, 196, pdf.get_y() + 1.5)
    pdf.ln(5)

    lines = (body_text or "").splitlines()
    idx = 0
    while idx < len(lines):
        raw_line = lines[idx]
        stripped = raw_line.strip()

        # Group contiguous markdown table rows into a real PDF table.
        if stripped.startswith("|") and "|" in stripped[1:]:
            table_block: list[str] = []
            while idx < len(lines) and lines[idx].strip().startswith("|"):
                table_block.append(lines[idx])
                idx += 1
            _render_markdown_table(pdf, table_block)
            continue

        idx += 1
        line = to_pdf_safe_text(raw_line)
        if not line:
            pdf.ln(2.5)
            continue

        # Treat standalone *Heading* or **Heading** lines as section headers.
        heading_match = re.fullmatch(r"\*+(.+?)\*+", line)
        if heading_match:
            pdf.ln(2)
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 11.5)
            pdf.set_text_color(3, 105, 161)
            pdf.multi_cell(
                pdf.epw,
                6,
                _strip_inline_md(heading_match.group(1)),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.set_text_color(30, 41, 59)
            continue

        plain = _strip_inline_md(line)
        pdf.set_font("Helvetica", "", 10.5)
        pdf.set_text_color(30, 41, 59)
        if plain.startswith("- "):
            pdf.set_x(18)
            pdf.multi_cell(pdf.epw - 4, 5.5, f"-  {plain[2:].strip()}", new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5.5, plain, new_x="LMARGIN", new_y="NEXT")

    raw_output = pdf.output()
    pdf_bytes = bytes(raw_output) if isinstance(raw_output, (bytearray, bytes)) else bytes(raw_output)
    return pdf_bytes, make_pdf_filename(clean_topic)
