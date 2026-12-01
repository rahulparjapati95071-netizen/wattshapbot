"""LaTeX & Chemistry sanitization, vector SVG / high-DPI PNG math rendering, and rich Unicode fallback."""

from __future__ import annotations

from dataclasses import dataclass
import io
import logging
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import mathtext  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from PIL import Image  # noqa: E402

from coach_formatter import latex_to_unicode  # noqa: E402

logger = logging.getLogger("study_coach_bot.math")

_MATH_PROP = FontProperties(size=13, family="STIXGeneral")
_ALLOWED_MATH_FUNCS = {
    "sin", "cos", "tan", "cosec", "csc", "sec", "cot", "log", "ln", "lim",
    "max", "min", "mod", "sqrt", "frac", "sum", "prod", "int", "left", "right",
    "mathrm", "mathbf", "text", "textbf", "overset", "stackrel", "alpha", "beta", "gamma",
    "theta", "phi", "omega", "lambda", "mu", "rho", "sigma", "pi", "Delta",
    "Sigma", "Omega", "perp", "propto", "times", "div", "pm", "mp", "leq", "geq",
    "neq", "approx", "equiv", "cdot", "rightarrow", "longrightarrow", "leftarrow",
    "leftrightarrow", "Rightarrow", "Leftrightarrow", "circ", "infty", "angle",
    "triangle", "overline", "bar", "hat", "vec",
    "HCF", "LCM", "TSA", "CSA", "LSA", "SA", "AP", "LHS", "RHS", "Area",
    "Volume", "Mean", "Median", "Mode", "CO", "NaHCO", "Na", "Ca", "OH", "SO",
    "NO", "NH", "Cl", "Fe", "Cu", "Zn", "Ag", "Mg", "Al", "aq",
}

_SUBSCRIPT_EXT = str.maketrans(
    "0123456789+-=()aehijklmnoprstuvx",
    "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ",
)
_SUPERSCRIPT_EXT = str.maketrans(
    "0123456789+-=()ni",
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ",
)

_METADATA_RE = re.compile(r"<metadata>.*?</metadata>", re.DOTALL | re.IGNORECASE)


@dataclass(frozen=True)
class RenderedFormula:
    """Result of rendering a LaTeX math/chemical equation (vector SVG, optional PNG, and Unicode)."""

    png_bytes: bytes | None
    width_px: int
    height_px: int
    fallback_unicode: str
    svg_bytes: bytes | None = None
    width_mm: float = 0.0
    height_mm: float = 0.0


def _strip_markdown_noise(expr: str) -> str:
    cleaned = (expr or "").strip()
    cleaned = re.sub(r"^[•*\-]+\s*", "", cleaned)
    cleaned = cleaned.replace("`", "")
    cleaned = re.sub(r"\*+([^*\n]+)\*+", r"\1", cleaned)
    return cleaned.strip()


def _expand_mhchem_body(body: str) -> str:
    """Convert mhchem \\ce{...} notation into standard LaTeX math+mathrm syntax."""
    s = body.strip()
    s = s.replace("<=>", r" \leftrightarrow ")
    s = s.replace("<->", r" \leftrightarrow ")
    s = s.replace("->", r" \rightarrow ")
    s = s.replace("<-", r" \leftarrow ")
    s = re.sub(r"\s*\.\s*", lambda _: r" \cdot ", s)
    # Charges like ^{2-} or ^2+ at end of species
    s = re.sub(r"([A-Za-z0-9)\]])\^\{([0-9]*[+-])\}", r"\1^{\2}", s)
    # Wrap chemical element sequences (e.g. CO2, H2O, C6H12O6, NaHCO3, SO4)
    def _fmt_species(m: re.Match[str]) -> str:
        token = m.group(0)
        if token in {"rightarrow", "leftarrow", "leftrightarrow", "cdot"}:
            return token
        # Replace trailing/inner digits after letters/parens with subscripts
        formatted = re.sub(r"(?<=[A-Za-z)\]])(\d+)", lambda dm: f"_{{{dm.group(1)}}}", token)
        # Keep element letters upright in \mathrm
        formatted = re.sub(r"([A-Za-z]+)", lambda lm: rf"\mathrm{{{lm.group(1)}}}", formatted)
        return formatted

    parts = re.split(r"(\\[A-Za-z]+|\s+|\+)", s)
    out_parts: list[str] = []
    for part in parts:
        if not part or part.isspace() or part.startswith("\\") or part == "+":
            out_parts.append(part)
        else:
            # Handle leading stoichiometric coefficient like 6CO2 -> 6\mathrm{CO}_2
            coeff_m = re.match(r"^(\d+)(.+)$", part)
            if coeff_m:
                out_parts.append(coeff_m.group(1) + _fmt_species(re.match(r".*", coeff_m.group(2))))  # type: ignore[arg-type]
            else:
                out_parts.append(re.sub(r"[A-Za-z][A-Za-z0-9()]*", _fmt_species, part))
    return "".join(out_parts)


def _expand_ce_commands(text: str) -> str:
    """Replace all \\ce{...} blocks (supporting one level of nested braces)."""
    pattern = re.compile(r"\\ce\{((?:[^{}]|\{[^{}]*\})*)\}")
    prev = None
    out = text
    while prev != out:
        prev = out
        out = pattern.sub(lambda m: _expand_mhchem_body(m.group(1)), out)
    return out


def _convert_unicode_scripts_to_latex(text: str) -> str:
    """Convert Unicode superscripts/subscripts back to LaTeX for clean vector rendering."""
    sub_rev = {
        "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
        "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
        "ₙ": "n", "ᵢ": "i", "₊": "+", "₋": "-",
    }
    sup_rev = {
        "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
        "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
        "⁺": "+", "⁻": "-", "ⁿ": "n", "ⁱ": "i",
    }

    def _group_runs(src: str, mapping: dict[str, str], prefix: str) -> str:
        chars = "".join(re.escape(k) for k in mapping)
        return re.sub(
            rf"[{chars}]+",
            lambda m: f"{prefix}{{{''.join(mapping[ch] for ch in m.group(0))}}}",
            src,
        )

    out = _group_runs(text, sub_rev, "_")
    out = _group_runs(out, sup_rev, "^")
    return out


def sanitize_latex(expr: str) -> str:
    """Normalize AI-generated LaTeX so matplotlib.mathtext renders cleanly without raw commands."""
    cleaned = _strip_markdown_noise(expr)
    if not cleaned:
        return ""

    # Strip outer $...$, $$...$$, \[...\], \(...\)
    cleaned = re.sub(r"^\$\$|\$\$$", "", cleaned).strip()
    cleaned = re.sub(r"^\$|\$$", "", cleaned).strip()
    cleaned = re.sub(r"^\\\[|\\\]$|^\\\(|\\\)$", "", cleaned).strip()

    # Expand mhchem \ce{...} if present
    if r"\ce{" in cleaned:
        cleaned = _expand_ce_commands(cleaned)

    # Convert Unicode sub/superscripts (CO₂, x²) to LaTeX scripts
    cleaned = _convert_unicode_scripts_to_latex(cleaned)

    # Replace \left / \right sizing commands cleanly so mathtext never chokes or leaks them
    cleaned = re.sub(r"\\left\s*([(\[{|.])", r"\1", cleaned)
    cleaned = re.sub(r"\\right\s*([)\]}|.])", r"\1", cleaned)
    cleaned = re.sub(r"\\(?:left|right)\b", "", cleaned)

    # Expand \xrightarrow BEFORE \text/\mathrm so nested braces like \xrightarrow{\text{Sunlight}} are handled cleanly
    def _fmt_xrightarrow(label: str) -> str:
        plain = re.sub(r"\\(?:text|mathrm|mathbf)\{([^{}]*)\}", r"\1", label).strip()
        if not plain:
            return r"\longrightarrow"
        tokens = re.split(r"(\s+|_\{?[^{}\s]+\}?|\^\{?[^{}\s]+\}?|[+,=])", plain)
        out_toks: list[str] = []
        for tok in tokens:
            if not tok:
                continue
            if tok.isspace():
                out_toks.append(r"\ ")
            elif re.match(r"^[A-Za-z]+$", tok):
                out_toks.append(rf"\mathrm{{{tok}}}")
            else:
                out_toks.append(tok)
        return rf"\overset{{{''.join(out_toks)}}}{{\longrightarrow}}"

    cleaned = re.sub(
        r"\\xrightarrow\[[^\]]*\]\{((?:[^{}]|\{[^{}]*\})*)\}",
        lambda m: _fmt_xrightarrow(m.group(1)),
        cleaned,
    )
    cleaned = re.sub(
        r"\\xrightarrow\{((?:[^{}]|\{[^{}]*\})*)\}",
        lambda m: _fmt_xrightarrow(m.group(1)),
        cleaned,
    )

    # Convert common amsmath commands into mathtext-compatible equivalents (preserve spaces in \text)
    def _rm_with_spaces(prefix: str, body: str) -> str:
        spaced = re.sub(r"\s+", r"\\ ", body.strip())
        return rf"\{prefix}{{{spaced}}}"

    cleaned = re.sub(r"\\text\{([^{}]*)\}", lambda m: _rm_with_spaces("mathrm", m.group(1)), cleaned)
    cleaned = re.sub(r"\\textbf\{([^{}]*)\}", lambda m: _rm_with_spaces("mathbf", m.group(1)), cleaned)
    cleaned = re.sub(r"\\operatorname\{([^{}]*)\}", lambda m: _rm_with_spaces("mathrm", m.group(1)), cleaned)
    cleaned = cleaned.replace(r"\implies", r"\Rightarrow").replace(r"\iff", r"\Leftrightarrow")
    cleaned = cleaned.replace(r"\tfrac", r"\frac").replace(r"\dfrac", r"\frac")
    cleaned = cleaned.replace(r"\cdot", r"\cdot ")
    cleaned = cleaned.replace("×", r"\times ").replace("÷", r"\div ").replace("±", r"\pm ")
    cleaned = cleaned.replace("≤", r"\leq ").replace("≥", r"\geq ").replace("≠", r"\neq ")
    cleaned = cleaned.replace("≈", r"\approx ").replace("·", r"\cdot ")
    cleaned = cleaned.replace("→", r"\rightarrow ").replace("⇒", r"\Rightarrow ").replace("↔", r"\leftrightarrow ")
    cleaned = cleaned.replace("√", r"\sqrt")
    cleaned = re.sub(r"\^\s*°", "°", cleaned)
    cleaned = cleaned.replace("°", r"^\circ")
    cleaned = cleaned.replace("α", r"\alpha ").replace("β", r"\beta ").replace("γ", r"\gamma ")
    cleaned = cleaned.replace("θ", r"\theta ").replace("π", r"\pi ").replace("Δ", r"\Delta ")
    cleaned = cleaned.replace("Σ", r"\Sigma ").replace("⊥", r"\perp ").replace("∝", r"\propto ")
    cleaned = cleaned.replace("∞", r"\infty ").replace("Ω", r"\Omega ")

    # Standardize trig/log functions that lack backslash only when followed by ^ or ( or Greek
    cleaned = re.sub(r"(?<!\\)\b(cosec|sin|cos|tan|cot|sec|csc|log|ln)\b", lambda m: rf"\{m.group(1)}" if m.group(1) != "cosec" else r"\mathrm{cosec}", cleaned)

    # Repair shorthand like \frac a b -> \frac{a}{b} or \sqrt x -> \sqrt{x}
    cleaned = re.sub(r"\\frac\s+([A-Za-z0-9])\s+([A-Za-z0-9])", lambda m: rf"\frac{{{m.group(1)}}}{{{m.group(2)}}}", cleaned)
    cleaned = re.sub(r"\\sqrt\s+([A-Za-z0-9])", lambda m: rf"\sqrt{{{m.group(1)}}}", cleaned)

    # Wrap common bare chemical formulas when arrow is present so CO_2 renders upright
    if r"\rightarrow" in cleaned or r"\longrightarrow" in cleaned or r"\leftrightarrow" in cleaned:
        cleaned = re.sub(
            r"(?<!\\mathrm\{)(?<!\\)(?<![A-Za-z])([A-Z][a-z]?(?:_\{?\d+\}?|[A-Z][a-z]?|\([A-Z][a-z]?\)(?:_\{?\d+\}?))+)",
            lambda m: re.sub(r"([A-Za-z]+)", lambda lm: rf"\mathrm{{{lm.group(1)}}}", m.group(0)),
            cleaned,
        )

    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _has_prose_words(sanitized: str) -> bool:
    """Return True if expression has multi-word English prose that mathtext would mash together."""
    without_rm = sanitized
    prev = None
    while prev != without_rm:
        prev = without_rm
        without_rm = re.sub(r"\\(?:mathrm|mathbf)\{[^{}]*\}", "", without_rm)
    without_cmds = re.sub(r"\\[A-Za-z]+", "", without_rm)
    words = [w for w in re.findall(r"[A-Za-z]{2,}", without_cmds) if w not in _ALLOWED_MATH_FUNCS]
    return len(words) >= 2


def _has_non_latin_script(text: str) -> bool:
    """Return True if text contains Devanagari or other non-math scripts."""
    return bool(re.search(r"[\u0900-\u097f]", text or ""))


def _needs_2d_mathtext(sanitized: str) -> bool:
    """Return True when an equation benefits from 2D LaTeX rendering (fractions, roots, etc.)."""
    return bool(re.search(r"\\(?:frac|sqrt|sum|prod|int|overset|stackrel|overline|bar)|_\{|\^\{", sanitized))


def _is_renderable_equation(sanitized: str) -> bool:
    """Return True when an expression is a pure equation suitable for vector math rendering."""
    if not sanitized or _has_non_latin_script(sanitized) or _has_prose_words(sanitized):
        return False
    return bool(
        re.search(
            r"\\(?:frac|sqrt|sum|prod|int|overset|stackrel|overline|bar|times|div|pm|leq|geq|neq|approx|propto|rightarrow|longrightarrow|leftrightarrow|alpha|beta|gamma|theta|pi|Delta|Sigma|Omega)"
            r"|[_^]|=",
            sanitized,
        )
    )


def latex_to_clean_unicode(expr: str) -> str:
    """Convert any LaTeX or mhchem expression to readable Unicode with zero raw backslash commands."""
    raw = _strip_markdown_noise(expr)
    if not raw:
        return ""

    if r"\ce{" in raw:
        raw = _expand_ce_commands(raw)

    cleaned = re.sub(r"\\left\s*([(\[{|.])", r"\1", raw)
    cleaned = re.sub(r"\\right\s*([)\]}|.])", r"\1", cleaned)
    cleaned = re.sub(r"\\(?:left|right)\b", "", cleaned)
    cleaned = cleaned.replace(r"\tfrac", r"\frac").replace(r"\dfrac", r"\frac")
    cleaned = re.sub(r"\^\s*\{\s*\\circ\s*\}|\^\s*\\circ|\\circ", "°", cleaned)
    cleaned = cleaned.replace(r"\longrightarrow", "→").replace(r"\leftrightarrow", "⇌")
    cleaned = cleaned.replace(r"\leftarrow", "←").replace(r"\perp", "⊥")
    cleaned = cleaned.replace(r"\alpha", "α").replace(r"\beta", "β").replace(r"\gamma", "γ")
    cleaned = cleaned.replace(r"\phi", "φ").replace(r"\lambda", "λ").replace(r"\mu", "μ")
    cleaned = cleaned.replace(r"\rho", "ρ").replace(r"\sigma", "σ").replace(r"\omega", "ω")
    cleaned = cleaned.replace(r"\Omega", "Ω").replace(r"\angle", "∠").replace(r"\triangle", "△")
    cleaned = cleaned.replace(r"\Sigma", "Σ").replace(r"\sum", "Σ").replace(r"\infty", "∞")
    cleaned = cleaned.replace(r"\equiv", "≡").replace(r"\mp", "∓")

    # Preserve standard math function names before stripping unknown commands
    cleaned = re.sub(
        r"\\(sin|cos|tan|cosec|csc|sec|cot|log|ln|lim|max|min)\b",
        r"\1",
        cleaned,
    )
    cleaned = re.sub(r"\\(?:mathrm|mathbf|operatorname|text|textbf)\{([^{}]*)\}", r"\1", cleaned)
    cleaned = re.sub(r"\\bar\{([A-Za-z0-9])\}", lambda m: f"{m.group(1)}\u0304", cleaned)
    cleaned = re.sub(r"\\xrightarrow\[[^\]]*\]\{([^{}]*)\}", r"→ (\1)", cleaned)
    cleaned = re.sub(r"\\xrightarrow\{([^{}]*)\}", r"→ (\1)", cleaned)
    cleaned = re.sub(r"\\frac\{([A-Za-z0-9]+)\}\{([A-Za-z0-9]+)\}", r"\1/\2", cleaned)
    cleaned = latex_to_unicode(cleaned)

    # Convert general subscripts/superscripts like a_n, a_{12}, x^n, 10^{-3}, SO_4^{2-}
    cleaned = re.sub(
        r"_\{([0-9+\-=()aehijklmnoprstuvx]+)\}",
        lambda m: m.group(1).translate(_SUBSCRIPT_EXT),
        cleaned,
    )
    cleaned = re.sub(
        r"_([0-9ni])(?![A-Za-z0-9])",
        lambda m: m.group(1).translate(_SUBSCRIPT_EXT),
        cleaned,
    )
    cleaned = re.sub(
        r"\^\{([0-9+\-=()ni]+)\}",
        lambda m: m.group(1).translate(_SUPERSCRIPT_EXT),
        cleaned,
    )
    cleaned = re.sub(
        r"\^([0-9ni])(?![A-Za-z0-9])",
        lambda m: m.group(1).translate(_SUPERSCRIPT_EXT),
        cleaned,
    )

    cleaned = re.sub(r"\\[a-zA-Z]+", "", cleaned)
    # Clean stray braces around simple terms
    cleaned = re.sub(r"\{([^{}]+)\}", r"\1", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _parse_svg_dimensions_mm(svg_text: str) -> tuple[float, float]:
    """Read exact width and height in millimeters from a matplotlib SVG string."""
    w_m = re.search(r'\bwidth="([0-9.]+)(pt|px|mm|in)?"', svg_text)
    h_m = re.search(r'\bheight="([0-9.]+)(pt|px|mm|in)?"', svg_text)
    if not w_m or not h_m:
        return 0.0, 0.0

    def _to_mm(val: float, unit: str) -> float:
        if unit == "mm":
            return val
        if unit == "in":
            return val * 25.4
        if unit == "px":
            return val * (25.4 / 96.0)
        return val * (25.4 / 72.0)  # SVG pt

    return _to_mm(float(w_m.group(1)), w_m.group(2) or "pt"), _to_mm(
        float(h_m.group(1)), h_m.group(2) or "pt"
    )


def _render_single_line_svg(sanitized: str, font_size: int, text_color: str) -> tuple[bytes, float, float] | None:
    """Render one sanitized LaTeX expression to crisp vector SVG (glyphs converted to paths)."""
    prev_fonttype = plt.rcParams.get("svg.fonttype", "path")
    prev_fontset = plt.rcParams.get("mathtext.fontset", "dejavusans")
    fig = None
    try:
        plt.rcParams["svg.fonttype"] = "path"
        plt.rcParams["mathtext.fontset"] = "stix"
        probe_fig = plt.figure(figsize=(1.0, 0.4), dpi=150)
        txt = probe_fig.text(0, 0, f"${sanitized}$", fontsize=font_size, color=text_color)
        probe_fig.canvas.draw()
        bbox = txt.get_window_extent(renderer=probe_fig.canvas.get_renderer())
        w_in = max(0.15, bbox.width / probe_fig.dpi)
        h_in = max(0.12, bbox.height / probe_fig.dpi)
        plt.close(probe_fig)

        pad = 0.03
        fig = plt.figure(figsize=(w_in + pad * 2, h_in + pad * 2), dpi=150)
        fig.patch.set_alpha(0.0)
        fig.text(
            pad / (w_in + pad * 2),
            pad / (h_in + pad * 2),
            f"${sanitized}$",
            fontsize=font_size,
            color=text_color,
            va="bottom",
            ha="left",
        )
        buf = io.BytesIO()
        fig.savefig(buf, format="svg", transparent=True, bbox_inches="tight", pad_inches=0.02)
        svg_str = _METADATA_RE.sub("", buf.getvalue().decode("utf-8"))
        w_mm, h_mm = _parse_svg_dimensions_mm(svg_str)
        if w_mm <= 0.1 or h_mm <= 0.1:
            return None
        return svg_str.encode("utf-8"), w_mm, h_mm
    except Exception:
        logger.debug("SVG mathtext rendering failed for: %s", sanitized, exc_info=True)
        return None
    finally:
        if fig is not None:
            plt.close(fig)
        plt.rcParams["svg.fonttype"] = prev_fonttype
        plt.rcParams["mathtext.fontset"] = prev_fontset


def render_latex_to_svg(
    expr: str,
    font_size: int = 13,
    text_color: str = "#142B4F",
) -> RenderedFormula:
    """Render pure math or chemical equations into crisp vector SVG with Unicode fallback."""
    fallback = latex_to_clean_unicode(expr)
    if _has_non_latin_script(expr):
        return RenderedFormula(None, 0, 0, fallback)

    # Support multi-line derivations separated by \\ or \n
    raw_clean = _strip_markdown_noise(expr)
    raw_clean = re.sub(r"\\begin\{(?:aligned|align\*?|gather\*?)\}|\\end\{(?:aligned|align\*?|gather\*?)\}", "", raw_clean)
    raw_clean = raw_clean.replace("&", " ")
    lines = [ln.strip() for ln in re.split(r"\\\\|\n", raw_clean) if ln.strip()]

    if len(lines) > 1:
        # Render each derivation step cleanly as Unicode lines if any contains prose, else render single combined or fallback
        if any(_has_prose_words(sanitize_latex(ln)) for ln in lines):
            multi_unicode = "\n".join(latex_to_clean_unicode(ln) for ln in lines)
            return RenderedFormula(None, 0, 0, multi_unicode)

    sanitized = sanitize_latex(expr)
    if not sanitized or len(sanitized) > 260 or "\n" in sanitized:
        return RenderedFormula(None, 0, 0, fallback)

    if not _is_renderable_equation(sanitized):
        return RenderedFormula(None, 0, 0, fallback)

    svg_res = _render_single_line_svg(sanitized, font_size=font_size, text_color=text_color)
    if svg_res is not None:
        svg_bytes, w_mm, h_mm = svg_res
        return RenderedFormula(
            png_bytes=None,
            width_px=int(round(w_mm * 11.8)),
            height_px=int(round(h_mm * 11.8)),
            fallback_unicode=fallback,
            svg_bytes=svg_bytes,
            width_mm=w_mm,
            height_mm=h_mm,
        )
    return RenderedFormula(None, 0, 0, fallback)


def render_latex_to_png(
    expr: str,
    dpi: int = 300,
    font_size: int = 13,
    text_color: str = "#0F172A",
) -> RenderedFormula:
    """Render 2D LaTeX math into a crisp PNG; use clean spaced Unicode for prose-like equations."""
    fallback = latex_to_clean_unicode(expr)
    sanitized = sanitize_latex(expr)
    if not sanitized or len(sanitized) > 220 or "\n" in sanitized:
        return RenderedFormula(None, 0, 0, fallback)

    # Avoid squishing English prose in LaTeX math mode (e.g. 'Area of sector = ...')
    if _has_prose_words(sanitized) or not _needs_2d_mathtext(sanitized):
        return RenderedFormula(None, 0, 0, fallback)

    prop = _MATH_PROP if font_size == 13 else FontProperties(size=font_size, family="STIXGeneral")
    buf = io.BytesIO()
    try:
        mathtext.math_to_image(
            f"${sanitized}$",
            buf,
            dpi=dpi,
            format="png",
            prop=prop,
            color=text_color,
        )
        buf.seek(0)
        with Image.open(buf) as img:
            w, h = img.size
        svg_res = _render_single_line_svg(sanitized, font_size=font_size, text_color=text_color)
        return RenderedFormula(
            png_bytes=buf.getvalue(),
            width_px=w,
            height_px=h,
            fallback_unicode=fallback,
            svg_bytes=svg_res[0] if svg_res else None,
            width_mm=svg_res[1] if svg_res else 0.0,
            height_mm=svg_res[2] if svg_res else 0.0,
        )
    except Exception:
        logger.debug("mathtext fallback to Unicode for formula: %s", expr, exc_info=True)
        return RenderedFormula(None, 0, 0, fallback)
