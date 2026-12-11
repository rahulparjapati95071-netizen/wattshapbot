"""Unicode & Devanagari font registration with HarfBuzz shaping for fpdf2."""

from __future__ import annotations

from bisect import bisect_left
import logging
from pathlib import Path
import re
from typing import Any

import matplotlib
from fpdf import FPDF
from fpdf.line_break import Fragment

logger = logging.getLogger("study_coach_bot.fonts")

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
_ACTUAL_TEXT_PATCHED = False

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_FONTS_DIR = _PROJECT_ROOT / "fonts"
_MPL_TTF_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"

PRIMARY_FONT_FAMILY = "NotoSans"
DEVANAGARI_FONT_FAMILY = "NotoDeva"
SYMBOL_FONT_FAMILY = "DejaVuMath"
STIX_FONT_FAMILY = "STIXMath"


def sanitize_text_for_pdf(text: str) -> str:
    """Normalize rare whitespace & astral emojis while preserving Latin, Devanagari, and Math Unicode."""
    cleaned = (text or "").replace("\u202f", " ").replace("\u00a0", " ").replace("\u200b", "")
    # Remove astral emojis / variation selectors unsupported by academic text fonts
    cleaned = re.sub(r"[\U00010000-\U0010ffff\ufe00-\ufe0f]", "", cleaned)
    return cleaned


def _install_devanagari_actual_text_patch() -> None:
    """Wrap multi-glyph HarfBuzz Devanagari clusters in PDF /ActualText spans.

    fpdf2 maps a whole HarfBuzz cluster's Unicode sequence onto its first glyph
    and leaves subsequent glyphs in the same cluster (e.g. base consonant after
    reordered 'ि' matra or reph 'र्') without a ToUnicode entry, causing PDF text
    extractors to emit raw subset CIDs. Wrapping each multi-glyph cluster in
    ISO 32000-1 /Span <</ActualText ...>> BDC ... EMC preserves exact visual
    HarfBuzz shaping while making extracted/copied/searched Hindi text 100% clean.
    """
    global _ACTUAL_TEXT_PATCHED
    if _ACTUAL_TEXT_PATCHED:
        return

    orig_render = Fragment.render_with_text_shaping

    def _render_with_devanagari_actual_text(
        self: Fragment, pos_x: float, pos_y: float, h: float, word_spacing: float = 0
    ) -> str:
        text_str = self.string
        if not text_str or not _DEVANAGARI_RE.search(text_str):
            return orig_render(self, pos_x, pos_y, h, word_spacing)

        font = self.font
        glyph_infos, glyph_positions = font.perform_harfbuzz_shaping(
            text_str, self.font_size_pt, self.text_shaping_parameters
        )
        if not glyph_infos:
            return ""

        cluster_list = sorted({int(gi.cluster) for gi in glyph_infos})
        cluster_chars: dict[int, list[str]] = {}
        for idx, ch in enumerate(text_str):
            pos = bisect_left(cluster_list, idx)
            if pos == 0:
                cl = cluster_list[0]
            elif pos == len(cluster_list) or cluster_list[pos] != idx:
                cl = cluster_list[pos - 1]
            else:
                cl = cluster_list[pos]
            cluster_chars.setdefault(cl, []).append(ch)

        cl_counts: dict[int, int] = {}
        for gi in glyph_infos:
            cl_counts[gi.cluster] = cl_counts.get(gi.cluster, 0) + 1

        space_mapped_code = font.subset.pick(ord(" "))

        def _adjust_pos(val: float) -> float:
            return (
                val
                * font.scale
                * self.font_size_pt
                * (self.font_stretching / 100)
                / 1000
                / self.k
            )

        char_spacing = self.char_spacing * (self.font_stretching / 100) / self.k
        ret = ""
        text_buf = ""
        seen_clusters: set[int] = set()
        i = 0
        n = len(glyph_infos)

        while i < n:
            gi = glyph_infos[i]
            cl = gi.cluster

            if cl_counts.get(cl, 0) > 1 and cl not in seen_clusters:
                if text_buf:
                    ret += f"({text_buf}) Tj "
                    text_buf = ""
                seen_clusters.add(cl)
                cl_text = "".join(cluster_chars.pop(cl, []))
                j = i
                cl_ret = ""
                cl_buf = ""
                pending_tm = ""
                while j < n and glyph_infos[j].cluster == cl:
                    gj = glyph_infos[j]
                    gp = glyph_positions[j]
                    gname = font.ttfont.getGlyphName(gj.codepoint)
                    gwidth = round(font.scale * font.ttfont["hmtx"].metrics[gname][0])
                    uni = [ord(c) for c in cl_text] if j == i else []
                    glyph = font.subset.get_glyph(
                        glyph=gj.codepoint,
                        unicode=tuple(uni),
                        glyph_name=gname,
                        glyph_width=gwidth,
                    )
                    if glyph is not None:
                        mc = font.subset.pick_glyph(glyph)
                        if mc is not None:
                            ch = font.escape_text(chr(mc))
                            force_pos = (
                                gwidth != gp.x_advance
                                or gp.x_offset != 0
                                or gp.y_offset != 0
                                or gp.y_advance != 0
                            )
                            if gp.x_offset != 0 or gp.y_offset != 0:
                                if cl_buf:
                                    cl_ret += f"({cl_buf}) Tj "
                                    cl_buf = ""
                                ox = pos_x + _adjust_pos(gp.x_offset)
                                oy = pos_y - _adjust_pos(gp.y_offset)
                                cl_ret += f"1 0 0 1 {ox * self.k:.2f} {(h - oy) * self.k:.2f} Tm "
                            cl_buf += ch
                            pos_x += _adjust_pos(gp.x_advance) + char_spacing
                            pos_y += _adjust_pos(gp.y_advance)
                            if force_pos:
                                if cl_buf:
                                    cl_ret += f"({cl_buf}) Tj "
                                    cl_buf = ""
                                tm = f"1 0 0 1 {pos_x * self.k:.2f} {(h - pos_y) * self.k:.2f} Tm "
                                if j + 1 < n and glyph_infos[j + 1].cluster == cl:
                                    cl_ret += tm
                                else:
                                    pending_tm = tm
                    j += 1
                if cl_buf:
                    cl_ret += f"({cl_buf}) Tj "
                if cl_text and cl_ret:
                    hex_u16 = "FEFF" + cl_text.encode("utf-16-be").hex().upper()
                    ret += f"/Span <</ActualText <{hex_u16}>>> BDC {cl_ret}EMC {pending_tm}"
                else:
                    ret += cl_ret + pending_tm
                i = j
                continue

            gp = glyph_positions[i]
            gname = font.ttfont.getGlyphName(gi.codepoint)
            gwidth = round(font.scale * font.ttfont["hmtx"].metrics[gname][0])
            uni = [ord(c) for c in cluster_chars.pop(cl, [])] if cl in cluster_chars else []
            glyph = font.subset.get_glyph(
                glyph=gi.codepoint,
                unicode=tuple(uni),
                glyph_name=gname,
                glyph_width=gwidth,
            )
            if glyph is not None:
                mc = font.subset.pick_glyph(glyph)
                if mc is not None:
                    ch = font.escape_text(chr(mc))
                    force_pos = (
                        gwidth != gp.x_advance
                        or gp.x_offset != 0
                        or gp.y_offset != 0
                        or gp.y_advance != 0
                    )
                    if gp.x_offset != 0 or gp.y_offset != 0:
                        if text_buf:
                            ret += f"({text_buf}) Tj "
                            text_buf = ""
                        ox = pos_x + _adjust_pos(gp.x_offset)
                        oy = pos_y - _adjust_pos(gp.y_offset)
                        ret += f"1 0 0 1 {ox * self.k:.2f} {(h - oy) * self.k:.2f} Tm "
                    text_buf += ch
                    pos_x += _adjust_pos(gp.x_advance) + char_spacing
                    pos_y += _adjust_pos(gp.y_advance)
                    if word_spacing and mc == space_mapped_code:
                        pos_x += word_spacing
                    if force_pos or (word_spacing and mc == space_mapped_code):
                        if text_buf:
                            ret += f"({text_buf}) Tj "
                            text_buf = ""
                        ret += f"1 0 0 1 {pos_x * self.k:.2f} {(h - pos_y) * self.k:.2f} Tm "
            i += 1

        if text_buf:
            ret += f"({text_buf}) Tj"
        return ret.strip()

    Fragment.render_with_text_shaping = _render_with_devanagari_actual_text  # type: ignore[method-assign]

    orig_render_styled_line = FPDF._render_styled_text_line

    def _render_styled_line_preserving_font_state(
        self: FPDF,
        text_line: Any,
        h: float | None = None,
        border: str | int = 0,
        new_x: Any = None,
        new_y: Any = None,
        fill: bool = False,
        link: str | int | None = "",
        center: bool = False,
        padding: Any = None,
        prevent_font_change: bool = False,
    ) -> bool:
        # fpdf2 emits _set_font_for_page inside `q ... Q` when line 1 begins with a
        # fallback font (e.g., Devanagari), then Q pops it while keeping
        # current_font_is_set_on_page=True; subsequent lines starting in the primary
        # Latin font would inherit the stale outer font (e.g. 8.5pt italic).
        if (
            not prevent_font_change
            and not self.current_font_is_set_on_page
            and self.current_font is not None
            and self.page > 0
        ):
            self._out(self._set_font_for_page(self.current_font, self.font_size_pt))
        kwargs: dict[str, Any] = {
            "h": h,
            "border": border,
            "fill": fill,
            "link": link,
            "center": center,
            "padding": padding,
            "prevent_font_change": prevent_font_change,
        }
        if new_x is not None:
            kwargs["new_x"] = new_x
        if new_y is not None:
            kwargs["new_y"] = new_y
        return orig_render_styled_line(self, text_line, **kwargs)

    FPDF._render_styled_text_line = _render_styled_line_preserving_font_state  # type: ignore[method-assign]
    _ACTUAL_TEXT_PATCHED = True


def _enable_harfbuzz_if_available(pdf: FPDF) -> bool:
    """Enable fpdf2 HarfBuzz text shaping for proper Devanagari matras & conjuncts."""
    try:
        import uharfbuzz  # noqa: F401
        _install_devanagari_actual_text_patch()
        pdf.set_text_shaping(True)
        return True
    except Exception:
        logger.warning("uharfbuzz not available; complex Devanagari shaping may be degraded.")
        return False


def register_academic_fonts(pdf: FPDF, *, prefer_devanagari: bool = False) -> dict[str, bool]:
    """Register and embed Noto Sans, Noto Sans Devanagari, DejaVu Sans, and STIX fonts."""
    shaping_enabled = _enable_harfbuzz_if_available(pdf)

    noto_reg = _FONTS_DIR / "NotoSans-Regular.ttf"
    noto_bold = _FONTS_DIR / "NotoSans-Bold.ttf"
    noto_ital = _FONTS_DIR / "NotoSans-Italic.ttf"
    noto_bi = _FONTS_DIR / "NotoSans-BoldItalic.ttf"

    deva_reg = _FONTS_DIR / "NotoSansDevanagari-Regular.ttf"
    deva_bold = _FONTS_DIR / "NotoSansDevanagari-Bold.ttf"

    dj_reg = _MPL_TTF_DIR / "DejaVuSans.ttf"
    dj_bold = _MPL_TTF_DIR / "DejaVuSans-Bold.ttf"
    dj_ital = _MPL_TTF_DIR / "DejaVuSans-Oblique.ttf"
    dj_bi = _MPL_TTF_DIR / "DejaVuSans-BoldOblique.ttf"
    stix = _MPL_TTF_DIR / "STIXGeneral.ttf"

    has_noto = noto_reg.is_file() and noto_bold.is_file()
    has_deva = deva_reg.is_file()
    has_dejavu = dj_reg.is_file()

    if has_noto:
        pdf.add_font(PRIMARY_FONT_FAMILY, "", str(noto_reg))
        pdf.add_font(PRIMARY_FONT_FAMILY, "B", str(noto_bold))
        pdf.add_font(PRIMARY_FONT_FAMILY, "I", str(noto_ital if noto_ital.is_file() else noto_reg))
        pdf.add_font(PRIMARY_FONT_FAMILY, "BI", str(noto_bi if noto_bi.is_file() else noto_bold))
    elif has_dejavu:
        pdf.add_font(PRIMARY_FONT_FAMILY, "", str(dj_reg))
        pdf.add_font(PRIMARY_FONT_FAMILY, "B", str(dj_bold if dj_bold.is_file() else dj_reg))
        pdf.add_font(PRIMARY_FONT_FAMILY, "I", str(dj_ital if dj_ital.is_file() else dj_reg))
        pdf.add_font(PRIMARY_FONT_FAMILY, "BI", str(dj_bi if dj_bi.is_file() else dj_reg))

    fallbacks: list[str] = []

    if has_deva:
        # Register across all 4 styles so Bold/Italic/BoldItalic text NEVER drops Hindi glyphs!
        deva_b = deva_bold if deva_bold.is_file() else deva_reg
        pdf.add_font(DEVANAGARI_FONT_FAMILY, "", str(deva_reg))
        pdf.add_font(DEVANAGARI_FONT_FAMILY, "B", str(deva_b))
        pdf.add_font(DEVANAGARI_FONT_FAMILY, "I", str(deva_reg))
        pdf.add_font(DEVANAGARI_FONT_FAMILY, "BI", str(deva_b))
        fallbacks.append(DEVANAGARI_FONT_FAMILY)

    if has_dejavu:
        pdf.add_font(SYMBOL_FONT_FAMILY, "", str(dj_reg))
        pdf.add_font(SYMBOL_FONT_FAMILY, "B", str(dj_bold if dj_bold.is_file() else dj_reg))
        pdf.add_font(SYMBOL_FONT_FAMILY, "I", str(dj_ital if dj_ital.is_file() else dj_reg))
        pdf.add_font(SYMBOL_FONT_FAMILY, "BI", str(dj_bi if dj_bi.is_file() else dj_reg))
        fallbacks.append(SYMBOL_FONT_FAMILY)

    if stix.is_file():
        pdf.add_font(STIX_FONT_FAMILY, "", str(stix))
        pdf.add_font(STIX_FONT_FAMILY, "B", str(stix))
        pdf.add_font(STIX_FONT_FAMILY, "I", str(stix))
        pdf.add_font(STIX_FONT_FAMILY, "BI", str(stix))
        fallbacks.append(STIX_FONT_FAMILY)

    if fallbacks:
        pdf.set_fallback_fonts(fallbacks)

    return {
        "noto_loaded": has_noto,
        "devanagari_loaded": has_deva,
        "devanagari_bold_loaded": deva_bold.is_file(),
        "dejavu_loaded": has_dejavu,
        "shaping_enabled": shaping_enabled,
        "prefer_devanagari": prefer_devanagari,
    }
