"""LaTeX sanitization, high-DPI mathtext PNG rendering, and Unicode math fallback."""

from __future__ import annotations

from dataclasses import dataclass
import io
import logging
import re

import matplotlib
matplotlib.use("Agg")
from matplotlib import mathtext  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from PIL import Image  # noqa: E402

from coach_formatter import latex_to_unicode  # noqa: E402

logger = logging.getLogger("study_coach_bot.math")

_MATH_PROP = FontProperties(size=13, family="DejaVu Sans")
_ALLOWED_MATH_FUNCS = {
    "sin", "cos", "tan", "cosec", "csc", "sec", "cot", "log", "ln", "lim",
    "max", "min", "mod", "sqrt", "frac", "sum", "prod", "int", "left", "right",
    "mathrm", "mathbf", "text", "textbf", "stackrel", "alpha", "beta", "gamma",
    "theta", "pi", "Delta", "Sigma", "perp", "propto", "times", "div", "pm",
    "leq", "geq", "neq", "approx", "cdot", "rightarrow", "longrightarrow",
    "Rightarrow", "Leftrightarrow", "circ", "infty",
    "HCF", "LCM", "TSA", "CSA", "LSA", "SA", "AP", "LHS", "RHS", "Area",
}


@dataclass(frozen=True)
class RenderedFormula:
    """Result of rendering a LaTeX math/chemical equation."""

    png_bytes: bytes | None
    width_px: int
    height_px: int
    fallback_unicode: str


def _strip_markdown_noise(expr: str) -> str:
    cleaned = (expr or "").strip()
    cleaned = re.sub(r"^[•*\-]+\s*", "", cleaned)
    cleaned = cleaned.replace("`", "")
    cleaned = re.sub(r"\*+([^*\n]+)\*+", r"\1", cleaned)
    return cleaned.strip()


def sanitize_latex(expr: str) -> str:
    """Normalize AI-generated LaTeX so matplotlib.mathtext renders cleanly without raw commands."""
    cleaned = _strip_markdown_noise(expr)
    if not cleaned:
        return ""

    # Strip outer $...$, $$...$$, \[...\], \(...\)
    cleaned = re.sub(r"^\$\$|\$\$$", "", cleaned).strip()
    cleaned = re.sub(r"^\$|\$$", "", cleaned).strip()
    cleaned = re.sub(r"^\\\[|\\\]$|^\\\(|\\\)$", "", cleaned).strip()

    # Replace \left / \right sizing commands cleanly so mathtext never chokes or leaks them
    cleaned = re.sub(r"\\left\s*([(\[{|.])", r"\1", cleaned)
    cleaned = re.sub(r"\\right\s*([)\]}|.])", r"\1", cleaned)
    cleaned = re.sub(r"\\(?:left|right)\b", "", cleaned)

    # Convert common amsmath commands into mathtext-compatible equivalents (preserve spaces in \text)
    def _rm_with_spaces(prefix: str, body: str) -> str:
        spaced = re.sub(r"\s+", r"\\ ", body.strip())
        return rf"\{prefix}{{{spaced}}}"

    cleaned = re.sub(r"\\text\{([^{}]*)\}", lambda m: _rm_with_spaces("mathrm", m.group(1)), cleaned)
    cleaned = re.sub(r"\\textbf\{([^{}]*)\}", lambda m: _rm_with_spaces("mathbf", m.group(1)), cleaned)
    cleaned = re.sub(r"\\operatorname\{([^{}]*)\}", lambda m: _rm_with_spaces("mathrm", m.group(1)), cleaned)
    cleaned = re.sub(
        r"\\xrightarrow\[([^\]]*)\]\{([^{}]*)\}",
        lambda m: (
            rf"\stackrel{{\mathrm{{{re.sub(r'\s+', r'\\ ', m.group(2).strip())}}}}}{{\longrightarrow}}"
            if m.group(2).strip()
            else r"\longrightarrow"
        ),
        cleaned,
    )
    cleaned = re.sub(
        r"\\xrightarrow\{([^{}]*)\}",
        lambda m: rf"\stackrel{{\mathrm{{{re.sub(r'\s+', r'\\ ', m.group(1).strip())}}}}}{{\longrightarrow}}",
        cleaned,
    )
    cleaned = cleaned.replace(r"\implies", r"\Rightarrow").replace(r"\iff", r"\Leftrightarrow")
    cleaned = cleaned.replace(r"\tfrac", r"\frac").replace(r"\dfrac", r"\frac")
    cleaned = cleaned.replace(r"\cdot", r"\cdot ")
    cleaned = cleaned.replace("×", r"\times ").replace("÷", r"\div ").replace("±", r"\pm ")
    cleaned = cleaned.replace("≤", r"\leq ").replace("≥", r"\geq ").replace("≠", r"\neq ")
    cleaned = cleaned.replace("→", r"\rightarrow ").replace("⇒", r"\Rightarrow ")
    cleaned = cleaned.replace("√", r"\sqrt")
    cleaned = cleaned.replace("²", "^2").replace("³", "^3")
    cleaned = re.sub(r"\^\s*°", "°", cleaned)
    cleaned = cleaned.replace("°", r"^\circ")
    cleaned = cleaned.replace("α", r"\alpha ").replace("β", r"\beta ").replace("γ", r"\gamma ")
    cleaned = cleaned.replace("θ", r"\theta ").replace("π", r"\pi ").replace("Δ", r"\Delta ")
    cleaned = cleaned.replace("Σ", r"\Sigma ").replace("⊥", r"\perp ").replace("∝", r"\propto ")

    # Repair shorthand like \frac a b -> \frac{a}{b} or \sqrt x -> \sqrt{x}
    cleaned = re.sub(r"\\frac\s+([A-Za-z0-9])\s+([A-Za-z0-9])", r"\\frac{\1}{\2}", cleaned)
    cleaned = re.sub(r"\\sqrt\s+([A-Za-z0-9])", r"\\sqrt{\1}", cleaned)

    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _has_prose_words(sanitized: str) -> bool:
    """Return True if expression has multi-word English prose that mathtext would mash together."""
    without_rm = re.sub(r"\\(?:mathrm|mathbf)\{[^{}]*\}", "", sanitized)
    without_cmds = re.sub(r"\\[A-Za-z]+", "", without_rm)
    words = [w for w in re.findall(r"[A-Za-z]{2,}", without_cmds) if w not in _ALLOWED_MATH_FUNCS]
    return len(words) >= 2


def _needs_2d_mathtext(sanitized: str) -> bool:
    """Return True when an equation benefits from 2D LaTeX rendering (fractions, roots, etc.)."""
    return bool(re.search(r"\\(?:frac|sqrt|sum|int|stackrel|bar)|_\{|\^\{", sanitized))


def latex_to_clean_unicode(expr: str) -> str:
    """Convert any LaTeX expression to readable Unicode with zero raw backslash commands."""
    raw = _strip_markdown_noise(expr)
    if not raw:
        return ""

    cleaned = re.sub(r"\\left\s*([(\[{|.])", r"\1", raw)
    cleaned = re.sub(r"\\right\s*([)\]}|.])", r"\1", cleaned)
    cleaned = re.sub(r"\\(?:left|right)\b", "", cleaned)
    cleaned = cleaned.replace(r"\tfrac", r"\frac").replace(r"\dfrac", r"\frac")
    cleaned = re.sub(r"\^\s*\{\s*\\circ\s*\}|\^\s*\\circ|\\circ", "°", cleaned)
    cleaned = cleaned.replace(r"\longrightarrow", "→").replace(r"\perp", "⊥")
    cleaned = cleaned.replace(r"\alpha", "α").replace(r"\beta", "β").replace(r"\gamma", "γ")
    cleaned = cleaned.replace(r"\Sigma", "Σ").replace(r"\sum", "Σ")
    cleaned = cleaned.replace(r"\infty", "∞")
    # Preserve standard math function names (sin, cos, tan, etc.) before stripping unknown commands
    cleaned = re.sub(
        r"\\(sin|cos|tan|cosec|csc|sec|cot|log|ln|lim|max|min)\b",
        r"\1",
        cleaned,
    )
    cleaned = re.sub(r"\\(?:mathrm|mathbf)\{([^{}]*)\}", r"\1", cleaned)
    cleaned = re.sub(r"\\frac\{([A-Za-z0-9]+)\}\{([A-Za-z0-9]+)\}", r"\1/\2", cleaned)
    cleaned = latex_to_unicode(cleaned)
    cleaned = re.sub(r"\\[a-zA-Z]+", "", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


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

    prop = _MATH_PROP if font_size == 13 else FontProperties(size=font_size, family="DejaVu Sans")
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
        return RenderedFormula(buf.getvalue(), w, h, fallback)
    except Exception:
        logger.debug("mathtext fallback to Unicode for formula: %s", expr, exc_info=True)
        return RenderedFormula(None, 0, 0, fallback)
