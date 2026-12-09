"""Reusable A4 layout components: headings, cards, tables, equations, diagrams, and page guards."""

from __future__ import annotations

import io
from typing import Callable

from fpdf import FPDF
from fpdf.fonts import FontFace

from diagram_renderer import render_diagram
from math_renderer import RenderedFormula, render_latex_to_svg
from pdf_engine.core.design_system import (
    COLORS,
    CONTENT_WIDTH_MM,
    MARGIN_LEFT_MM,
    PAGE_WIDTH_MM,
    PRINTABLE_BOTTOM_MM,
    PRINTABLE_HEIGHT_MM,
    PX_TO_MM_300DPI,
    RGB,
    TYPE_SCALE,
)
from pdf_engine.core.font_manager import PRIMARY_FONT_FAMILY, sanitize_text_for_pdf
from pdf_engine.core.page_manager import AcademicPDF
from pdf_templates import (
    BulletBlock,
    ContentBlock,
    DefinitionBlock,
    DiagramBlock,
    ExamTipBlock,
    FormulaBlock,
    GrammarRuleBlock,
    LetterFormatBlock,
    ParagraphBlock,
    QABlock,
    ReactionBlock,
    RevisionBoxBlock,
    SubheadingBlock,
    TableBlock,
    TimelineBlock,
    WarningBlock,
)


def ensure_space(pdf: AcademicPDF, required_mm: float) -> bool:
    """Add a page break if remaining vertical space is insufficient; return True if added."""
    remaining = PRINTABLE_BOTTOM_MM - pdf.get_y()
    if remaining < required_mm:
        pdf.add_page()
        return True
    return False


def draw_section_heading(
    pdf: AcademicPDF,
    index: int,
    heading: str,
    accent_color: RGB = COLORS.secondary,
    min_space_mm: float = 38.0,
) -> None:
    """Render a section heading (15 pt) with TOC registration and orphan prevention."""
    ensure_space(pdf, max(34.0, min_space_mm))
    if pdf.get_y() > pdf.t_margin + 2.0:
        pdf.ln(3.5)

    clean_h = sanitize_text_for_pdf(heading)
    if not clean_h:
        clean_h = f"Section {index}"
    if not clean_h[0].isdigit():
        clean_h = f"{index}. {clean_h}"

    pdf.start_section(clean_h, level=0)

    y = pdf.get_y()
    pdf.set_fill_color(*accent_color)
    pdf.rect(MARGIN_LEFT_MM, y + 0.6, 2.6, 7.2, style="F")

    pdf.set_xy(MARGIN_LEFT_MM + 5.0, y)
    pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.section_heading_pt)
    pdf.set_text_color(*COLORS.primary)
    pdf.multi_cell(CONTENT_WIDTH_MM - 5.0, TYPE_SCALE.section_lh, clean_h, align="L", new_x="LMARGIN", new_y="NEXT")

    line_y = pdf.get_y() + 1.0
    pdf.set_draw_color(*COLORS.border)
    pdf.set_line_width(0.3)
    pdf.line(MARGIN_LEFT_MM, line_y, PAGE_WIDTH_MM - MARGIN_LEFT_MM, line_y)
    pdf.set_y(line_y + 3.5)


def draw_subheading(pdf: AcademicPDF, title: str, accent_color: RGB = COLORS.secondary) -> None:
    """Render a subheading (12.8 pt) while keeping it attached to following content."""
    ensure_space(pdf, 34.0)
    pdf.ln(1.5)
    pdf.set_x(MARGIN_LEFT_MM)
    pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.subheading_pt)
    pdf.set_text_color(*accent_color)
    pdf.multi_cell(
        CONTENT_WIDTH_MM,
        TYPE_SCALE.subheading_lh,
        sanitize_text_for_pdf(title),
        align="L",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(1.0)


def _measure_card_height(
    pdf: AcademicPDF,
    inner_x: float,
    inner_w: float,
    render_fn: Callable[[FPDF, float, float], None],
) -> tuple[float, bool]:
    """Measure exact card body height without triggering premature page breaks."""
    with pdf.offset_rendering() as dummy:
        pdf.set_xy(inner_x, pdf.t_margin)
        render_fn(pdf, inner_x, inner_w)
        body_h = pdf.get_y() - pdf.t_margin
        overflowed = dummy.page_break_triggered
    return max(10.0, body_h + 6.4), overflowed


def draw_styled_card(
    pdf: AcademicPDF,
    bg_color: RGB,
    accent_color: RGB,
    render_fn: Callable[[FPDF, float, float], None],
    min_est_mm: float = 20.0,
) -> None:
    """Draw a bordered card with left accent bar; keep whole on one page or flow gracefully if >1 page."""
    ensure_space(pdf, min_est_mm)
    inner_x = MARGIN_LEFT_MM + 5.5
    inner_w = CONTENT_WIDTH_MM - 9.5

    needed_h, overflowed = _measure_card_height(pdf, inner_x, inner_w, render_fn)
    max_single_page_h = PRINTABLE_HEIGHT_MM - 6.0

    if not overflowed and needed_h <= max_single_page_h:
        if (PRINTABLE_BOTTOM_MM - pdf.get_y()) < needed_h:
            pdf.add_page()
        start_y = pdf.get_y()
        pdf.set_fill_color(*bg_color)
        pdf.set_draw_color(*COLORS.border)
        pdf.set_line_width(0.25)
        pdf.rect(MARGIN_LEFT_MM, start_y, CONTENT_WIDTH_MM, needed_h, style="DF")
        pdf.set_fill_color(*accent_color)
        pdf.rect(MARGIN_LEFT_MM, start_y, 2.6, needed_h, style="F")

        pdf.set_xy(inner_x, start_y + 3.2)
        render_fn(pdf, inner_x, inner_w)
        pdf.set_y(start_y + needed_h + 3.0)
    else:
        # Flowing multi-page fallback for exceptionally long Q&A / letters (> 1 page)
        ensure_space(pdf, 32.0)
        bar_y = pdf.get_y()
        pdf.set_fill_color(*accent_color)
        pdf.rect(MARGIN_LEFT_MM, bar_y, CONTENT_WIDTH_MM, 1.2, style="F")
        pdf.set_xy(inner_x, bar_y + 3.0)
        render_fn(pdf, inner_x, inner_w)
        pdf.ln(1.5)
        pdf.set_draw_color(*COLORS.border)
        pdf.line(MARGIN_LEFT_MM, pdf.get_y(), PAGE_WIDTH_MM - MARGIN_LEFT_MM, pdf.get_y())
        pdf.ln(3.5)


def _embed_rendered_equation(
    target: FPDF,
    rendered: RenderedFormula,
    x: float,
    max_w: float,
    *,
    fallback_pt: float = 11.2,
) -> None:
    """Embed vector SVG (preferred), PNG, or clean Unicode equation without clipping."""
    if rendered.svg_bytes:
        w_mm = rendered.width_mm
        h_mm = rendered.height_mm
        limit_w = max_w - 4.0
        if w_mm > limit_w and w_mm > 0:
            scale = limit_w / w_mm
            w_mm *= scale
            h_mm *= scale
        # Guard reasonable minimum/maximum display height
        target.image(io.BytesIO(rendered.svg_bytes), x=x + 1.0, y=target.get_y(), w=w_mm, h=h_mm)
        target.set_y(target.get_y() + h_mm + 1.4)
        return

    if rendered.png_bytes:
        w_mm = rendered.width_px * PX_TO_MM_300DPI
        h_mm = rendered.height_px * PX_TO_MM_300DPI
        limit_w = max_w - 4.0
        if w_mm > limit_w and w_mm > 0:
            scale = limit_w / w_mm
            w_mm *= scale
            h_mm *= scale
        target.image(io.BytesIO(rendered.png_bytes), x=x + 1.0, y=target.get_y(), w=w_mm, h=h_mm)
        target.set_y(target.get_y() + h_mm + 1.4)
        return

    target.set_xy(x, target.get_y())
    target.set_font(PRIMARY_FONT_FAMILY, "B", fallback_pt)
    target.set_text_color(*COLORS.primary)
    target.multi_cell(
        max_w,
        5.8,
        sanitize_text_for_pdf(rendered.fallback_unicode),
        new_x="LMARGIN",
        new_y="NEXT",
    )


def render_formula_card(
    pdf: AcademicPDF,
    block: FormulaBlock,
    accent: RGB = COLORS.secondary,
) -> None:
    """Render a mathematical formula card with vector SVG equation and optional Eq. number."""
    rendered = render_latex_to_svg(block.latex, font_size=13, text_color="#142B4F")

    def _draw(target: FPDF, x: float, w: float) -> None:
        start_y = target.get_y()
        target.set_xy(x, start_y)
        target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
        target.set_text_color(*accent)
        title_w = w - 24.0 if block.eq_number else w
        target.multi_cell(title_w, 5.2, sanitize_text_for_pdf(block.name), align="L", new_x="LMARGIN", new_y="NEXT")
        after_title_y = target.get_y()

        if block.eq_number:
            target.set_xy(x + w - 24.0, start_y)
            target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.caption_pt)
            target.set_text_color(*COLORS.text_secondary)
            target.cell(24.0, 5.2, sanitize_text_for_pdf(block.eq_number), align="R")
            target.set_y(after_title_y)

        target.ln(1.2)
        _embed_rendered_equation(target, rendered, x, w)

        if block.note:
            target.ln(0.8)
            target.set_xy(x, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "I", TYPE_SCALE.caption_pt)
            target.set_text_color(*COLORS.text_secondary)
            target.multi_cell(w, TYPE_SCALE.caption_lh, sanitize_text_for_pdf(block.note), new_x="LMARGIN", new_y="NEXT")

    draw_styled_card(pdf, COLORS.card_bg, accent, _draw, min_est_mm=24.0)


def render_definition_card(
    pdf: AcademicPDF,
    block: DefinitionBlock,
    accent: RGB = COLORS.accent,
) -> None:
    """Render a highlighted academic definition card."""
    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_pt)
        target.set_text_color(*accent)
        target.multi_cell(w, 5.4, sanitize_text_for_pdf(block.term), align="L", new_x="LMARGIN", new_y="NEXT")

        target.ln(0.8)
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
        target.set_text_color(*COLORS.text_main)
        target.multi_cell(w, TYPE_SCALE.compact_lh, sanitize_text_for_pdf(block.definition), align="L", new_x="LMARGIN", new_y="NEXT")

        if block.example:
            target.ln(1.0)
            target.set_xy(x, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "I", TYPE_SCALE.caption_pt)
            target.set_text_color(*COLORS.secondary)
            target.multi_cell(w, TYPE_SCALE.caption_lh, sanitize_text_for_pdf(f"Example: {block.example}"), align="L", new_x="LMARGIN", new_y="NEXT")

    draw_styled_card(pdf, COLORS.blue_soft, accent, _draw, min_est_mm=22.0)


def render_reaction_card(
    pdf: AcademicPDF,
    block: ReactionBlock,
    accent: RGB = COLORS.accent,
) -> None:
    """Render a Science chemical reaction card with vector subscripts/arrows and conditions."""
    rendered = render_latex_to_svg(block.equation, font_size=12, text_color="#142B4F")

    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
        target.set_text_color(*accent)
        title = block.name if not block.conditions else f"{block.name}   [{block.conditions}]"
        target.multi_cell(w, 5.2, sanitize_text_for_pdf(title), align="L", new_x="LMARGIN", new_y="NEXT")
        target.ln(1.2)

        _embed_rendered_equation(target, rendered, x, w, fallback_pt=10.8)

        if block.explanation:
            target.ln(0.8)
            target.set_xy(x, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.caption_pt)
            target.set_text_color(*COLORS.text_main)
            target.multi_cell(w, TYPE_SCALE.caption_lh, sanitize_text_for_pdf(block.explanation), align="L", new_x="LMARGIN", new_y="NEXT")

    draw_styled_card(pdf, COLORS.teal_soft, accent, _draw, min_est_mm=24.0)


def render_grammar_card(
    pdf: AcademicPDF,
    block: GrammarRuleBlock,
    accent: RGB = COLORS.secondary,
) -> None:
    """Render a language grammar rule card (English & Hindi)."""
    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
        target.set_text_color(*accent)
        target.multi_cell(w, 5.4, sanitize_text_for_pdf(block.rule), new_x="LMARGIN", new_y="NEXT")

        if block.structure:
            target.ln(0.8)
            target.set_xy(x, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.caption_pt)
            target.set_text_color(*COLORS.primary)
            target.multi_cell(w, 5.0, sanitize_text_for_pdf(f"Structure: {block.structure}"), new_x="LMARGIN", new_y="NEXT")

        for ex in block.examples:
            target.ln(0.6)
            target.set_xy(x + 2.5, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "I", TYPE_SCALE.caption_pt)
            target.set_text_color(*COLORS.text_main)
            target.multi_cell(w - 2.5, 4.9, sanitize_text_for_pdf(f"• {ex}"), new_x="LMARGIN", new_y="NEXT")

    draw_styled_card(pdf, COLORS.blue_soft, accent, _draw, min_est_mm=22.0)


def render_letter_format_card(pdf: AcademicPDF, block: LetterFormatBlock) -> None:
    """Render an English/Hindi formal letter or writing format box."""
    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_pt)
        target.set_text_color(*COLORS.primary)
        target.multi_cell(w, 5.4, sanitize_text_for_pdf(block.title), new_x="LMARGIN", new_y="NEXT")
        target.ln(1.2)

        target.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
        target.set_text_color(*COLORS.text_main)
        for field_val in (block.sender, block.date, block.receiver):
            if field_val:
                target.set_xy(x, target.get_y())
                target.multi_cell(w, 5.0, sanitize_text_for_pdf(field_val), new_x="LMARGIN", new_y="NEXT")
                target.ln(1.0)

        if block.subject:
            target.set_xy(x, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
            target.multi_cell(w, 5.2, sanitize_text_for_pdf(f"Subject: {block.subject}"), new_x="LMARGIN", new_y="NEXT")
            target.ln(1.0)

        if block.salutation:
            target.set_xy(x, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
            target.multi_cell(w, 5.0, sanitize_text_for_pdf(block.salutation), new_x="LMARGIN", new_y="NEXT")
            target.ln(0.8)

        for para in block.body:
            target.set_xy(x, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
            target.multi_cell(w, 5.2, sanitize_text_for_pdf(para), new_x="LMARGIN", new_y="NEXT")
            target.ln(1.0)

        if block.sign_off:
            target.set_xy(x, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
            target.multi_cell(w, 5.0, sanitize_text_for_pdf(block.sign_off), new_x="LMARGIN", new_y="NEXT")

    draw_styled_card(pdf, COLORS.card_bg, COLORS.secondary, _draw, min_est_mm=34.0)


def render_qa_card(
    pdf: AcademicPDF,
    block: QABlock,
    accent: RGB = COLORS.primary,
) -> None:
    """Render a solved CBSE question/answer card keeping Q, formula, steps, and A together."""
    rendered_formula = (
        render_latex_to_svg(block.formula, font_size=12, text_color="#142B4F")
        if block.formula
        else None
    )

    def _draw(target: FPDF, x: float, w: float) -> None:
        q_label = f"CBSE Question ({block.marks})" if block.marks else "Solved Question / Example"
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.caption_pt)
        target.set_text_color(*COLORS.secondary)
        target.multi_cell(w, 4.8, sanitize_text_for_pdf(q_label), new_x="LMARGIN", new_y="NEXT")

        target.ln(0.6)
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
        target.set_text_color(*COLORS.primary)
        target.multi_cell(w, TYPE_SCALE.compact_lh, sanitize_text_for_pdf(block.question), align="L", new_x="LMARGIN", new_y="NEXT")

        if rendered_formula is not None:
            target.ln(1.2)
            _embed_rendered_equation(target, rendered_formula, x, w, fallback_pt=10.5)

        if block.steps:
            target.ln(0.8)
            for idx, step in enumerate(block.steps, start=1):
                target.set_xy(x + 2.0, target.get_y())
                target.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
                target.set_text_color(*COLORS.text_main)
                target.multi_cell(
                    w - 2.0,
                    TYPE_SCALE.compact_lh,
                    sanitize_text_for_pdf(f"Step {idx}: {step}"),
                    align="L",
                    new_x="LMARGIN",
                    new_y="NEXT",
                )
                target.ln(0.5)

        if block.answer:
            target.ln(1.0)
            target.set_xy(x, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
            target.set_text_color(*COLORS.text_main)
            ans_prefix = "Answer: " if not block.answer.lower().startswith(("answer:", "solution:")) else ""
            ans_lines = [ln.strip() for ln in sanitize_text_for_pdf(f"{ans_prefix}{block.answer}").splitlines() if ln.strip()]
            for ln in ans_lines:
                target.set_xy(x, target.get_y())
                target.multi_cell(
                    w,
                    TYPE_SCALE.compact_lh,
                    ln,
                    align="L",
                    new_x="LMARGIN",
                    new_y="NEXT",
                )
                target.ln(0.4)

    draw_styled_card(pdf, COLORS.card_bg, accent, _draw, min_est_mm=30.0)


def render_exam_tip_card(pdf: AcademicPDF, block: ExamTipBlock) -> None:
    """Render an Examiner Tip / Key Note callout card."""
    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
        target.set_text_color(*COLORS.accent)
        target.multi_cell(w, 5.2, sanitize_text_for_pdf(block.title or "Examiner Tip"), align="L", new_x="LMARGIN", new_y="NEXT")

        target.ln(0.8)
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
        target.set_text_color(*COLORS.primary)
        target.multi_cell(w, TYPE_SCALE.compact_lh, sanitize_text_for_pdf(block.content), align="L", new_x="LMARGIN", new_y="NEXT")

    draw_styled_card(pdf, COLORS.teal_soft, COLORS.accent, _draw, min_est_mm=22.0)


def render_warning_card(pdf: AcademicPDF, block: WarningBlock) -> None:
    """Render a Common Mistake / Important Warning card (#DC2626)."""
    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
        target.set_text_color(*COLORS.warning)
        target.multi_cell(w, 5.2, sanitize_text_for_pdf(block.title or "Important Warning"), align="L", new_x="LMARGIN", new_y="NEXT")

        target.ln(0.8)
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
        target.set_text_color(*COLORS.text_main)
        target.multi_cell(w, TYPE_SCALE.compact_lh, sanitize_text_for_pdf(block.content), align="L", new_x="LMARGIN", new_y="NEXT")

    draw_styled_card(pdf, COLORS.warning_soft, COLORS.warning, _draw, min_est_mm=22.0)


def render_revision_box(pdf: AcademicPDF, block: RevisionBoxBlock) -> None:
    """Render a Quick Revision Summary box with high-yield bullet points."""
    def _draw(target: FPDF, x: float, w: float) -> None:
        target.set_xy(x, target.get_y())
        target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_pt)
        target.set_text_color(*COLORS.primary)
        target.multi_cell(w, 5.5, sanitize_text_for_pdf(block.title), align="L", new_x="LMARGIN", new_y="NEXT")
        target.ln(1.2)

        for pt in block.points:
            target.set_xy(x + 1.5, target.get_y())
            target.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
            target.set_text_color(*COLORS.accent)
            target.cell(4.0, TYPE_SCALE.compact_lh, "•")
            target.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
            target.set_text_color(*COLORS.text_main)
            target.multi_cell(w - 6.0, TYPE_SCALE.compact_lh, sanitize_text_for_pdf(pt), align="L", new_x="LMARGIN", new_y="NEXT")
            target.ln(0.6)

    draw_styled_card(pdf, COLORS.light_bg, COLORS.primary, _draw, min_est_mm=26.0)


def _build_diagram_attribution_line(block: DiagramBlock) -> str:
    """Format honest source/license credit below a rendered diagram without inventing fields."""
    if block.origin_type == "web_verified" and (block.source_name or block.license_name):
        parts: list[str] = []
        if block.source_name:
            parts.append(f"Source: {block.source_name}")
        if block.creator:
            parts.append(f"Creator: {block.creator}")
        if block.license_name:
            parts.append(f"License: {block.license_name}")
        return sanitize_text_for_pdf("  |  ".join(parts))
    if block.origin_type == "generated_diagram":
        return "Illustration: Original Educational Diagram (CBSE Study Coach)"
    return ""


def render_diagram_block(pdf: AcademicPDF, block: DiagramBlock) -> None:
    """Render a centered diagram preserving aspect ratio, caption, attribution, and page-boundary safety."""
    rendered = render_diagram(
        diagram_key=block.diagram_key,
        title=block.title,
        caption=block.caption,
        labels=block.labels,
        image_data_uri=block.image_data_uri,
    )
    if rendered is None:
        return

    cap_raw = sanitize_text_for_pdf(rendered.caption or block.title)
    fig_prefix = f"Figure {block.figure_number}. " if block.figure_number > 0 else "Figure: "
    cap_text = f"{fig_prefix}{cap_raw}" if cap_raw else ""
    attr_text = _build_diagram_attribution_line(block)

    text_w = CONTENT_WIDTH_MM - 10.0

    # Measure exact caption + attribution height before allocating box height
    cap_h = 0.0
    attr_h = 0.0
    with pdf.offset_rendering():
        if cap_text:
            pdf.set_xy(MARGIN_LEFT_MM + 5.0, pdf.t_margin)
            pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.caption_pt)
            pdf.multi_cell(text_w, TYPE_SCALE.caption_lh, cap_text, align="C")
            cap_h = max(4.5, pdf.get_y() - pdf.t_margin)
        if attr_text:
            pdf.set_xy(MARGIN_LEFT_MM + 5.0, pdf.t_margin)
            pdf.set_font(PRIMARY_FONT_FAMILY, "I", TYPE_SCALE.footer_pt)
            pdf.multi_cell(text_w, 4.2, attr_text, align="C")
            attr_h = max(4.0, pdf.get_y() - pdf.t_margin)

    text_block_h = (cap_h + 2.0 if cap_h else 0.0) + (attr_h + 1.5 if attr_h else 0.0)
    max_img_w = CONTENT_WIDTH_MM - 14.0  # 156 mm
    max_img_h = max(62.0, min(96.0, PRINTABLE_HEIGHT_MM - text_block_h - 28.0))
    ratio = max(0.25, min(6.0, rendered.aspect_ratio))

    img_w = max_img_w
    img_h = img_w / ratio
    if img_h > max_img_h:
        img_h = max_img_h
        img_w = img_h * ratio

    total_box_h = 4.0 + img_h + 3.0 + text_block_h + 3.0
    if (PRINTABLE_BOTTOM_MM - pdf.get_y()) < (total_box_h + 2.0):
        pdf.add_page()

    box_y = pdf.get_y()
    pdf.set_fill_color(*COLORS.white)
    pdf.set_draw_color(*COLORS.border)
    pdf.set_line_width(0.28)
    pdf.rect(MARGIN_LEFT_MM, box_y, CONTENT_WIDTH_MM, total_box_h, style="DF")

    img_x = MARGIN_LEFT_MM + (CONTENT_WIDTH_MM - img_w) / 2.0
    img_y = box_y + 4.0
    pdf.image(io.BytesIO(rendered.data), x=img_x, y=img_y, w=img_w, h=img_h)

    cursor_y = img_y + img_h + 2.8
    if cap_text:
        pdf.set_xy(MARGIN_LEFT_MM + 5.0, cursor_y)
        pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.caption_pt)
        pdf.set_text_color(*COLORS.primary)
        pdf.multi_cell(text_w, TYPE_SCALE.caption_lh, cap_text, align="C")
        cursor_y = pdf.get_y() + 1.0

    if attr_text:
        pdf.set_xy(MARGIN_LEFT_MM + 5.0, cursor_y)
        pdf.set_font(PRIMARY_FONT_FAMILY, "I", TYPE_SCALE.footer_pt)
        pdf.set_text_color(*COLORS.text_secondary)
        pdf.multi_cell(text_w, 4.2, attr_text, align="C")

    pdf.set_y(box_y + total_box_h + 3.5)


def _compute_col_widths(headers: list[str], rows: list[list[str]], total_w: float) -> tuple[float, ...]:
    """Compute proportional column widths clamped cleanly to prevent squished or overflowing cells."""
    n_cols = len(headers)
    if n_cols <= 1:
        return (total_w,)

    scores: list[float] = []
    for c_idx in range(n_cols):
        lengths = [len(headers[c_idx])] + [len(r[c_idx]) for r in rows[:25]]
        avg_len = sum(lengths) / len(lengths)
        max_len = max(lengths)
        # Blend average and peak length with square-root dampening so long columns stay readable
        weight = max(4.0, (0.55 * avg_len + 0.45 * min(max_len, 48)) ** 0.72)
        scores.append(weight)

    min_w = max(14.0, min(26.0, total_w / (n_cols * 1.8)))
    raw = [total_w * (s / sum(scores)) for s in scores]
    clamped = [max(min_w, w) for w in raw]
    scale = total_w / sum(clamped)
    return tuple(round(w * scale, 2) for w in clamped)


def render_table_block(pdf: AcademicPDF, block: TableBlock) -> None:
    """Render an auto-sized, multi-page-safe table with repeating headers."""
    headers = [sanitize_text_for_pdf(h) for h in block.headers]
    max_cols = len(headers)
    if max_cols == 0 or not block.rows:
        return

    norm_rows: list[list[str]] = []
    for r in block.rows:
        cleaned = [sanitize_text_for_pdf(c) for c in r[:max_cols]]
        while len(cleaned) < max_cols:
            cleaned.append("")
        norm_rows.append(cleaned)

    ensure_space(pdf, 36.0)
    if block.caption:
        pdf.set_x(MARGIN_LEFT_MM)
        pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.caption_pt)
        pdf.set_text_color(*COLORS.primary)
        pdf.multi_cell(CONTENT_WIDTH_MM, TYPE_SCALE.caption_lh, sanitize_text_for_pdf(block.caption), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.2)

    col_widths = _compute_col_widths(headers, norm_rows, CONTENT_WIDTH_MM)
    pdf.set_x(MARGIN_LEFT_MM)
    pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
    pdf.set_text_color(*COLORS.text_main)
    pdf.set_fill_color(*COLORS.white)
    pdf.set_draw_color(*COLORS.border)
    pdf.set_line_width(0.2)

    headings_style = FontFace(emphasis="BOLD", color=COLORS.white, fill_color=COLORS.primary)

    with pdf.table(
        col_widths=col_widths,
        headings_style=headings_style,
        cell_fill_color=COLORS.light_bg,
        cell_fill_mode="ROWS",
        text_align="LEFT",
        line_height=5.4,
        padding=2.4,
        repeat_headings=1,
        num_heading_rows=1,
        width=int(CONTENT_WIDTH_MM),
    ) as table:
        hdr = table.row()
        for h_val in headers:
            hdr.cell(h_val)
        for row_vals in norm_rows:
            row = table.row()
            for cell_val in row_vals:
                row.cell(cell_val)
    pdf.ln(3.8)


def render_timeline_block(pdf: AcademicPDF, block: TimelineBlock) -> None:
    """Render an SST/History chronological timeline table."""
    tbl = TableBlock(
        headers=["Year / Period", "Key Event & Significance"],
        rows=[[yr, desc] for yr, desc in block.events],
        caption=block.title,
    )
    render_table_block(pdf, tbl)


def render_block(
    pdf: AcademicPDF,
    block: ContentBlock,
    *,
    accent_color: RGB = COLORS.accent,
) -> None:
    """Dispatch any ContentBlock to its corresponding layout component."""
    if isinstance(block, SubheadingBlock):
        draw_subheading(pdf, block.title, accent_color=COLORS.secondary)
    elif isinstance(block, ParagraphBlock):
        ensure_space(pdf, 12.0)
        pdf.set_x(MARGIN_LEFT_MM)
        pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_pt)
        pdf.set_text_color(*COLORS.text_main)
        pdf.multi_cell(
            CONTENT_WIDTH_MM,
            TYPE_SCALE.body_lh,
            sanitize_text_for_pdf(block.text),
            align="L",
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(2.4)
    elif isinstance(block, BulletBlock):
        for item in block.items:
            ensure_space(pdf, 10.0)
            pdf.set_x(MARGIN_LEFT_MM + 2.5)
            pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_pt)
            pdf.set_text_color(*accent_color)
            pdf.cell(4.5, TYPE_SCALE.body_lh, "•")
            pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_pt)
            pdf.set_text_color(*COLORS.text_main)
            pdf.multi_cell(
                CONTENT_WIDTH_MM - 7.0,
                TYPE_SCALE.body_lh,
                sanitize_text_for_pdf(item),
                align="L",
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.ln(1.1)
        pdf.ln(1.6)
    elif isinstance(block, FormulaBlock):
        render_formula_card(pdf, block, accent=COLORS.secondary)
    elif isinstance(block, DefinitionBlock):
        render_definition_card(pdf, block, accent=accent_color)
    elif isinstance(block, ReactionBlock):
        render_reaction_card(pdf, block, accent=COLORS.accent)
    elif isinstance(block, GrammarRuleBlock):
        render_grammar_card(pdf, block, accent=COLORS.secondary)
    elif isinstance(block, LetterFormatBlock):
        render_letter_format_card(pdf, block)
    elif isinstance(block, DiagramBlock):
        render_diagram_block(pdf, block)
    elif isinstance(block, QABlock):
        render_qa_card(pdf, block, accent=COLORS.primary)
    elif isinstance(block, ExamTipBlock):
        render_exam_tip_card(pdf, block)
    elif isinstance(block, WarningBlock):
        render_warning_card(pdf, block)
    elif isinstance(block, RevisionBoxBlock):
        render_revision_box(pdf, block)
    elif isinstance(block, TableBlock):
        render_table_block(pdf, block)
    elif isinstance(block, TimelineBlock):
        render_timeline_block(pdf, block)
