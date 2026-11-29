"""Clean A4 PDF generator for CBSE Class 10 AI Study Coach notes & answers."""

from __future__ import annotations

from datetime import datetime
import re

from fpdf import FPDF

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
    "\u00b1": "+/-",
    "\u00d7": "x",
    "\u00f7": "/",
    "\u2260": "!=",
    "\u2264": "<=",
    "\u2265": ">=",
    "\u2248": "~=",
    "\u03b8": "theta",
    "\u03c0": "pi",
    "\u0394": "Delta",
    "\u00b7": "*",
    "\u00b2": "^2",
    "\u00b3": "^3",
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
}


def to_pdf_safe_text(text: str) -> str:
    """Convert Unicode symbols/emojis into Latin-1-safe text for built-in PDF fonts."""
    out = text or ""
    for src, dst in PDF_CHAR_MAP.items():
        out = out.replace(src, dst)
    # Strip emojis / non-latin-1 glyphs cleanly without losing spacing.
    out = out.encode("latin-1", "ignore").decode("latin-1")
    out = re.sub(r"[ \t]{2,}", " ", out)
    return out.strip()


def make_pdf_filename(topic: str) -> str:
    """Build a safe downloadable PDF filename from a topic string."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", (topic or "Study_Notes")).strip("_")
    slug = slug[:48] or "Study_Notes"
    return f"CBSE_Class10_{slug}.pdf"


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


def build_study_pdf(topic: str, body_text: str) -> tuple[bytes, str]:
    """Render formatted Study Coach text into A4 PDF bytes and return (bytes, filename)."""
    clean_topic = to_pdf_safe_text(topic) or "Study Notes"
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

    for raw_line in (body_text or "").splitlines():
        line = to_pdf_safe_text(raw_line)
        if not line:
            pdf.ln(2.5)
            continue

        # Treat standalone *Heading* lines as section headers.
        heading_match = re.fullmatch(r"\*(.+)\*", line)
        if heading_match:
            pdf.ln(2)
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 11.5)
            pdf.set_text_color(3, 105, 161)
            pdf.multi_cell(pdf.epw, 6, heading_match.group(1).strip(), new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(30, 41, 59)
            continue

        # Remove inline markdown delimiters cleanly for crisp PDF prose.
        plain = re.sub(r"\*([^*\n]+)\*", r"\1", line)
        plain = re.sub(r"`([^`\n]+)`", r"\1", plain)
        plain = re.sub(r"_([^_\n]+)_", r"\1", plain)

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
    return pdf_bytes, make_pdf_filename(topic)
