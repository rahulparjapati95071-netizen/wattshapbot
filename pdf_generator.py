"""Premium A4 PDF layout engine for CBSE Class 10 AI Study Coach (2026-27)."""

from __future__ import annotations

from datetime import datetime
import io
from pathlib import Path
import re

import matplotlib
from fpdf import FPDF
from fpdf.fonts import FontFace

from coach_formatter import IST, days_until_board_exam
from math_renderer import render_latex_to_png
from pdf_templates import (
    PALETTE,
    BulletBlock,
    ContentBlock,
    DefinitionBlock,
    ExamTipBlock,
    FormulaBlock,
    GrammarRuleBlock,
    ParagraphBlock,
    QABlock,
    ReactionBlock,
    StudyDocument,
    TableBlock,
    TimelineBlock,
    clean_inline_prose,
    parse_study_document,
)

MARGIN_LR = 14.0
MARGIN_BOTTOM = 16.0
PAGE_W = 210.0
PAGE_H = 297.0
CONTENT_W = PAGE_W - (2 * MARGIN_LR)
PX_TO_MM = 25.4 / 300.0  # matches 300 DPI from math_renderer

_FONTS_DIR = Path(__file__).resolve().with_name("fonts")
_MPL_TTF_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"


def make_pdf_filename(topic: str, doc_type: str = "") -> str:
    """Build a safe downloadable PDF filename from a topic string."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", (topic or "Study_Notes")).strip("_")
    slug = re.sub(r"^(?:CBSE_Class_?10_)+", "", slug, flags=re.IGNORECASE)
    slug = slug[:44].strip("_") or "Study_Notes"
    return f"CBSE_Class10_{slug}.pdf"


def _sanitize_for_registered_fonts(text: str) -> str:
    """Normalize rare combining marks/emojis while preserving English, Hindi, and Math Unicode."""
    cleaned = (text or "").replace("\u202f", " ").replace("\u00a0", " ")
    # Remove variation selectors / astral emojis that have no glyph in DejaVu/Noto/STIX
    cleaned = re.sub(r"[\U00010000-\U0010ffff\ufe00-\ufe0f]", "", cleaned)
    return cleaned


class _PremiumCoachPDF(FPDF):
    """Branded A4 PDF document with Unicode fonts, cover header, and Page X of Y footer."""

    def __init__(self, doc: StudyDocument) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.doc = doc
        self.set_margins(MARGIN_LR, 16.0, MARGIN_LR)
        self.set_auto_page_break(auto=True, margin=MARGIN_BOTTOM)
        self._register_unicode_fonts()

    def _register_unicode_fonts(self) -> None:
        regular = _MPL_TTF_DIR / "DejaVuSans.ttf"
        bold = _MPL_TTF_DIR / "DejaVuSans-Bold.ttf"
        italic = _MPL_TTF_DIR / "DejaVuSans-Oblique.ttf"
        bold_italic = _MPL_TTF_DIR / "DejaVuSans-BoldOblique.ttf"
        math_sym = _MPL_TTF_DIR / "STIXGeneral.ttf"
        deva = _FONTS_DIR / "NotoSansDevanagari-Regular.ttf"

        self.add_font("Sans", "", str(regular))
        self.add_font("Sans", "B", str(bold))
        self.add_font("Sans", "I", str(italic))
        self.add_font("Sans", "BI", str(bold_italic))

        fallbacks: list[str] = []
        if deva.is_file():
            self.add_font("Deva", "", str(deva))
            fallbacks.append("Deva")
        if math_sym.is_file():
            self.add_font("MathSym", "", str(math_sym))
            fallbacks.append("MathSym")
        if fallbacks:
            self.set_fallback_fonts(fallbacks)

    def header(self) -> None:
        if self.page_no() == 1:
            self._draw_cover_header()
        else:
            self._draw_running_header()

    def _draw_cover_header(self) -> None:
        # Deep Navy top banner
        self.set_fill_color(*PALETTE.navy)
        self.rect(0, 0, PAGE_W, 38, style="F")
        # Subtle Cyan accent bar along bottom edge of banner
        self.set_fill_color(*PALETTE.cyan)
        self.rect(0, 38, PAGE_W, 1.4, style="F")

        # Eyebrow
        self.set_xy(MARGIN_LR, 6)
        self.set_font("Sans", "B", 8.5)
        self.set_text_color(56, 189, 248)  # light cyan highlight on dark navy
        self.cell(CONTENT_W, 5, "CBSE CLASS 10 AI STUDY COACH   |   ACADEMIC SESSION 2026-27")

        # H1 Document Title
        self.set_xy(MARGIN_LR, 13)
        self.set_font("Sans", "B", 15.5)
        self.set_text_color(*PALETTE.white)
        title_safe = _sanitize_for_registered_fonts(self.doc.title)
        self.multi_cell(CONTENT_W, 7.2, title_safe, new_x="LMARGIN", new_y="NEXT")

        # Metadata strip below banner: Subject badge, Document Type badge, Date/Countdown
        meta_y = 43.0
        self.set_xy(MARGIN_LR, meta_y)

        subj_label = _sanitize_for_registered_fonts(self.doc.subject.upper())
        self.set_font("Sans", "B", 8)
        subj_w = max(24.0, self.get_string_width(subj_label) + 8)
        self.set_fill_color(*PALETTE.royal_blue)
        self.set_text_color(*PALETTE.white)
        self.cell(subj_w, 6, subj_label, align="C", fill=True)

        self.set_x(self.get_x() + 2.5)
        type_label = _sanitize_for_registered_fonts(self.doc.document_type.upper())
        type_w = max(24.0, self.get_string_width(type_label) + 8)
        self.set_fill_color(*PALETTE.cyan_soft)
        self.set_draw_color(*PALETTE.cyan)
        self.set_text_color(*PALETTE.cyan)
        self.cell(type_w, 6, type_label, border=1, align="C", fill=True)

        # Countdown & Date right-aligned
        date_str = datetime.now(IST).strftime("%d %b %Y")
        days_left = days_until_board_exam()
        right_meta = f"Boards in {days_left} days  |  {date_str}"
        self.set_font("Sans", "", 8.5)
        self.set_text_color(*PALETTE.muted)
        self.set_xy(MARGIN_LR, meta_y + 0.5)
        self.cell(CONTENT_W, 5.5, right_meta, align="R")

        self.set_y(53.5)

    def _draw_running_header(self) -> None:
        self.set_xy(MARGIN_LR, 7)
        self.set_font("Sans", "B", 8)
        self.set_text_color(*PALETTE.navy)
        short_title = _sanitize_for_registered_fonts(self.doc.title)[:58]
        self.cell(CONTENT_W * 0.6, 5, short_title)

        self.set_font("Sans", "", 8)
        self.set_text_color(*PALETTE.muted)
        right_lbl = _sanitize_for_registered_fonts(f"{self.doc.subject}  •  2026-27")
        self.cell(CONTENT_W * 0.4, 5, right_lbl, align="R")

        self.set_draw_color(*PALETTE.border)
        self.line(MARGIN_LR, 13, PAGE_W - MARGIN_LR, 13)
        self.set_y(17.5)

    def footer(self) -> None:
        self.set_draw_color(*PALETTE.border)
        self.line(MARGIN_LR, PAGE_H - 13.5, PAGE_W - MARGIN_LR, PAGE_H - 13.5)
        self.set_xy(MARGIN_LR, PAGE_H - 11.5)
        self.set_font("Sans", "", 8)
        self.set_text_color(*PALETTE.muted)
        self.cell(CONTENT_W * 0.65, 5, "CBSE Class 10 AI Study Coach")
        self.cell(CONTENT_W * 0.35, 5, f"Page {self.page_no()} of {{nb}}", align="R")


def _ensure_space(pdf: _PremiumCoachPDF, required_mm: float) -> None:
    """Prevent orphaned headings or cramped blocks near bottom of page."""
    remaining = (PAGE_H - MARGIN_BOTTOM) - pdf.get_y()
    if remaining < required_mm:
        pdf.add_page()


def _draw_section_heading(pdf: _PremiumCoachPDF, index: int, heading: str) -> None:
    _ensure_space(pdf, 28.0)
    pdf.ln(3)
    y = pdf.get_y()
    clean_h = _sanitize_for_registered_fonts(heading)
    if not re.match(r"^\d+[\.\)]\s", clean_h):
        clean_h = f"{index}. {clean_h}"

    # Royal Blue left vertical accent bar
    pdf.set_fill_color(*PALETTE.royal_blue)
    pdf.rect(MARGIN_LR, y + 0.5, 2.2, 6.8, style="F")

    pdf.set_xy(MARGIN_LR + 4.5, y)
    pdf.set_font("Sans", "B", 12)
    pdf.set_text_color(*PALETTE.navy)
    pdf.multi_cell(CONTENT_W - 4.5, 7.2, clean_h, new_x="LMARGIN", new_y="NEXT")

    line_y = pdf.get_y() + 0.8
    pdf.set_draw_color(*PALETTE.border)
    pdf.line(MARGIN_LR, line_y, PAGE_W - MARGIN_LR, line_y)
    pdf.set_y(line_y + 3.0)


def _draw_styled_card(
    pdf: _PremiumCoachPDF,
    bg_color: tuple[int, int, int],
    accent_color: tuple[int, int, int],
    render_fn: callable,
    min_est_mm: float = 24.0,
) -> None:
    """Measure card height cleanly (using unbreakable / page check) and paint background + accent first."""
    _ensure_space(pdf, min_est_mm)
    inner_x = MARGIN_LR + 5.0
    inner_w = CONTENT_W - 8.5

    # Dry-run on scratch PDF or estimate height? Using a lightweight dry-run clone gives exact pixel-perfect box height!
    start_y = pdf.get_y()
    probe = _PremiumCoachPDF(pdf.doc)
    probe.add_page()
    probe.set_xy(inner_x, 0.0)
    render_fn(probe, inner_x, inner_w)
    needed_h = max(11.0, probe.get_y() + 6.0)

    if (PAGE_H - MARGIN_BOTTOM) - start_y < needed_h and needed_h < (PAGE_H - 55):
        pdf.add_page()
        start_y = pdf.get_y()

    # Paint card background, subtle border, and left accent bar
    pdf.set_fill_color(*bg_color)
    pdf.set_draw_color(*PALETTE.border)
    pdf.rect(MARGIN_LR, start_y, CONTENT_W, needed_h, style="DF")
    pdf.set_fill_color(*accent_color)
    pdf.rect(MARGIN_LR, start_y, 2.4, needed_h, style="F")

    # Render actual content over the card
    pdf.set_xy(inner_x, start_y + 2.8)
    render_fn(pdf, inner_x, inner_w)
    pdf.set_y(start_y + needed_h + 2.4)


def _render_formula_card(pdf: _PremiumCoachPDF, block: FormulaBlock, accent: tuple[int, int, int] = PALETTE.royal_blue) -> None:
    rendered = render_latex_to_png(block.latex, dpi=300, font_size=13, text_color="#0F172A")

    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font("Sans", "B", 9.5)
        target.set_text_color(*accent)
        target.multi_cell(w, 4.8, _sanitize_for_registered_fonts(block.name), new_x="LMARGIN", new_y="NEXT")
        target.ln(1.2)

        if rendered.png_bytes:
            w_mm = rendered.width_px * PX_TO_MM
            h_mm = rendered.height_px * PX_TO_MM
            max_w = w - 4.0
            if w_mm > max_w:
                scale = max_w / w_mm
                w_mm *= scale
                h_mm *= scale
            img_stream = io.BytesIO(rendered.png_bytes)
            target.image(img_stream, x=x + 1.0, y=target.get_y(), w=w_mm, h=h_mm)
            target.set_y(target.get_y() + h_mm + 1.0)
        else:
            target.set_xy(x, target.get_y())
            target.set_font("Sans", "B", 11)
            target.set_text_color(*PALETTE.navy)
            target.multi_cell(
                w,
                5.8,
                _sanitize_for_registered_fonts(rendered.fallback_unicode),
                new_x="LMARGIN",
                new_y="NEXT",
            )

        if block.note:
            target.ln(0.8)
            target.set_xy(x, target.get_y())
            target.set_font("Sans", "I", 8.5)
            target.set_text_color(*PALETTE.muted)
            target.multi_cell(w, 4.5, _sanitize_for_registered_fonts(block.note), new_x="LMARGIN", new_y="NEXT")

    _draw_styled_card(pdf, PALETTE.card_bg, accent, _draw, min_est_mm=22.0)


def _render_definition_card(pdf: _PremiumCoachPDF, block: DefinitionBlock) -> None:
    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font("Sans", "B", 10)
        target.set_text_color(*PALETTE.royal_blue)
        target.multi_cell(w, 5.2, _sanitize_for_registered_fonts(block.term), new_x="LMARGIN", new_y="NEXT")

        target.ln(0.6)
        target.set_xy(x, target.get_y())
        target.set_font("Sans", "", 9.8)
        target.set_text_color(*PALETTE.text)
        target.multi_cell(w, 5.2, _sanitize_for_registered_fonts(block.definition), new_x="LMARGIN", new_y="NEXT")

        if block.example:
            target.ln(0.8)
            target.set_xy(x, target.get_y())
            target.set_font("Sans", "I", 9)
            target.set_text_color(*PALETTE.cyan)
            target.multi_cell(w, 4.8, _sanitize_for_registered_fonts(f"Example: {block.example}"), new_x="LMARGIN", new_y="NEXT")

    _draw_styled_card(pdf, PALETTE.ice_blue, PALETTE.cyan, _draw, min_est_mm=22.0)


def _render_reaction_card(pdf: _PremiumCoachPDF, block: ReactionBlock) -> None:
    rendered = render_latex_to_png(block.equation, dpi=300, font_size=12, text_color="#0F172A")

    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font("Sans", "B", 9.5)
        target.set_text_color(*PALETTE.cyan)
        title = block.name if not block.conditions else f"{block.name}  [{block.conditions}]"
        target.multi_cell(w, 4.8, _sanitize_for_registered_fonts(title), new_x="LMARGIN", new_y="NEXT")
        target.ln(1.0)

        if rendered.png_bytes:
            w_mm = rendered.width_px * PX_TO_MM
            h_mm = rendered.height_px * PX_TO_MM
            if w_mm > w - 4.0:
                scale = (w - 4.0) / w_mm
                w_mm *= scale
                h_mm *= scale
            target.image(io.BytesIO(rendered.png_bytes), x=x + 1.0, y=target.get_y(), w=w_mm, h=h_mm)
            target.set_y(target.get_y() + h_mm + 1.0)
        else:
            target.set_xy(x, target.get_y())
            target.set_font("Sans", "B", 10.5)
            target.set_text_color(*PALETTE.navy)
            target.multi_cell(w, 5.5, _sanitize_for_registered_fonts(rendered.fallback_unicode), new_x="LMARGIN", new_y="NEXT")

        if block.explanation:
            target.ln(0.8)
            target.set_xy(x, target.get_y())
            target.set_font("Sans", "", 9.2)
            target.set_text_color(*PALETTE.text)
            target.multi_cell(w, 4.8, _sanitize_for_registered_fonts(block.explanation), new_x="LMARGIN", new_y="NEXT")

    _draw_styled_card(pdf, PALETTE.cyan_soft, PALETTE.cyan, _draw, min_est_mm=22.0)


def _render_grammar_card(pdf: _PremiumCoachPDF, block: GrammarRuleBlock) -> None:
    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font("Sans", "B", 10)
        target.set_text_color(*PALETTE.royal_blue)
        target.multi_cell(w, 5.2, _sanitize_for_registered_fonts(block.rule), new_x="LMARGIN", new_y="NEXT")

        if block.structure:
            target.ln(0.8)
            target.set_xy(x, target.get_y())
            target.set_font("Sans", "B", 9.2)
            target.set_text_color(*PALETTE.navy)
            target.multi_cell(w, 5.0, _sanitize_for_registered_fonts(f"Structure: {block.structure}"), new_x="LMARGIN", new_y="NEXT")

        for ex in block.examples:
            target.ln(0.6)
            target.set_xy(x + 2.0, target.get_y())
            target.set_font("Sans", "I", 9.2)
            target.set_text_color(*PALETTE.text)
            target.multi_cell(w - 2.0, 4.8, _sanitize_for_registered_fonts(f"• {ex}"), new_x="LMARGIN", new_y="NEXT")

    _draw_styled_card(pdf, PALETTE.ice_blue, PALETTE.royal_blue, _draw, min_est_mm=22.0)


def _render_qa_card(pdf: _PremiumCoachPDF, block: QABlock) -> None:
    rendered_formula = (
        render_latex_to_png(block.formula, dpi=300, font_size=12, text_color="#0F172A")
        if block.formula
        else None
    )

    def _draw(target: FPDF, x: float, w: float) -> None:
        q_label = f"Question ({block.marks})" if block.marks else "Solved Example / Question"
        target.set_xy(x, target.get_y())
        target.set_font("Sans", "B", 9)
        target.set_text_color(*PALETTE.royal_blue)
        target.multi_cell(w, 4.6, _sanitize_for_registered_fonts(q_label), new_x="LMARGIN", new_y="NEXT")

        target.ln(0.6)
        target.set_xy(x, target.get_y())
        target.set_font("Sans", "B", 9.8)
        target.set_text_color(*PALETTE.navy)
        target.multi_cell(w, 5.2, _sanitize_for_registered_fonts(block.question), new_x="LMARGIN", new_y="NEXT")

        if rendered_formula and rendered_formula.png_bytes:
            target.ln(1.0)
            w_mm = rendered_formula.width_px * PX_TO_MM
            h_mm = rendered_formula.height_px * PX_TO_MM
            if w_mm > w - 4.0:
                scale = (w - 4.0) / w_mm
                w_mm *= scale
                h_mm *= scale
            target.image(io.BytesIO(rendered_formula.png_bytes), x=x + 1.0, y=target.get_y(), w=w_mm, h=h_mm)
            target.set_y(target.get_y() + h_mm + 1.0)

        target.ln(1.0)
        target.set_xy(x, target.get_y())
        target.set_font("Sans", "", 9.5)
        target.set_text_color(*PALETTE.text)
        target.multi_cell(w, 5.2, _sanitize_for_registered_fonts(f"Solution: {block.answer}"), new_x="LMARGIN", new_y="NEXT")

    _draw_styled_card(pdf, PALETTE.card_bg, PALETTE.navy, _draw, min_est_mm=28.0)


def _render_exam_tip_card(pdf: _PremiumCoachPDF, block: ExamTipBlock) -> None:
    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font("Sans", "B", 9.8)
        target.set_text_color(*PALETTE.cyan)
        target.multi_cell(w, 5.0, _sanitize_for_registered_fonts(block.title or "Examiner Tip"), new_x="LMARGIN", new_y="NEXT")

        target.ln(0.6)
        target.set_xy(x, target.get_y())
        target.set_font("Sans", "", 9.5)
        target.set_text_color(*PALETTE.navy)
        target.multi_cell(w, 5.2, _sanitize_for_registered_fonts(block.content), new_x="LMARGIN", new_y="NEXT")

    _draw_styled_card(pdf, PALETTE.cyan_soft, PALETTE.cyan, _draw, min_est_mm=20.0)


def _render_table_block(pdf: _PremiumCoachPDF, block: TableBlock) -> None:
    headers = [_sanitize_for_registered_fonts(h) for h in block.headers]
    max_cols = len(headers)
    if max_cols == 0 or not block.rows:
        return

    norm_rows = []
    for r in block.rows:
        cleaned = [_sanitize_for_registered_fonts(c) for c in r[:max_cols]]
        while len(cleaned) < max_cols:
            cleaned.append("")
        norm_rows.append(cleaned)

    _ensure_space(pdf, 32.0)
    if block.caption:
        pdf.set_x(MARGIN_LR)
        pdf.set_font("Sans", "B", 9.2)
        pdf.set_text_color(*PALETTE.navy)
        pdf.multi_cell(CONTENT_W, 5, _sanitize_for_registered_fonts(block.caption), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)

    pdf.set_x(MARGIN_LR)
    pdf.set_font("Sans", "", 9.2)
    pdf.set_text_color(*PALETTE.text)
    pdf.set_fill_color(*PALETTE.white)
    pdf.set_draw_color(*PALETTE.border)
    headings_style = FontFace(emphasis="BOLD", color=PALETTE.white, fill_color=PALETTE.navy)

    with pdf.table(
        headings_style=headings_style,
        cell_fill_color=PALETTE.alt_row,
        cell_fill_mode="ROWS",
        line_height=5.2,
        padding=2.2,
        repeat_headings=1,
        width=int(CONTENT_W),
    ) as table:
        hdr = table.row()
        for h_val in headers:
            hdr.cell(h_val)
        for row_vals in norm_rows:
            row = table.row()
            for cell_val in row_vals:
                row.cell(cell_val)
    pdf.ln(3.5)


def _render_timeline_block(pdf: _PremiumCoachPDF, block: TimelineBlock) -> None:
    tbl = TableBlock(
        headers=["Year / Period", "Key Event & Historical Significance"],
        rows=[[yr, desc] for yr, desc in block.events],
        caption=block.title,
    )
    _render_table_block(pdf, tbl)


def _render_block(pdf: _PremiumCoachPDF, block: ContentBlock) -> None:
    if isinstance(block, ParagraphBlock):
        pdf.set_x(MARGIN_LR)
        pdf.set_font("Sans", "", 10)
        pdf.set_text_color(*PALETTE.text)
        pdf.multi_cell(CONTENT_W, 5.5, _sanitize_for_registered_fonts(block.text), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2.2)
    elif isinstance(block, BulletBlock):
        for item in block.items:
            _ensure_space(pdf, 8.0)
            pdf.set_x(MARGIN_LR + 2.5)
            pdf.set_font("Sans", "B", 10)
            pdf.set_text_color(*PALETTE.royal_blue)
            pdf.cell(4.0, 5.4, "•")
            pdf.set_font("Sans", "", 9.8)
            pdf.set_text_color(*PALETTE.text)
            pdf.multi_cell(
                CONTENT_W - 6.5,
                5.4,
                _sanitize_for_registered_fonts(item),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.ln(1.0)
        pdf.ln(1.5)
    elif isinstance(block, FormulaBlock):
        _render_formula_card(pdf, block)
    elif isinstance(block, DefinitionBlock):
        _render_definition_card(pdf, block)
    elif isinstance(block, ReactionBlock):
        _render_reaction_card(pdf, block)
    elif isinstance(block, GrammarRuleBlock):
        _render_grammar_card(pdf, block)
    elif isinstance(block, QABlock):
        _render_qa_card(pdf, block)
    elif isinstance(block, ExamTipBlock):
        _render_exam_tip_card(pdf, block)
    elif isinstance(block, TableBlock):
        _render_table_block(pdf, block)
    elif isinstance(block, TimelineBlock):
        _render_timeline_block(pdf, block)


def render_study_document_pdf(doc: StudyDocument) -> tuple[bytes, str]:
    """Render a structured StudyDocument into a premium A4 PDF."""
    pdf = _PremiumCoachPDF(doc)
    pdf.alias_nb_pages()
    pdf.add_page()

    if doc.overview:
        _render_definition_card(
            pdf,
            DefinitionBlock(term="Overview", definition=doc.overview),
        )

    for idx, section in enumerate(doc.sections, start=1):
        _draw_section_heading(pdf, idx, section.heading)
        for block in section.blocks:
            _render_block(pdf, block)

    raw_output = pdf.output()
    pdf_bytes = bytes(raw_output) if isinstance(raw_output, (bytearray, bytes)) else bytes(raw_output)
    return pdf_bytes, make_pdf_filename(doc.title, doc.document_type)


def build_study_pdf(topic: str, body_text: str) -> tuple[bytes, str]:
    """Parse structured JSON or Markdown content and render a premium A4 study PDF."""
    doc = parse_study_document(clean_inline_prose(topic) or "Study Notes", body_text)
    return render_study_document_pdf(doc)
