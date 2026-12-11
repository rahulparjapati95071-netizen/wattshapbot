"""A4 Page Manager: Cover Page, Dynamic Table of Contents, Running Headers, and Footers."""

from __future__ import annotations

from datetime import datetime
import math
import re
from typing import Sequence

from fpdf import FPDF
from fpdf.outline import OutlineSection

from coach_formatter import IST, days_until_board_exam
from pdf_engine.core.design_system import (
    COLORS,
    CONTENT_WIDTH_MM,
    MARGIN_BOTTOM_MM,
    MARGIN_LEFT_MM,
    MARGIN_RIGHT_MM,
    MARGIN_TOP_MM,
    PAGE_HEIGHT_MM,
    PAGE_WIDTH_MM,
    PRINTABLE_BOTTOM_MM,
    RGB,
    TYPE_SCALE,
)
from pdf_engine.core.font_manager import (
    PRIMARY_FONT_FAMILY,
    register_academic_fonts,
    sanitize_text_for_pdf,
)
from pdf_templates import StudyDocument


class AcademicPDF(FPDF):
    """A4 PDF document with 20mm margins, Noto/Devanagari HarfBuzz shaping, and Cover/TOC."""

    def __init__(
        self,
        doc: StudyDocument,
        *,
        accent_color: RGB = COLORS.accent,
        subject_badge_label: str = "",
    ) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.doc = doc
        self.accent_color = accent_color
        self.subject_badge_label = subject_badge_label or doc.subject.upper()
        self.set_margins(MARGIN_LEFT_MM, MARGIN_TOP_MM, MARGIN_RIGHT_MM)
        self.set_auto_page_break(auto=True, margin=MARGIN_BOTTOM_MM)
        self.font_status = register_academic_fonts(
            self, prefer_devanagari=(doc.subject == "Hindi")
        )
        self.set_title(sanitize_text_for_pdf(doc.title))
        self.set_author("CBSE Class 10 AI Study Coach")
        self.set_subject(sanitize_text_for_pdf(f"CBSE Class 10 {doc.subject} - {doc.document_type}"))

    def header(self) -> None:
        # Page 1 is the Cover Page (explicitly rendered, no running header)
        if self.page_no() == 1:
            return
        self._draw_running_header()

    def _draw_running_header(self) -> None:
        self.set_xy(MARGIN_LEFT_MM, 7.5)
        right_label = sanitize_text_for_pdf(f"{self.doc.subject}  •  Session 2026–27")
        self.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.footer_pt)
        right_w = max(48.0, self.get_string_width(right_label) + 4.0)
        left_max_w = CONTENT_WIDTH_MM - right_w - 4.0

        # Strip redundant "CBSE Class 10 <Subject> - " prefix since subject is on the right
        short_title = sanitize_text_for_pdf(self.doc.title)
        for pat in (
            rf"^CBSE\s+Class\s*10\s+{__import__('re').escape(self.doc.subject)}\s*[-–—:]\s*",
            r"^CBSE\s+Class\s*10\s*[-–—:]\s*",
            r"^CBSE\s+Class\s*10\s+",
        ):
            stripped = __import__("re").sub(pat, "", short_title, flags=__import__("re").IGNORECASE).strip()
            if len(stripped) >= 12:
                short_title = stripped
                break

        # Fit cleanly by stepping down font size slightly before word-boundary trimming
        hdr_pt = TYPE_SCALE.footer_pt
        self.set_font(PRIMARY_FONT_FAMILY, "B", hdr_pt)
        if self.get_string_width(short_title) > left_max_w:
            hdr_pt = 7.6
            self.set_font(PRIMARY_FONT_FAMILY, "B", hdr_pt)
        while self.get_string_width(short_title) > left_max_w and " " in short_title:
            short_title = short_title.rsplit(" ", 1)[0].rstrip(".,;:-–—")

        self.set_text_color(*COLORS.primary)
        self.cell(left_max_w, 5.0, short_title)

        self.set_xy(MARGIN_LEFT_MM + CONTENT_WIDTH_MM - right_w, 7.5)
        self.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.footer_pt)
        self.set_text_color(*COLORS.text_secondary)
        self.cell(right_w, 5.0, right_label, align="R")

        self.set_draw_color(*COLORS.border)
        self.set_line_width(0.25)
        self.line(MARGIN_LEFT_MM, 14.5, PAGE_WIDTH_MM - MARGIN_RIGHT_MM, 14.5)
        self.set_y(MARGIN_TOP_MM)

    def footer(self) -> None:
        # Cover page intentionally omits running footer
        if self.page_no() == 1:
            return

        self.set_draw_color(*COLORS.border)
        self.set_line_width(0.25)
        self.line(MARGIN_LEFT_MM, PAGE_HEIGHT_MM - 14.5, PAGE_WIDTH_MM - MARGIN_RIGHT_MM, PAGE_HEIGHT_MM - 14.5)

        self.set_xy(MARGIN_LEFT_MM, PAGE_HEIGHT_MM - 12.2)
        self.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.footer_pt)
        self.set_text_color(*COLORS.text_secondary)
        self.cell(CONTENT_WIDTH_MM * 0.42, 5.0, "CBSE Class 10 AI Study Coach")

        mid_label = sanitize_text_for_pdf(
            f"{self.doc.subject}" + (f" ({self.doc.sub_discipline})" if self.doc.sub_discipline else "")
        )
        if len(mid_label) > 30:
            mid_label = sanitize_text_for_pdf(self.doc.subject)
        self.cell(CONTENT_WIDTH_MM * 0.34, 5.0, mid_label, align="C")
        self.cell(CONTENT_WIDTH_MM * 0.24, 5.0, f"Page {self.page_no()} of {{nb}}", align="R")


def draw_cover_page(pdf: AcademicPDF, doc: StudyDocument, accent_color: RGB) -> None:
    """Render Page 1: Structured, clean academic Cover Page."""
    # Build concise subject heading without duplicating sub-disciplines already in badge_label
    subj_heading = sanitize_text_for_pdf(pdf.subject_badge_label)
    if doc.sub_discipline:
        sub_up = sanitize_text_for_pdf(doc.sub_discipline.upper())
        # Append only if sub_discipline isn't already covered inside the badge label
        sub_tokens = [w for w in sub_up.replace("&", " ").replace(",", " ").split() if len(w) > 2]
        if sub_tokens and not all(tok in subj_heading.upper() for tok in sub_tokens[:2]):
            subj_heading = f"{subj_heading}  •  {sub_up}"

    # Calculate dynamic subject heading and title heights so neither ever overlaps or clips
    title_text = sanitize_text_for_pdf(doc.title or f"CBSE Class 10 {doc.subject}")
    title_pt = TYPE_SCALE.doc_title_pt if len(title_text) <= 52 else TYPE_SCALE.doc_title_compact_pt
    title_lh = 11.2 if title_pt >= 26.0 else 9.6

    with pdf.offset_rendering():
        pdf.set_xy(MARGIN_LEFT_MM, 0.0)
        pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.subject_heading_pt)
        pdf.multi_cell(CONTENT_WIDTH_MM, 8.5, subj_heading, align="L")
        subj_h = pdf.get_y()

        pdf.set_xy(MARGIN_LEFT_MM, 0.0)
        pdf.set_font(PRIMARY_FONT_FAMILY, "B", title_pt)
        pdf.multi_cell(CONTENT_WIDTH_MM, title_lh, title_text, align="L")
        title_h = pdf.get_y()

    subj_y = 25.0
    title_y = subj_y + subj_h + 4.5
    banner_h = max(78.0, title_y + title_h + 11.0)

    # Top Deep Navy Banner
    pdf.set_fill_color(*COLORS.primary)
    pdf.rect(0.0, 0.0, PAGE_WIDTH_MM, banner_h, style="F")
    # Royal Blue & Subject Accent stripes
    pdf.set_fill_color(*COLORS.secondary)
    pdf.rect(0.0, banner_h, PAGE_WIDTH_MM, 2.0, style="F")
    pdf.set_fill_color(*accent_color)
    pdf.rect(0.0, banner_h + 2.0, PAGE_WIDTH_MM, 1.4, style="F")

    # Branding Eyebrow
    pdf.set_xy(MARGIN_LEFT_MM, 16.0)
    pdf.set_font(PRIMARY_FONT_FAMILY, "B", 9.5)
    pdf.set_text_color(147, 197, 253)
    pdf.cell(CONTENT_WIDTH_MM, 5.5, "CBSE CLASS 10 AI STUDY COACH   |   ACADEMIC SESSION 2026–27")

    # Subject Heading (21 pt)
    pdf.set_xy(MARGIN_LEFT_MM, subj_y)
    pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.subject_heading_pt)
    pdf.set_text_color(94, 234, 212)  # crisp light teal on deep navy
    pdf.multi_cell(CONTENT_WIDTH_MM, 8.5, subj_heading, align="L", new_x="LMARGIN", new_y="NEXT")

    # Main Document Title (26-30 pt / compact 22 pt for very long titles)
    pdf.set_xy(MARGIN_LEFT_MM, title_y)
    pdf.set_font(PRIMARY_FONT_FAMILY, "B", title_pt)
    pdf.set_text_color(*COLORS.white)
    pdf.multi_cell(CONTENT_WIDTH_MM, title_lh, title_text, align="L", new_x="LMARGIN", new_y="NEXT")

    # Metadata Card below banner (measure rows with multi_cell so text never overflows right edge)
    cursor_y = banner_h + 12.0
    date_str = datetime.now(IST).strftime("%d %b %Y")
    days_left = days_until_board_exam()

    meta_rows = [
        ("Subject", sanitize_text_for_pdf(doc.subject + (f" ({doc.sub_discipline})" if doc.sub_discipline else ""))),
        ("Document Type", sanitize_text_for_pdf(doc.document_type)),
        ("Academic Session", "2026–27 (CBSE NCERT Aligned)"),
        ("Generated On", f"{date_str}  •  Board Countdown: {days_left} days (16 Feb 2027)"),
    ]
    lbl_w = 36.0
    val_x = MARGIN_LEFT_MM + 6.5 + lbl_w + 2.0
    val_w = CONTENT_WIDTH_MM - 6.5 - lbl_w - 6.0  # 125.5 mm with comfortable right padding

    row_heights: list[float] = []
    with pdf.offset_rendering():
        pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
        for _lbl, val in meta_rows:
            pdf.set_xy(val_x, pdf.t_margin)
            pdf.multi_cell(val_w, 5.4, val, align="L")
            row_heights.append(max(6.0, pdf.get_y() - pdf.t_margin))

    meta_h = 9.0 + sum(rh + 2.5 for rh in row_heights)
    pdf.set_fill_color(*COLORS.light_bg)
    pdf.set_draw_color(*COLORS.border)
    pdf.set_line_width(0.3)
    pdf.rect(MARGIN_LEFT_MM, cursor_y, CONTENT_WIDTH_MM, meta_h, style="DF")
    pdf.set_fill_color(*accent_color)
    pdf.rect(MARGIN_LEFT_MM, cursor_y, 2.8, meta_h, style="F")

    row_y = cursor_y + 5.0
    for (lbl, val), rh in zip(meta_rows, row_heights):
        pdf.set_xy(MARGIN_LEFT_MM + 6.5, row_y)
        pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
        pdf.set_text_color(*COLORS.primary)
        pdf.cell(lbl_w, 5.4, f"{lbl}:")
        pdf.set_xy(val_x, row_y)
        pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
        pdf.set_text_color(*COLORS.text_main)
        pdf.multi_cell(val_w, 5.4, val, align="L")
        row_y += rh + 2.5

    cursor_y += meta_h + 9.0

    # Overview Card (if present)
    if doc.overview:
        overview_safe = sanitize_text_for_pdf(doc.overview)
        with pdf.offset_rendering():
            pdf.set_xy(MARGIN_LEFT_MM + 6.5, pdf.t_margin)
            pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_pt)
            pdf.multi_cell(CONTENT_WIDTH_MM - 11.0, TYPE_SCALE.body_lh, overview_safe, align="L")
            ov_text_h = pdf.get_y() - pdf.t_margin

        ov_box_h = max(24.0, ov_text_h + 16.0)
        if cursor_y + ov_box_h < PRINTABLE_BOTTOM_MM - 20.0:
            pdf.set_fill_color(*COLORS.white)
            pdf.set_draw_color(*COLORS.border)
            pdf.rect(MARGIN_LEFT_MM, cursor_y, CONTENT_WIDTH_MM, ov_box_h, style="DF")
            pdf.set_fill_color(*COLORS.secondary)
            pdf.rect(MARGIN_LEFT_MM, cursor_y, 2.8, ov_box_h, style="F")

            pdf.set_xy(MARGIN_LEFT_MM + 6.5, cursor_y + 4.5)
            pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.subheading_pt)
            pdf.set_text_color(*COLORS.secondary)
            pdf.cell(CONTENT_WIDTH_MM - 11.0, 6.0, "Document Scope & Study Focus")

            pdf.set_xy(MARGIN_LEFT_MM + 6.5, cursor_y + 11.5)
            pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_pt)
            pdf.set_text_color(*COLORS.text_main)
            pdf.multi_cell(CONTENT_WIDTH_MM - 11.0, TYPE_SCALE.body_lh, overview_safe, align="L")
            cursor_y += ov_box_h + 9.0

    # Chapter / Section Roadmap Preview on Cover Page
    if doc.sections and cursor_y < PRINTABLE_BOTTOM_MM - 38.0:
        max_preview = min(len(doc.sections), int((PRINTABLE_BOTTOM_MM - cursor_y - 24.0) // 6.5))
        if max_preview >= 1:
            box_h = 14.0 + max_preview * 6.5 + (6.0 if len(doc.sections) > max_preview else 2.0)
            pdf.set_fill_color(*COLORS.card_bg)
            pdf.set_draw_color(*COLORS.border)
            pdf.rect(MARGIN_LEFT_MM, cursor_y, CONTENT_WIDTH_MM, box_h, style="DF")

            pdf.set_xy(MARGIN_LEFT_MM + 6.0, cursor_y + 4.5)
            pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.subheading_pt)
            pdf.set_text_color(*COLORS.primary)
            pdf.cell(CONTENT_WIDTH_MM - 12.0, 6.0, f"Inside This Guide ({len(doc.sections)} Sections)")

            ry = cursor_y + 12.0
            for idx, sec in enumerate(doc.sections[:max_preview], start=1):
                h_txt = sanitize_text_for_pdf(sec.heading)
                if len(h_txt) > 74:
                    h_txt = h_txt[:71].rstrip() + "..."
                pdf.set_xy(MARGIN_LEFT_MM + 8.0, ry)
                pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.body_compact_pt)
                pdf.set_text_color(*COLORS.text_main)
                pdf.cell(CONTENT_WIDTH_MM - 14.0, 5.8, f"•  {h_txt}")
                ry += 6.5
            if len(doc.sections) > max_preview:
                pdf.set_xy(MARGIN_LEFT_MM + 8.0, ry)
                pdf.set_font(PRIMARY_FONT_FAMILY, "I", TYPE_SCALE.caption_pt)
                pdf.set_text_color(*COLORS.text_secondary)
                pdf.cell(CONTENT_WIDTH_MM - 14.0, 5.2, f"+ {len(doc.sections) - max_preview} more sections (see Table of Contents on Page 2)")

    # Subtle Cover Footer Strip inside bottom margin (disable auto_page_break temporarily so y=281 never overflows to Page 2)
    pdf.set_auto_page_break(False)
    pdf.set_xy(MARGIN_LEFT_MM, PAGE_HEIGHT_MM - 16.0)
    pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.footer_pt)
    pdf.set_text_color(*COLORS.text_secondary)
    pdf.cell(
        CONTENT_WIDTH_MM,
        5.0,
        "Prepared by CBSE Class 10 AI Study Coach  •  NCERT 2026–27 Edition",
        align="C",
    )
    pdf.set_auto_page_break(True, margin=MARGIN_BOTTOM_MM)


def estimate_toc_pages(section_count: int) -> int:
    """Estimate number of TOC pages needed so dynamic page numbers never overflow."""
    return max(1, math.ceil(max(1, section_count) / 24))


def render_toc_page(pdf: AcademicPDF, outline: Sequence[OutlineSection]) -> None:
    """Render dynamic Table of Contents with accurate page numbers and clickable links."""
    pdf.set_xy(MARGIN_LEFT_MM, MARGIN_TOP_MM)
    pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.chapter_heading_pt)
    pdf.set_text_color(*COLORS.primary)

    toc_title = "Table of Contents"
    is_hindi_doc = pdf.doc.subject == "Hindi" or bool(re.search(r"[\u0900-\u097f]", pdf.doc.title or ""))
    if is_hindi_doc:
        toc_title = "विषय-सूची  (Table of Contents)"
    pdf.cell(CONTENT_WIDTH_MM, 8.5, toc_title, new_x="LMARGIN", new_y="NEXT")

    line_y = pdf.get_y() + 1.5
    pdf.set_draw_color(*pdf.accent_color)
    pdf.set_line_width(0.6)
    pdf.line(MARGIN_LEFT_MM, line_y, MARGIN_LEFT_MM + 45.0, line_y)
    pdf.set_draw_color(*COLORS.border)
    pdf.set_line_width(0.25)
    pdf.line(MARGIN_LEFT_MM + 45.0, line_y, PAGE_WIDTH_MM - MARGIN_RIGHT_MM, line_y)
    pdf.set_y(line_y + 5.0)

    # Column header
    pdf.set_fill_color(*COLORS.primary)
    pdf.set_text_color(*COLORS.white)
    pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
    pdf.set_x(MARGIN_LEFT_MM)
    pdf.cell(CONTENT_WIDTH_MM - 22.0, 7.5, "  Section / Topic", fill=True)
    pdf.cell(22.0, 7.5, "Page  ", align="R", fill=True, new_x="LMARGIN", new_y="NEXT")

    row_h = 8.4
    for idx, section in enumerate(outline):
        if pdf.get_y() + row_h > PRINTABLE_BOTTOM_MM:
            pdf.add_page()
            pdf.set_xy(MARGIN_LEFT_MM, MARGIN_TOP_MM)
            pdf.set_fill_color(*COLORS.primary)
            pdf.set_text_color(*COLORS.white)
            pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
            pdf.cell(CONTENT_WIDTH_MM - 22.0, 7.5, "  Section / Topic (cont.)", fill=True)
            pdf.cell(22.0, 7.5, "Page  ", align="R", fill=True, new_x="LMARGIN", new_y="NEXT")

        bg = COLORS.light_bg if idx % 2 == 1 else COLORS.white
        pdf.set_fill_color(*bg)
        pdf.set_draw_color(*COLORS.border)
        pdf.set_line_width(0.15)

        link = pdf.add_link()
        pdf.set_link(link, page=section.page_number)

        y_row = pdf.get_y()
        pdf.rect(MARGIN_LEFT_MM, y_row, CONTENT_WIDTH_MM, row_h, style="DF")

        label = sanitize_text_for_pdf(section.name)
        if len(label) > 74:
            label = label[:71].rstrip() + "..."

        pdf.set_xy(MARGIN_LEFT_MM + 2.5, y_row + 1.2)
        pdf.set_font(PRIMARY_FONT_FAMILY, "B" if section.level == 0 else "", TYPE_SCALE.body_compact_pt)
        pdf.set_text_color(*COLORS.text_main)
        pdf.cell(CONTENT_WIDTH_MM - 26.0, 6.0, label, link=link)

        pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.body_compact_pt)
        pdf.set_text_color(*COLORS.secondary)
        pdf.cell(21.0, 6.0, str(section.page_number), align="R", link=link)
        pdf.set_y(y_row + row_h)

    # Compact, factual Chapter Study Map below TOC when space permits (avoids barren 70%-blank Page 2)
    remaining_toc_mm = PRINTABLE_BOTTOM_MM - pdf.get_y()
    if remaining_toc_mm >= 62.0 and pdf.doc.sections:
        from pdf_templates import (
            DefinitionBlock,
            DiagramBlock,
            FormulaBlock,
            QABlock,
            ReactionBlock,
            TableBlock,
            TimelineBlock,
        )

        defs_cnt = sum(1 for s in pdf.doc.sections for b in s.blocks if isinstance(b, DefinitionBlock))
        eq_cnt = sum(1 for s in pdf.doc.sections for b in s.blocks if isinstance(b, (FormulaBlock, ReactionBlock)))
        diag_titles = [b.title for s in pdf.doc.sections for b in s.blocks if isinstance(b, DiagramBlock)]
        tbl_cnt = sum(1 for s in pdf.doc.sections for b in s.blocks if isinstance(b, (TableBlock, TimelineBlock)))
        qa_cnt = sum(1 for s in pdf.doc.sections for b in s.blocks if isinstance(b, QABlock))

        pdf.set_y(pdf.get_y() + 8.0)
        box_y = pdf.get_y()
        stat_items = [
            ("Sections", str(len(pdf.doc.sections))),
            ("Key Terms", str(defs_cnt)),
            ("Formulas / Eqns", str(eq_cnt)),
            ("Diagrams", str(len(diag_titles))),
            ("Tables / Timelines", str(tbl_cnt)),
            ("Practice Q&As", str(qa_cnt)),
        ]
        visible_stats = [(lbl, val) for lbl, val in stat_items if int(val) > 0][:4]
        if len(visible_stats) < 3:
            visible_stats = stat_items[:3]

        # Metric Strip
        card_w = (CONTENT_WIDTH_MM - (len(visible_stats) - 1) * 4.0) / len(visible_stats)
        for i, (lbl, val) in enumerate(visible_stats):
            cx = MARGIN_LEFT_MM + i * (card_w + 4.0)
            pdf.set_fill_color(*COLORS.light_bg)
            pdf.set_draw_color(*COLORS.border)
            pdf.set_line_width(0.25)
            pdf.rect(cx, box_y, card_w, 20.0, style="DF")
            pdf.set_fill_color(*pdf.accent_color)
            pdf.rect(cx, box_y, card_w, 1.6, style="F")

            pdf.set_xy(cx, box_y + 3.5)
            pdf.set_font(PRIMARY_FONT_FAMILY, "B", 13.5)
            pdf.set_text_color(*COLORS.primary)
            pdf.cell(card_w, 6.5, val, align="C")

            pdf.set_xy(cx, box_y + 11.5)
            pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.caption_pt)
            pdf.set_text_color(*COLORS.text_secondary)
            pdf.cell(card_w, 4.8, lbl, align="C")

        guide_y = box_y + 26.0
        if guide_y + 36.0 <= PRINTABLE_BOTTOM_MM:
            bullets: list[str] = []
            if diag_titles:
                shown_diags = ", ".join(sanitize_text_for_pdf(t) for t in diag_titles[:3])
                if len(diag_titles) > 3:
                    shown_diags += f" (+{len(diag_titles) - 3} more)"
                bullets.append(f"Visual Diagrams Included: {shown_diags}")
            if eq_cnt:
                if pdf.doc.subject == "Mathematics":
                    bullets.append(
                        "Equations & Formulas: Review variable meanings, domain conditions, and step-by-step derivations."
                    )
                elif pdf.doc.subject == "Science":
                    bullets.append(
                        "Equations & Formulas: Review reaction conditions, physical states, SI units, and balanced coefficients."
                    )
                else:
                    bullets.append(
                        "Key Formulas & Rules: Review core rules, symbols, and standard formats."
                    )
            if qa_cnt:
                bullets.append(
                    f"Board Exam Practice: {qa_cnt} solved question(s) structured with CBSE marking points."
                )
            bullets.append(
                "Revision Workflow: Master key terms first, test recall on Q&A cards, then review the summary."
            )

            def _render_guide_text(y_start: float) -> float:
                gy = y_start + 11.2
                for b_txt in bullets:
                    pdf.set_xy(MARGIN_LEFT_MM + 6.5, gy)
                    pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.caption_pt)
                    pdf.set_text_color(*pdf.accent_color)
                    pdf.cell(3.8, 5.0, "•")
                    pdf.set_font(PRIMARY_FONT_FAMILY, "", TYPE_SCALE.caption_pt)
                    pdf.set_text_color(*COLORS.text_main)
                    pdf.multi_cell(CONTENT_WIDTH_MM - 14.0, 5.0, b_txt, align="L")
                    gy = max(gy + 6.0, pdf.get_y() + 1.2)
                return gy - y_start + 3.0

            with pdf.offset_rendering():
                box_h = _render_guide_text(guide_y)

            if guide_y + box_h <= PRINTABLE_BOTTOM_MM:
                pdf.set_fill_color(*COLORS.card_bg)
                pdf.set_draw_color(*COLORS.border)
                pdf.rect(MARGIN_LEFT_MM, guide_y, CONTENT_WIDTH_MM, box_h, style="DF")
                pdf.set_fill_color(*COLORS.secondary)
                pdf.rect(MARGIN_LEFT_MM, guide_y, 2.6, box_h, style="F")

                pdf.set_xy(MARGIN_LEFT_MM + 6.0, guide_y + 4.0)
                pdf.set_font(PRIMARY_FONT_FAMILY, "B", TYPE_SCALE.subheading_pt)
                pdf.set_text_color(*COLORS.primary)
                is_hindi_doc = pdf.doc.subject == "Hindi" or bool(re.search(r"[\u0900-\u097f]", pdf.doc.title or ""))
                hdr_lbl = "अध्ययन मार्गदर्शिका (Study Guide)" if is_hindi_doc else "How to Revise This Chapter"
                pdf.cell(CONTENT_WIDTH_MM - 10.0, 5.8, hdr_lbl)

                _render_guide_text(guide_y)
