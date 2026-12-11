"""Procedural educational diagram generator fallback (SVG & high-DPI Matplotlib PNG)."""

from __future__ import annotations

import html
import io
import re
from typing import Callable, Sequence

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")


def _svg_wrap(width: int, height: int, body: str) -> bytes:
    def _pick_font(match: re.Match[str]) -> str:
        tag = match.group(0)
        font_name = "NotoDeva" if _DEVANAGARI_RE.search(tag) else "DejaVuMath"
        return tag.replace('font-family="sans-serif"', f'font-family="{font_name}"')

    normalized = re.sub(r"<text\b[^>]*>.*?</text>", _pick_font, body, flags=re.DOTALL)
    normalized = normalized.replace('font-family="sans-serif"', 'font-family="DejaVuMath"')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}">'
        '<rect x="0" y="0" width="100%" height="100%" fill="#FFFFFF" rx="8"/>'
        f"{normalized}</svg>"
    ).encode("utf-8")


def _fig_to_png_bytes(fig: plt.Figure, dpi: int = 200) -> tuple[bytes, float]:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    w_in, h_in = fig.get_size_inches()
    plt.close(fig)
    return buf.getvalue(), float(w_in / h_in) if h_in > 0 else 1.8


# ---------------------------------------------------------------------------
# Mathematics diagrams
# ---------------------------------------------------------------------------

def _bpt_triangle_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Basic Proportionality Theorem (Thales Theorem)</text>
    <polygon points="240,46 110,215 390,215" fill="#EFF6FF" stroke="#142B4F" stroke-width="2.5"/>
    <!-- DE parallel to BC -->
    <line x1="175" y1="130" x2="315" y2="130" stroke="#0D9488" stroke-width="2.6"/>
    <circle cx="240" cy="46" r="3.5" fill="#142B4F"/>
    <circle cx="110" cy="215" r="3.5" fill="#142B4F"/>
    <circle cx="390" cy="215" r="3.5" fill="#142B4F"/>
    <circle cx="175" cy="130" r="3.5" fill="#0D9488"/>
    <circle cx="315" cy="130" r="3.5" fill="#0D9488"/>
    <!-- Parallel arrow ticks -->
    <polyline points="240,126 247,130 240,134" fill="none" stroke="#0D9488" stroke-width="1.8"/>
    <polyline points="240,211 247,215 240,219" fill="none" stroke="#142B4F" stroke-width="1.8"/>
    <!-- Labels -->
    <text x="240" y="38" text-anchor="middle" font-family="sans-serif" font-size="11.5" font-weight="bold" fill="#142B4F">A</text>
    <text x="96" y="222" text-anchor="end" font-family="sans-serif" font-size="11.5" font-weight="bold" fill="#142B4F">B</text>
    <text x="402" y="222" text-anchor="start" font-family="sans-serif" font-size="11.5" font-weight="bold" fill="#142B4F">C</text>
    <text x="163" y="132" text-anchor="end" font-family="sans-serif" font-size="11.5" font-weight="bold" fill="#0D9488">D</text>
    <text x="327" y="132" text-anchor="start" font-family="sans-serif" font-size="11.5" font-weight="bold" fill="#0D9488">E</text>
    <rect x="42" y="232" width="436" height="28" rx="6" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.4"/>
    <text x="260" y="250" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#0F766E">If DE ∥ BC, then  AD / DB = AE / EC   and   △ADE ~ △ABC (AA Similarity)</text>
    """
    return _svg_wrap(520, 270, body), True, 520 / 270


def _circle_tangent_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Tangents to a Circle from an External Point (Theorems 10.1 &amp; 10.2)</text>
    <circle cx="195" cy="140" r="76" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.4"/>
    <circle cx="195" cy="140" r="3.5" fill="#142B4F"/>
    <text x="184" y="144" text-anchor="end" font-family="sans-serif" font-size="11" font-weight="bold" fill="#142B4F">O</text>
    <!-- External point T -->
    <circle cx="405" cy="140" r="3.8" fill="#DC2626"/>
    <text x="415" y="144" font-family="sans-serif" font-size="11" font-weight="bold" fill="#DC2626">T</text>
    <!-- Approximate tangent points P and Q -->
    <circle cx="223" cy="69" r="3.5" fill="#0D9488"/>
    <circle cx="223" cy="211" r="3.5" fill="#0D9488"/>
    <text x="223" y="59" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#0D9488">P</text>
    <text x="223" y="227" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#0D9488">Q</text>
    <!-- Radii and Tangents -->
    <line x1="195" y1="140" x2="223" y2="69" stroke="#142B4F" stroke-width="2"/>
    <line x1="195" y1="140" x2="223" y2="211" stroke="#142B4F" stroke-width="2"/>
    <line x1="195" y1="140" x2="405" y2="140" stroke="#64748B" stroke-width="1.5" stroke-dasharray="4,3"/>
    <line x1="223" y1="69" x2="405" y2="140" stroke="#DC2626" stroke-width="2.3"/>
    <line x1="223" y1="211" x2="405" y2="140" stroke="#DC2626" stroke-width="2.3"/>
    <text x="325" y="92" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#DC2626">TP ⊥ OP (90°)</text>
    <text x="325" y="196" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#DC2626">TQ ⊥ OQ (90°)</text>
    <text x="260" y="254" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#142B4F">Length of tangents drawn from an external point are equal: TP = TQ</text>
    """
    return _svg_wrap(520, 268, body), True, 520 / 268


def _circle_sector_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Sector and Segment of a Circle (Central Angle θ)</text>
    <!-- Left: Sector -->
    <circle cx="145" cy="135" r="72" fill="#F8FAFC" stroke="#142B4F" stroke-width="2"/>
    <path d="M145,135 L217,135 A72,72 0 0,0 181,73 Z" fill="#DBEAFE" stroke="#2563EB" stroke-width="2.2"/>
    <circle cx="145" cy="135" r="3" fill="#142B4F"/>
    <text x="137" y="139" text-anchor="end" font-family="sans-serif" font-size="10" font-weight="bold" fill="#142B4F">O</text>
    <text x="167" y="128" font-family="sans-serif" font-size="10" font-weight="bold" fill="#2563EB">θ</text>
    <text x="180" y="148" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E3A8A">r</text>
    <text x="145" y="228" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E3A8A">Minor Sector Area = (θ/360°) × πr²</text>
    <!-- Right: Segment -->
    <circle cx="375" cy="135" r="72" fill="#F8FAFC" stroke="#142B4F" stroke-width="2"/>
    <path d="M339,73 A72,72 0 0,1 447,135 Z" fill="#CCFBF1" stroke="#0D9488" stroke-width="2"/>
    <line x1="339" y1="73" x2="447" y2="135" stroke="#0D9488" stroke-width="2.2"/>
    <line x1="375" y1="135" x2="339" y2="73" stroke="#64748B" stroke-width="1.4" stroke-dasharray="3,2"/>
    <line x1="375" y1="135" x2="447" y2="135" stroke="#64748B" stroke-width="1.4" stroke-dasharray="3,2"/>
    <circle cx="375" cy="135" r="3" fill="#142B4F"/>
    <text x="375" y="228" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#0F766E">Segment = Sector Area − Triangle OAB</text>
    """
    return _svg_wrap(520, 250, body), True, 520 / 250


def _mensuration_solids_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Surface Areas &amp; Volumes — Standard 3D Solids</text>
    <!-- Cylinder -->
    <ellipse cx="95" cy="68" rx="42" ry="12" fill="#DBEAFE" stroke="#2563EB" stroke-width="2"/>
    <path d="M53,68 L53,168 A42,12 0 0,0 137,168 L137,68" fill="#EFF6FF" stroke="#2563EB" stroke-width="2"/>
    <ellipse cx="95" cy="168" rx="42" ry="12" fill="none" stroke="#2563EB" stroke-width="1.5" stroke-dasharray="3,2"/>
    <line x1="95" y1="68" x2="137" y2="68" stroke="#DC2626" stroke-width="1.8"/>
    <text x="116" y="63" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#DC2626">r</text>
    <text x="95" y="122" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">h</text>
    <text x="95" y="200" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E3A8A">Cylinder</text>
    <text x="95" y="216" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">CSA = 2πrh | V = πr²h</text>

    <!-- Cone -->
    <polygon points="260,56 218,168 302,168" fill="#F0FDFA" stroke="#0D9488" stroke-width="2"/>
    <ellipse cx="260" cy="168" rx="42" ry="11" fill="#CCFBF1" stroke="#0D9488" stroke-width="2"/>
    <line x1="260" y1="56" x2="260" y2="168" stroke="#142B4F" stroke-width="1.5" stroke-dasharray="3,2"/>
    <text x="252" y="124" text-anchor="end" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">h</text>
    <text x="288" y="112" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#DC2626">l</text>
    <text x="260" y="200" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#0F766E">Right Circular Cone</text>
    <text x="260" y="216" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">CSA = πrl | V = ⅓πr²h</text>

    <!-- Hemisphere -->
    <path d="M378,125 A46,46 0 0,0 470,125 Z" fill="#FEF3C7" stroke="#D97706" stroke-width="2"/>
    <ellipse cx="424" cy="125" rx="46" ry="12" fill="#FDE68A" stroke="#D97706" stroke-width="2"/>
    <line x1="424" y1="125" x2="470" y2="125" stroke="#DC2626" stroke-width="1.8"/>
    <text x="447" y="120" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#DC2626">r</text>
    <text x="424" y="200" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#92400E">Hemisphere</text>
    <text x="424" y="216" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">CSA = 2πr² | V = ⅔πr³</text>
    <text x="260" y="246" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#475569">Slant height l = √(r² + h²)  |  Sphere SA = 4πr², V = (4/3)πr³</text>
    """
    return _svg_wrap(520, 260, body), True, 520 / 260


def _factor_tree_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Fundamental Theorem of Arithmetic — Prime Factor Tree (140)</text>
    <circle cx="260" cy="56" r="20" fill="#142B4F"/>
    <text x="260" y="61" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#FFFFFF">140</text>
    <line x1="246" y1="71" x2="185" y2="108" stroke="#64748B" stroke-width="2"/>
    <line x1="274" y1="71" x2="335" y2="108" stroke="#64748B" stroke-width="2"/>
    <circle cx="185" cy="122" r="18" fill="#0D9488"/>
    <text x="185" y="127" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#FFFFFF">2</text>
    <circle cx="335" cy="122" r="18" fill="#EFF6FF" stroke="#2563EB" stroke-width="2"/>
    <text x="335" y="127" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#1E3A8A">70</text>
    <line x1="322" y1="136" x2="275" y2="170" stroke="#64748B" stroke-width="2"/>
    <line x1="348" y1="136" x2="395" y2="170" stroke="#64748B" stroke-width="2"/>
    <circle cx="275" cy="184" r="17" fill="#0D9488"/>
    <text x="275" y="189" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#FFFFFF">2</text>
    <circle cx="395" cy="184" r="17" fill="#EFF6FF" stroke="#2563EB" stroke-width="2"/>
    <text x="395" y="189" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#1E3A8A">35</text>
    <line x1="383" y1="197" x2="345" y2="224" stroke="#64748B" stroke-width="2"/>
    <line x1="407" y1="197" x2="445" y2="224" stroke="#64748B" stroke-width="2"/>
    <circle cx="345" cy="236" r="16" fill="#0D9488"/>
    <text x="345" y="241" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#FFFFFF">5</text>
    <circle cx="445" cy="236" r="16" fill="#0D9488"/>
    <text x="445" y="241" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#FFFFFF">7</text>
    <rect x="24" y="188" width="215" height="58" rx="8" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.5"/>
    <text x="131" y="211" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#0F766E">140 = 2 × 2 × 5 × 7 = 2² × 5 × 7</text>
    <text x="131" y="230" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#1E293B">Unique prime factorisation (ignoring order)</text>
    """
    return _svg_wrap(520, 265, body), True, 520 / 265


def _probability_scale_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Probability Continuum: 0 ≤ P(E) ≤ 1</text>
    <rect x="46" y="74" width="428" height="18" rx="9" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.8"/>
    <circle cx="46" cy="83" r="6" fill="#DC2626"/>
    <circle cx="260" cy="83" r="6" fill="#D97706"/>
    <circle cx="474" cy="83" r="6" fill="#0D9488"/>
    <text x="46" y="112" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#DC2626">P(E) = 0</text>
    <text x="46" y="127" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#1E293B">Impossible Event</text>
    <text x="260" y="112" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#B45309">P(E) = 0.5 (50%)</text>
    <text x="260" y="127" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#1E293B">Equally Likely (e.g. Coin Toss)</text>
    <text x="474" y="112" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#0F766E">P(E) = 1</text>
    <text x="474" y="127" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#1E293B">Sure / Certain Event</text>
    <rect x="70" y="148" width="380" height="36" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.4"/>
    <text x="260" y="170" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#142B4F">Complementary Events: P(E) + P(not E) = 1</text>
    """
    return _svg_wrap(520, 200, body), True, 520 / 200


def _coordinate_distance_png() -> tuple[bytes, bool, float]:
    fig, ax = plt.subplots(figsize=(6.2, 3.6))
    x1, y1 = 1.0, 2.0
    x2, y2 = 5.0, 5.0
    ax.plot([x1, x2], [y1, y2], color="#2563EB", linewidth=2.5, label="Distance PQ = √((x₂−x₁)² + (y₂−y₁)²)")
    ax.plot([x1, x2], [y1, y1], color="#0D9488", linestyle="--", linewidth=1.8)
    ax.plot([x2, x2], [y1, y2], color="#DC2626", linestyle="--", linewidth=1.8)
    ax.scatter([x1, x2], [y1, y2], color="#142B4F", s=55, zorder=5)
    ax.annotate("P(x₁, y₁)", (x1, y1), xytext=(-14, -15), textcoords="offset points", fontweight="bold", color="#142B4F")
    ax.annotate("Q(x₂, y₂)", (x2, y2), xytext=(6, 6), textcoords="offset points", fontweight="bold", color="#142B4F")
    ax.annotate("R(x₂, y₁)", (x2, y1), xytext=(6, -12), textcoords="offset points", color="#475569")
    ax.text((x1 + x2) / 2, y1 - 0.45, "x₂ − x₁", ha="center", color="#0F766E", fontweight="bold")
    ax.text(x2 + 0.18, (y1 + y2) / 2, "y₂ − y₁", va="center", color="#DC2626", fontweight="bold")
    ax.set_xlim(0, 7)
    ax.set_ylim(0, 6.5)
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.set_xlabel("x-axis")
    ax.set_ylabel("y-axis")
    ax.set_title("Coordinate Geometry: Distance Formula via Pythagoras Theorem", fontweight="bold", color="#142B4F")
    ax.legend(loc="upper left", fontsize=8.5)
    fig.tight_layout()
    png, ratio = _fig_to_png_bytes(fig)
    return png, False, ratio


def _linear_system_png() -> tuple[bytes, bool, float]:
    fig, axes = plt.subplots(1, 3, figsize=(8.2, 2.9))
    x = np.linspace(-2, 4, 100)

    # 1. Intersecting
    axes[0].plot(x, x + 1, color="#2563EB", lw=2)
    axes[0].plot(x, -x + 3, color="#DC2626", lw=2)
    axes[0].scatter([1], [2], color="#142B4F", s=45, zorder=5)
    axes[0].set_title("Intersecting Lines\na₁/a₂ ≠ b₁/b₂\n(Unique Solution)", fontsize=9, fontweight="bold", color="#142B4F")

    # 2. Parallel
    axes[1].plot(x, x + 0.5, color="#2563EB", lw=2)
    axes[1].plot(x, x + 2.2, color="#DC2626", lw=2)
    axes[1].set_title("Parallel Lines\na₁/a₂ = b₁/b₂ ≠ c₁/c₂\n(No Solution)", fontsize=9, fontweight="bold", color="#DC2626")

    # 3. Coincident
    axes[2].plot(x, 0.8 * x + 1, color="#0D9488", lw=4, alpha=0.6)
    axes[2].plot(x, 0.8 * x + 1, color="#142B4F", lw=1.5, linestyle="--")
    axes[2].set_title("Coincident Lines\na₁/a₂ = b₁/b₂ = c₁/c₂\n(Infinitely Many)", fontsize=9, fontweight="bold", color="#0F766E")

    for ax in axes:
        ax.grid(True, linestyle=":", alpha=0.5)
        ax.axhline(0, color="#94A3B8", lw=0.8)
        ax.axvline(0, color="#94A3B8", lw=0.8)
        ax.set_xticks([])
        ax.set_yticks([])

    fig.tight_layout()
    png, ratio = _fig_to_png_bytes(fig)
    return png, False, ratio


def _ap_progression_png() -> tuple[bytes, bool, float]:
    fig, ax = plt.subplots(figsize=(6.2, 3.2))
    n = np.arange(1, 7)
    a, d = 3, 4
    an = a + (n - 1) * d
    ax.bar(n, an, width=0.52, color="#DBEAFE", edgecolor="#2563EB", linewidth=1.6)
    ax.plot(n, an, color="#DC2626", marker="o", linewidth=2, label="aₙ = a + (n − 1)d")
    for xi, yi in zip(n, an):
        ax.text(xi, yi + 0.8, f"a{xi}={yi}", ha="center", fontsize=8.5, fontweight="bold", color="#142B4F")
    ax.set_ylim(0, max(an) + 5)
    ax.set_xticks(n)
    ax.set_xlabel("Term Position (n)")
    ax.set_ylabel("Term Value (aₙ)")
    ax.set_title("Arithmetic Progression: Constant Common Difference (d = +4)", fontweight="bold", color="#142B4F")
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    fig.tight_layout()
    png, ratio = _fig_to_png_bytes(fig)
    return png, False, ratio


def _statistics_histogram_png() -> tuple[bytes, bool, float]:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.8, 3.3))
    midpoints = [5, 15, 25, 35, 45]
    freqs = [4, 7, 12, 8, 5]
    ax1.bar(midpoints, freqs, width=10, color="#DBEAFE", edgecolor="#142B4F", linewidth=1.4)
    ax1.bar([25], [12], width=10, color="#99F6E4", edgecolor="#0D9488", linewidth=1.8, label="Modal Class (20–30)")
    ax1.set_xticks([0, 10, 20, 30, 40, 50])
    ax1.set_xlabel("Class Interval")
    ax1.set_ylabel("Frequency (fᵢ)")
    ax1.set_title("Grouped Frequency Histogram", fontsize=10, fontweight="bold", color="#142B4F")
    ax1.legend(fontsize=8)
    ax1.grid(axis="y", linestyle=":", alpha=0.5)

    upper_limits = [10, 20, 30, 40, 50]
    cum_freq = np.cumsum(freqs)
    ax2.plot(upper_limits, cum_freq, marker="o", color="#2563EB", linewidth=2.2, label="Less-than Ogive")
    ax2.axhline(cum_freq[-1] / 2, color="#DC2626", linestyle="--", linewidth=1.3, label="N/2 (Median Marker)")
    ax2.set_xlabel("Upper Class Limit")
    ax2.set_ylabel("Cumulative Frequency (cf)")
    ax2.set_title("Cumulative Frequency Ogive", fontsize=10, fontweight="bold", color="#142B4F")
    ax2.legend(fontsize=8)
    ax2.grid(True, linestyle=":", alpha=0.5)

    fig.tight_layout()
    png, ratio = _fig_to_png_bytes(fig)
    return png, False, ratio


# ---------------------------------------------------------------------------
# Science diagrams (Chemistry, Physics, Biology)
# ---------------------------------------------------------------------------

def _electrolysis_water_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Electrolysis of Water: 2H₂O(l) → 2H₂(g) + O₂(g)</text>
    <!-- Plastic mug / vessel -->
    <rect x="135" y="62" width="250" height="135" rx="8" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.2"/>
    <line x1="135" y1="88" x2="385" y2="88" stroke="#0D9488" stroke-width="1.5" stroke-dasharray="4,2"/>
    <text x="260" y="81" text-anchor="middle" font-family="sans-serif" font-size="8.5" font-weight="bold" fill="#0F766E">Water + few drops of dil. H₂SO₄</text>
    <!-- Test tubes -->
    <rect x="176" y="42" width="38" height="106" rx="8" fill="#FFFFFF" stroke="#142B4F" stroke-width="1.8"/>
    <rect x="178" y="44" width="34" height="44" rx="6" fill="#FEF3C7"/>
    <text x="195" y="68" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#92400E">H₂ (2V)</text>
    <rect x="306" y="42" width="38" height="106" rx="8" fill="#FFFFFF" stroke="#142B4F" stroke-width="1.8"/>
    <rect x="308" y="44" width="34" height="22" rx="6" fill="#FEE2E2"/>
    <text x="325" y="59" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#991B1B">O₂ (1V)</text>
    <!-- Carbon Electrodes -->
    <rect x="189" y="114" width="12" height="72" fill="#334155" rx="2"/>
    <rect x="319" y="114" width="12" height="72" fill="#334155" rx="2"/>
    <!-- Battery -->
    <line x1="195" y1="197" x2="195" y2="226" stroke="#142B4F" stroke-width="2"/>
    <line x1="325" y1="197" x2="325" y2="226" stroke="#142B4F" stroke-width="2"/>
    <line x1="195" y1="226" x2="325" y2="226" stroke="#142B4F" stroke-width="2"/>
    <rect x="234" y="214" width="52" height="24" rx="4" fill="#F1F5F9" stroke="#142B4F" stroke-width="1.8"/>
    <text x="260" y="230" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">6V Battery</text>
    <text x="115" y="135" text-anchor="end" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E3A8A">Cathode (−)</text>
    <text x="115" y="149" text-anchor="end" font-family="sans-serif" font-size="8.5" fill="#1E293B">Double H₂ gas</text>
    <text x="405" y="135" text-anchor="start" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#DC2626">Anode (+)</text>
    <text x="405" y="149" text-anchor="start" font-family="sans-serif" font-size="8.5" fill="#1E293B">O₂ gas (1 part)</text>
    <text x="260" y="256" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#0F766E">Volume ratio H₂ : O₂ = 2 : 1 (matches water formula H₂O)</text>
    """
    return _svg_wrap(520, 268, body), True, 520 / 268


def _ph_scale_svg() -> tuple[bytes, bool, float]:
    colors = [
        "#DC2626", "#EA580C", "#F97316", "#F59E0B", "#EAB308",
        "#A3E635", "#4ADE80", "#10B981", "#2DD4BF", "#06B6D4",
        "#0EA5E9", "#3B82F6", "#6366F1", "#7C3AED", "#6D28D9",
    ]
    bars = []
    start_x = 32
    bw = 30
    for i, col in enumerate(colors):
        x = start_x + i * bw
        bars.append(f'<rect x="{x}" y="72" width="{bw}" height="34" fill="{col}" stroke="#FFFFFF" stroke-width="1"/>')
        bars.append(f'<text x="{x + bw/2}" y="94" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#FFFFFF">{i}</text>')
    body = f"""
    <text x="260" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">The pH Scale (0 to 14) — Acidic, Neutral &amp; Basic Nature</text>
    <text x="120" y="54" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#DC2626">← Increasing Acidic (More H⁺)</text>
    <text x="257" y="54" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#0F766E">Neutral</text>
    <text x="394" y="54" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#4338CA">Increasing Basic (More OH⁻) →</text>
    {''.join(bars)}
    <text x="64" y="132" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">Gastric Juice (~1.2)</text>
    <text x="108" y="148" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">Lemon (~2.2)</text>
    <text x="257" y="132" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#0F766E">Pure Water (7.0)</text>
    <text x="352" y="148" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">Milk of Magnesia (~10)</text>
    <text x="456" y="132" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">NaOH (~14)</text>
    """
    return _svg_wrap(520, 172, body), True, 520 / 172


def _reactivity_series_svg() -> tuple[bytes, bool, float]:
    metals = [
        ("K", "Potassium", "Most Reactive", "#FEE2E2", "#DC2626"),
        ("Na", "Sodium", "Reacts vigorously with cold water", "#FEE2E2", "#DC2626"),
        ("Ca, Mg, Al", "Calcium, Magnesium, Aluminium", "Extracted by electrolysis", "#FEF3C7", "#D97706"),
        ("Zn, Fe, Pb", "Zinc, Iron, Lead", "Reduced using Carbon / Coke", "#EFF6FF", "#2563EB"),
        ("[H]", "Hydrogen (Reference)", "Metals above H displace H₂ from acids", "#F1F5F9", "#475569"),
        ("Cu, Hg, Ag, Au", "Copper, Silver, Gold", "Least Reactive (Native / Roasting)", "#F0FDFA", "#0D9488"),
    ]
    rows = []
    y = 42
    for sym, name, note, bg, border in metals:
        rows.append(
            f'<rect x="34" y="{y}" width="452" height="30" rx="6" fill="{bg}" stroke="{border}" stroke-width="1.4"/>'
            f'<text x="48" y="{y+19}" font-family="sans-serif" font-size="10" font-weight="bold" fill="#142B4F">{sym} ({name})</text>'
            f'<text x="474" y="{y+19}" text-anchor="end" font-family="sans-serif" font-size="8.8" fill="#1E293B">{note}</text>'
        )
        y += 35
    body = (
        '<text x="260" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Reactivity Series of Metals (Decreasing Activity ↓)</text>'
        + "".join(rows)
    )
    return _svg_wrap(520, 260, body), True, 520 / 260


def _soap_micelle_svg() -> tuple[bytes, bool, float]:
    tails = []
    for deg in range(0, 360, 30):
        rad = np.deg2rad(deg)
        x1 = 260 + 28 * np.cos(rad)
        y1 = 135 + 28 * np.sin(rad)
        x2 = 260 + 68 * np.cos(rad)
        y2 = 135 + 68 * np.sin(rad)
        tails.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#142B4F" stroke-width="2.2"/>')
        tails.append(f'<circle cx="{x2:.1f}" cy="{y2:.1f}" r="6" fill="#2563EB" stroke="#1E3A8A" stroke-width="1.2"/>')
    body = f"""
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Cleansing Action of Soap: Micelle Formation</text>
    {''.join(tails)}
    <circle cx="260" cy="135" r="27" fill="#FDE68A" stroke="#D97706" stroke-width="2"/>
    <text x="260" y="133" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#92400E">Oil / Dirt</text>
    <text x="260" y="146" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#92400E">Droplet</text>
    <text x="115" y="88" text-anchor="end" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E3A8A">Hydrophilic Head (Na⁺)</text>
    <text x="115" y="102" text-anchor="end" font-family="sans-serif" font-size="8.5" fill="#475569">Dissolves in water</text>
    <text x="405" y="88" text-anchor="start" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">Hydrophobic Tail</text>
    <text x="405" y="102" text-anchor="start" font-family="sans-serif" font-size="8.5" fill="#475569">Attaches to grease/oil</text>
    <text x="260" y="242" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#0F766E">Agitation lifts the oil-trapped micelle emulsion off the fabric into water</text>
    """
    return _svg_wrap(520, 258, body), True, 520 / 258


def _human_eye_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Human Eye — Structure &amp; Image Formation on Retina</text>
    <circle cx="265" cy="135" r="76" fill="#F8FAFC" stroke="#142B4F" stroke-width="2.4"/>
    <path d="M192,102 Q170,135 192,168" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.5"/>
    <ellipse cx="218" cy="135" rx="10" ry="28" fill="#DBEAFE" stroke="#2563EB" stroke-width="2"/>
    <line x1="204" y1="88" x2="204" y2="112" stroke="#0D9488" stroke-width="4"/>
    <line x1="204" y1="158" x2="204" y2="182" stroke="#0D9488" stroke-width="4"/>
    <path d="M335,120 L375,120 M335,150 L375,150" stroke="#D97706" stroke-width="4"/>
    <path d="M326,80 A72,72 0 0,1 326,190" fill="none" stroke="#DC2626" stroke-width="3"/>
    <!-- Labels -->
    <text x="155" y="108" text-anchor="end" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#2563EB">Cornea</text>
    <text x="155" y="135" text-anchor="end" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#0F766E">Iris &amp; Pupil</text>
    <text x="155" y="162" text-anchor="end" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E3A8A">Crystalline Lens</text>
    <text x="384" y="138" text-anchor="start" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#B45309">Optic Nerve</text>
    <text x="348" y="80" text-anchor="start" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#DC2626">Retina (Real, Inverted Image)</text>
    <text x="260" y="242" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#475569">Near point = 25 cm | Far point = ∞ | Accommodation controlled by Ciliary Muscles</text>
    """
    return _svg_wrap(520, 258, body), True, 520 / 258


def _magnetic_field_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Magnetic Field Lines Around a Bar Magnet</text>
    <rect x="175" y="114" width="85" height="36" fill="#DC2626" stroke="#142B4F" stroke-width="1.8"/>
    <rect x="260" y="114" width="85" height="36" fill="#2563EB" stroke="#142B4F" stroke-width="1.8"/>
    <text x="217" y="137" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#FFFFFF">N</text>
    <text x="302" y="137" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#FFFFFF">S</text>
    <path d="M195,114 C195,52 325,52 325,114" fill="none" stroke="#0D9488" stroke-width="2"/>
    <path d="M195,150 C195,212 325,212 325,150" fill="none" stroke="#0D9488" stroke-width="2"/>
    <path d="M182,114 C135,34 385,34 338,114" fill="none" stroke="#0D9488" stroke-width="1.6"/>
    <path d="M182,150 C135,230 385,230 338,150" fill="none" stroke="#0D9488" stroke-width="1.6"/>
    <polygon points="264,67 256,63 256,71" fill="#0D9488"/>
    <polygon points="264,197 256,193 256,201" fill="#0D9488"/>
    <text x="260" y="246" text-anchor="middle" font-family="sans-serif" font-size="9.3" font-weight="bold" fill="#142B4F">External direction: N → S | Internal: S → N | Field lines NEVER intersect</text>
    """
    return _svg_wrap(520, 260, body), True, 520 / 260


def _neuron_reflex_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Neuron Structure &amp; Nerve Impulse Pathway</text>
    <!-- Cell body -->
    <circle cx="120" cy="118" r="32" fill="#EFF6FF" stroke="#2563EB" stroke-width="2.2"/>
    <circle cx="120" cy="118" r="10" fill="#142B4F"/>
    <line x1="90" y1="102" x2="64" y2="86" stroke="#2563EB" stroke-width="2"/>
    <line x1="88" y1="118" x2="58" y2="118" stroke="#2563EB" stroke-width="2"/>
    <line x1="90" y1="134" x2="64" y2="150" stroke="#2563EB" stroke-width="2"/>
    <!-- Axon -->
    <line x1="152" y1="118" x2="380" y2="118" stroke="#0D9488" stroke-width="4"/>
    <rect x="178" y="106" width="44" height="24" rx="8" fill="#CCFBF1" stroke="#0D9488" stroke-width="1.6"/>
    <rect x="240" y="106" width="44" height="24" rx="8" fill="#CCFBF1" stroke="#0D9488" stroke-width="1.6"/>
    <rect x="302" y="106" width="44" height="24" rx="8" fill="#CCFBF1" stroke="#0D9488" stroke-width="1.6"/>
    <!-- Nerve ending -->
    <line x1="380" y1="118" x2="424" y2="96" stroke="#DC2626" stroke-width="2"/>
    <line x1="380" y1="118" x2="430" y2="118" stroke="#DC2626" stroke-width="2"/>
    <line x1="380" y1="118" x2="424" y2="140" stroke="#DC2626" stroke-width="2"/>
    <text x="54" y="76" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E3A8A">Dendrites</text>
    <text x="120" y="168" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">Cell Body (Cyton)</text>
    <text x="262" y="92" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#0F766E">Axon (Myelin Sheath)</text>
    <text x="434" y="122" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#DC2626">Nerve Ending</text>
    <rect x="36" y="192" width="448" height="34" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.4"/>
    <text x="260" y="213" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#142B4F">Reflex Arc: Receptor → Sensory Neuron → Spinal Cord → Motor Neuron → Effector</text>
    """
    return _svg_wrap(520, 240, body), True, 520 / 240


def _flower_anatomy_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Longitudinal Section of a Bisexual Flower</text>
    <path d="M165,175 Q140,85 205,72 Q225,115 225,175 Z" fill="#FCE7F3" stroke="#DB2777" stroke-width="2"/>
    <path d="M355,175 Q380,85 315,72 Q295,115 295,175 Z" fill="#FCE7F3" stroke="#DB2777" stroke-width="2"/>
    <!-- Carpel / Pistil -->
    <ellipse cx="260" cy="166" rx="28" ry="34" fill="#DCFCE7" stroke="#16A34A" stroke-width="2.2"/>
    <rect x="253" y="78" width="14" height="58" fill="#DCFCE7" stroke="#16A34A" stroke-width="2"/>
    <ellipse cx="260" cy="74" rx="16" ry="8" fill="#86EFAC" stroke="#16A34A" stroke-width="2"/>
    <circle cx="260" cy="168" r="10" fill="#BBF7D0" stroke="#15803D" stroke-width="1.6"/>
    <!-- Stamens -->
    <line x1="215" y1="168" x2="215" y2="95" stroke="#D97706" stroke-width="2.2"/>
    <ellipse cx="215" cy="92" rx="10" ry="6" fill="#FDE68A" stroke="#D97706" stroke-width="1.8"/>
    <line x1="305" y1="168" x2="305" y2="95" stroke="#D97706" stroke-width="2.2"/>
    <ellipse cx="305" cy="92" rx="10" ry="6" fill="#FDE68A" stroke="#D97706" stroke-width="1.8"/>
    <text x="115" y="96" text-anchor="end" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#B45309">Stamen (Anther + Filament)</text>
    <text x="115" y="145" text-anchor="end" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#BE185D">Petals (Corolla)</text>
    <text x="390" y="78" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#15803D">Stigma → Style → Ovary</text>
    <text x="390" y="94" font-family="sans-serif" font-size="8.8" fill="#1E293B">(Female Carpel / Pistil)</text>
    <text x="390" y="168" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#15803D">Ovule (forms Seed)</text>
    <text x="260" y="230" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#142B4F">After fertilisation: Ovary develops into Fruit; Ovule develops into Seed</text>
    """
    return _svg_wrap(520, 245, body), True, 520 / 245


def _mendel_cross_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Mendel's Monohybrid Cross (F₁ Selfing → F₂ 3:1 Ratio)</text>
    <rect x="44" y="48" width="176" height="168" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.6"/>
    <text x="132" y="70" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#142B4F">Parental → F₁ Generation</text>
    <text x="132" y="96" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#2563EB">Tall (TT)  ×  Dwarf (tt)</text>
    <text x="132" y="122" text-anchor="middle" font-family="sans-serif" font-size="10" fill="#1E293B">↓ Gametes: T and t</text>
    <rect x="74" y="138" width="116" height="32" rx="6" fill="#DBEAFE" stroke="#2563EB" stroke-width="1.5"/>
    <text x="132" y="159" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#1E3A8A">F₁: All Tt (Tall)</text>
    <text x="132" y="196" text-anchor="middle" font-family="sans-serif" font-size="8.8" fill="#475569">T is dominant over t</text>

    <!-- Punnett square F2 -->
    <text x="366" y="64" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#0F766E">F₂ Punnett Square (Tt × Tt)</text>
    <text x="345" y="86" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#142B4F">T</text>
    <text x="415" y="86" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#142B4F">t</text>
    <text x="292" y="120" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#142B4F">T</text>
    <text x="292" y="168" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#142B4F">t</text>
    <rect x="310" y="94" width="70" height="48" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.5"/>
    <text x="345" y="122" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#1E3A8A">TT (Tall)</text>
    <rect x="380" y="94" width="70" height="48" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.5"/>
    <text x="415" y="122" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#1E3A8A">Tt (Tall)</text>
    <rect x="310" y="142" width="70" height="48" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.5"/>
    <text x="345" y="170" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#1E3A8A">Tt (Tall)</text>
    <rect x="380" y="142" width="70" height="48" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.5"/>
    <text x="415" y="170" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#991B1B">tt (Dwarf)</text>
    <text x="366" y="214" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">Phenotypic 3:1  |  Genotypic 1:2:1</text>
    """
    return _svg_wrap(520, 235, body), True, 520 / 235


def _energy_pyramid_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Trophic Levels &amp; Lindeman's 10% Energy Flow Law</text>
    <polygon points="260,44 214,88 306,88" fill="#FEE2E2" stroke="#DC2626" stroke-width="1.8"/>
    <text x="260" y="78" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#991B1B">T4: 10 J</text>
    <polygon points="214,88 306,88 346,130 174,130" fill="#FEF3C7" stroke="#D97706" stroke-width="1.8"/>
    <text x="260" y="114" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#92400E">T3: Secondary Consumers (100 J)</text>
    <polygon points="174,130 346,130 386,174 134,174" fill="#DBEAFE" stroke="#2563EB" stroke-width="1.8"/>
    <text x="260" y="157" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E3A8A">T2: Primary Consumers / Herbivores (1,000 J)</text>
    <polygon points="134,174 386,174 426,218 94,218" fill="#CCFBF1" stroke="#0D9488" stroke-width="2"/>
    <text x="260" y="201" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#0F766E">T1: Producers / Green Plants (10,000 J)</text>
    <text x="260" y="244" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#475569">Only ~10% of energy transfers to the next trophic level; flow is unidirectional</text>
    """
    return _svg_wrap(520, 258, body), True, 520 / 258


# ---------------------------------------------------------------------------
# Social Science diagrams (SST)
# ---------------------------------------------------------------------------

def _soil_profile_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Soil Profile Horizons &amp; Major Indian Soils (NCERT Class 10)</text>
    <rect x="26" y="46" width="224" height="44" fill="#FEF3C7" stroke="#B45309" stroke-width="1.6"/>
    <text x="138" y="65" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#78350F">Horizon A: Topsoil (Humus)</text>
    <text x="138" y="80" text-anchor="middle" font-family="sans-serif" font-size="8.2" fill="#451A03">Rich in organic matter, supports plant roots</text>
    <rect x="26" y="90" width="224" height="44" fill="#FDE68A" stroke="#B45309" stroke-width="1.6"/>
    <text x="138" y="109" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#78350F">Horizon B: Subsoil</text>
    <text x="138" y="124" text-anchor="middle" font-family="sans-serif" font-size="8.2" fill="#451A03">Weathered rocks, sand, silt, and clay</text>
    <rect x="26" y="134" width="224" height="44" fill="#E2E8F0" stroke="#475569" stroke-width="1.6"/>
    <text x="138" y="153" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E293B">Horizon C: Substratum</text>
    <text x="138" y="168" text-anchor="middle" font-family="sans-serif" font-size="8.2" fill="#334155">Weathered parent rock material</text>
    <rect x="26" y="178" width="224" height="44" fill="#CBD5E1" stroke="#334155" stroke-width="1.6"/>
    <text x="138" y="204" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#0F172A">Unweathered Parent Bedrock</text>

    <rect x="268" y="46" width="226" height="176" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.5"/>
    <text x="381" y="68" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#142B4F">Major Soils of India</text>
    <text x="282" y="92" font-family="sans-serif" font-size="8.8" fill="#1E293B">• Alluvial: Northern Plains (Fertile)</text>
    <text x="282" y="114" font-family="sans-serif" font-size="8.8" fill="#1E293B">• Black (Regur): Deccan (Cotton)</text>
    <text x="282" y="136" font-family="sans-serif" font-size="8.8" fill="#1E293B">• Red &amp; Yellow: Eastern/South Deccan</text>
    <text x="282" y="158" font-family="sans-serif" font-size="8.8" fill="#1E293B">• Laterite: Heavy rain leaching areas</text>
    <text x="282" y="180" font-family="sans-serif" font-size="8.8" fill="#1E293B">• Arid: Western Rajasthan (Sandy)</text>
    <text x="282" y="202" font-family="sans-serif" font-size="8.8" fill="#1E293B">• Forest: Hilly &amp; mountainous regions</text>
    """
    return _svg_wrap(520, 240, body), True, 520 / 240


def _rainwater_harvesting_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Rooftop Rainwater Harvesting System</text>
    <polygon points="75,92 175,52 275,92" fill="#FEE2E2" stroke="#DC2626" stroke-width="2"/>
    <rect x="92" y="92" width="166" height="90" fill="#F8FAFC" stroke="#142B4F" stroke-width="2"/>
    <text x="175" y="135" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#142B4F">House Catchment Roof</text>
    <polyline points="275,92 315,92 315,180 355,180" fill="none" stroke="#2563EB" stroke-width="4"/>
    <rect x="295" y="128" width="40" height="24" rx="4" fill="#FEF3C7" stroke="#D97706" stroke-width="1.6"/>
    <text x="315" y="144" text-anchor="middle" font-family="sans-serif" font-size="8.5" font-weight="bold" fill="#92400E">Filter</text>
    <rect x="355" y="148" width="122" height="64" rx="6" fill="#DBEAFE" stroke="#2563EB" stroke-width="2"/>
    <text x="416" y="177" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E3A8A">Storage Tank /</text>
    <text x="416" y="192" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#1E3A8A">Recharge Pit</text>
    <text x="260" y="238" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#0F766E">Conserves surface runoff, recharges groundwater, and prevents urban water scarcity</text>
    """
    return _svg_wrap(520, 252, body), True, 520 / 252


def _power_sharing_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Forms of Power Sharing in Modern Democracies</text>
    <!-- Horizontal -->
    <rect x="24" y="44" width="472" height="84" rx="8" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.8"/>
    <text x="260" y="64" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#1E3A8A">Horizontal Distribution (Checks &amp; Balances)</text>
    <rect x="44" y="76" width="128" height="36" rx="6" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.4"/>
    <text x="108" y="98" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">Legislature</text>
    <rect x="196" y="76" width="128" height="36" rx="6" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.4"/>
    <text x="260" y="98" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">Executive</text>
    <rect x="348" y="76" width="128" height="36" rx="6" fill="#FFFFFF" stroke="#2563EB" stroke-width="1.4"/>
    <text x="412" y="98" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">Judiciary</text>

    <!-- Vertical -->
    <rect x="24" y="142" width="472" height="104" rx="8" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.8"/>
    <text x="260" y="162" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#0F766E">Vertical Division of Power (Federalism)</text>
    <rect x="150" y="172" width="220" height="20" rx="5" fill="#142B4F"/>
    <text x="260" y="186" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#FFFFFF">Union / Central Government</text>
    <rect x="115" y="196" width="290" height="20" rx="5" fill="#0D9488"/>
    <text x="260" y="210" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#FFFFFF">State Governments</text>
    <rect x="80" y="220" width="360" height="20" rx="5" fill="#2563EB"/>
    <text x="260" y="234" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#FFFFFF">Local Governments (Panchayats &amp; Municipalities)</text>
    """
    return _svg_wrap(520, 260, body), True, 520 / 260


def _development_indicators_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Pillars of Development &amp; Human Development Index (HDI)</text>
    <rect x="30" y="52" width="142" height="132" rx="10" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.8"/>
    <text x="101" y="78" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#1E3A8A">1. Income</text>
    <text x="101" y="104" text-anchor="middle" font-family="sans-serif" font-size="8.8" fill="#1E293B">Per Capita Income</text>
    <text x="101" y="122" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#475569">(Total Income ÷</text>
    <text x="101" y="136" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#475569">Total Population)</text>
    <text x="101" y="166" text-anchor="middle" font-family="sans-serif" font-size="8.4" font-weight="bold" fill="#2563EB">World Bank Criterion</text>

    <rect x="189" y="52" width="142" height="132" rx="10" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.8"/>
    <text x="260" y="78" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#0F766E">2. Health</text>
    <text x="260" y="104" text-anchor="middle" font-family="sans-serif" font-size="8.8" fill="#1E293B">Life Expectancy</text>
    <text x="260" y="122" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#475569">Infant Mortality Rate</text>
    <text x="260" y="136" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#475569">&amp; Public Healthcare</text>
    <text x="260" y="166" text-anchor="middle" font-family="sans-serif" font-size="8.4" font-weight="bold" fill="#0D9488">UNDP HDI Pillar</text>

    <rect x="348" y="52" width="142" height="132" rx="10" fill="#FEF3C7" stroke="#D97706" stroke-width="1.8"/>
    <text x="419" y="78" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#92400E">3. Education</text>
    <text x="419" y="104" text-anchor="middle" font-family="sans-serif" font-size="8.8" fill="#1E293B">Literacy Rate &amp;</text>
    <text x="419" y="122" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#475569">Net Attendance Ratio</text>
    <text x="419" y="136" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#475569">&amp; Mean Schooling</text>
    <text x="419" y="166" text-anchor="middle" font-family="sans-serif" font-size="8.4" font-weight="bold" fill="#B45309">UNDP HDI Pillar</text>

    <text x="260" y="214" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#142B4F">Sustainable Development: Meeting present needs without compromising future generations</text>
    """
    return _svg_wrap(520, 230, body), True, 520 / 230


def _economic_sectors_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Three Sectors of the Indian Economy &amp; Interdependence</text>
    <rect x="24" y="56" width="138" height="118" rx="10" fill="#DCFCE7" stroke="#16A34A" stroke-width="2"/>
    <text x="93" y="80" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#15803D">Primary Sector</text>
    <text x="93" y="100" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">Natural Resources</text>
    <text x="93" y="118" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#334155">Agriculture, Dairy,</text>
    <text x="93" y="132" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#334155">Fishing, Forestry,</text>
    <text x="93" y="146" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#334155">Mining</text>

    <line x1="164" y1="115" x2="188" y2="115" stroke="#142B4F" stroke-width="2.2"/>
    <polygon points="192,115 184,111 184,119" fill="#142B4F"/>

    <rect x="192" y="56" width="138" height="118" rx="10" fill="#EFF6FF" stroke="#2563EB" stroke-width="2"/>
    <text x="261" y="80" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#1E3A8A">Secondary Sector</text>
    <text x="261" y="100" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">Industrial / Mfg.</text>
    <text x="261" y="118" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#334155">Cotton Textiles,</text>
    <text x="261" y="132" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#334155">Sugar Mills, Steel,</text>
    <text x="261" y="146" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#334155">Construction</text>

    <line x1="332" y1="115" x2="356" y2="115" stroke="#142B4F" stroke-width="2.2"/>
    <polygon points="360,115 352,111 352,119" fill="#142B4F"/>

    <rect x="360" y="56" width="138" height="118" rx="10" fill="#FEF3C7" stroke="#D97706" stroke-width="2"/>
    <text x="429" y="80" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#92400E">Tertiary Sector</text>
    <text x="429" y="100" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">Service Sector</text>
    <text x="429" y="118" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#334155">Transport, Banking,</text>
    <text x="429" y="132" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#334155">Communication, IT,</text>
    <text x="429" y="146" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#334155">Trade &amp; Healthcare</text>

    <text x="260" y="208" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#142B4F">GDP = Sum of final goods &amp; services produced across all three sectors in a year</text>
    """
    return _svg_wrap(520, 226, body), True, 520 / 226


def _credit_flow_svg() -> tuple[bytes, bool, float]:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Loan Activities of Banks (Money &amp; Credit Mediation)</text>
    <rect x="26" y="68" width="124" height="86" rx="8" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.8"/>
    <text x="88" y="98" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#1E3A8A">Depositors</text>
    <text x="88" y="118" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">Deposit surplus cash</text>
    <text x="88" y="133" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#0F766E">Earn lower interest</text>

    <rect x="198" y="68" width="124" height="86" rx="8" fill="#142B4F"/>
    <text x="260" y="102" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#FFFFFF">Commercial</text>
    <text x="260" y="118" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#FFFFFF">Banks</text>
    <text x="260" y="138" text-anchor="middle" font-family="sans-serif" font-size="8.2" fill="#93C5FD">(Supervised by RBI)</text>

    <rect x="370" y="68" width="124" height="86" rx="8" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.8"/>
    <text x="432" y="98" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#0F766E">Borrowers</text>
    <text x="432" y="118" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#1E293B">Take loans + collateral</text>
    <text x="432" y="133" text-anchor="middle" font-family="sans-serif" font-size="8.5" fill="#DC2626">Pay higher interest</text>

    <line x1="150" y1="111" x2="194" y2="111" stroke="#2563EB" stroke-width="2.2"/>
    <line x1="322" y1="111" x2="366" y2="111" stroke="#0D9488" stroke-width="2.2"/>
    <text x="260" y="192" text-anchor="middle" font-family="sans-serif" font-size="9.2" font-weight="bold" fill="#142B4F">Bank's main income = Interest charged from borrowers − Interest paid to depositors</text>
    """
    return _svg_wrap(520, 212, body), True, 520 / 212


_PROCEDURAL_BUILDERS: dict[str, tuple[str, Callable[[], tuple[bytes, bool, float]]]] = {
    "bpt_triangle": ("Basic Proportionality Theorem (Thales Theorem)", _bpt_triangle_svg),
    "circle_tangent": ("Tangents to a Circle from an External Point", _circle_tangent_svg),
    "circle_sector": ("Sector and Segment of a Circle", _circle_sector_svg),
    "mensuration_solids": ("Surface Areas & Volumes of 3D Solids", _mensuration_solids_svg),
    "factor_tree": ("Prime Factorisation Tree (Fundamental Theorem)", _factor_tree_svg),
    "probability_scale": ("Probability Scale from 0 to 1", _probability_scale_svg),
    "coordinate_distance": ("Coordinate Geometry Distance Formula", _coordinate_distance_png),
    "linear_system": ("Graphical Solutions of Linear Equations", _linear_system_png),
    "ap_progression": ("Arithmetic Progression Linear Growth", _ap_progression_png),
    "statistics_histogram": ("Grouped Frequency Histogram & Ogive", _statistics_histogram_png),
    "electrolysis_water": ("Electrolysis of Water Apparatus", _electrolysis_water_svg),
    "ph_scale": ("pH Scale (0 to 14)", _ph_scale_svg),
    "reactivity_series": ("Reactivity Series of Metals", _reactivity_series_svg),
    "soap_micelle": ("Soap Micelle Formation", _soap_micelle_svg),
    "human_eye": ("Human Eye Anatomy", _human_eye_svg),
    "magnetic_field": ("Magnetic Field Lines of a Bar Magnet", _magnetic_field_svg),
    "neuron_reflex": ("Neuron Structure & Reflex Arc", _neuron_reflex_svg),
    "flower_anatomy": ("Longitudinal Section of a Bisexual Flower", _flower_anatomy_svg),
    "mendel_cross": ("Mendel's Monohybrid Cross", _mendel_cross_svg),
    "energy_pyramid": ("Trophic Levels & 10% Energy Flow Law", _energy_pyramid_svg),
    "soil_profile": ("Soil Profile Horizons & Major Indian Soils", _soil_profile_svg),
    "rainwater_harvesting": ("Rooftop Rainwater Harvesting System", _rainwater_harvesting_svg),
    "power_sharing": ("Horizontal & Vertical Forms of Power Sharing", _power_sharing_svg),
    "development_indicators": ("Pillars of Development & HDI", _development_indicators_svg),
    "economic_sectors": ("Primary, Secondary & Tertiary Economic Sectors", _economic_sectors_svg),
    "credit_flow": ("Banking Credit Mediation (Depositors to Borrowers)", _credit_flow_svg),
}


def generate_procedural_diagram(
    diagram_key: str,
    *,
    title: str = "",
    labels: Sequence[str] = (),
) -> tuple[bytes, bool, float, str] | None:
    """Generate an original SVG or high-DPI Matplotlib PNG diagram for fallback use.

    Returns (data_bytes, is_svg, aspect_ratio, default_caption) or None.
    """
    norm_key = re.sub(r"[^a-z0-9]+", "_", (diagram_key or "").lower()).strip("_")
    for k, (cap, builder) in _PROCEDURAL_BUILDERS.items():
        if k in norm_key or norm_key == k:
            data, is_svg, ratio = builder()
            return data, is_svg, ratio, cap

    if labels:
        items = [html.escape(str(x).strip())[:34] for x in labels if str(x).strip()][:5]
        if items:
            n = len(items)
            box_w = 135
            gap = 22
            total_w = max(520, n * box_w + (n - 1) * gap + 40)
            start_x = (total_w - (n * box_w + (n - 1) * gap)) / 2
            parts = [
                f'<text x="{total_w/2}" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">{html.escape(title or "Concept Diagram")}</text>'
            ]
            for i, lbl in enumerate(items):
                bx = start_x + i * (box_w + gap)
                parts.append(
                    f'<rect x="{bx}" y="52" width="{box_w}" height="52" rx="8" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.8"/>'
                )
                parts.append(
                    f'<text x="{bx + box_w/2}" y="82" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#142B4F">{lbl}</text>'
                )
                if i < n - 1:
                    ax1 = bx + box_w + 3
                    ax2 = bx + box_w + gap - 4
                    parts.append(f'<line x1="{ax1}" y1="78" x2="{ax2}" y2="78" stroke="#0D9488" stroke-width="2.2"/>')
            svg = _svg_wrap(int(total_w), 130, "".join(parts))
            return svg, True, total_w / 130.0, title or "Concept Diagram"

    return None
