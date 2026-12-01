"""Vector SVG and raster diagram renderer with strict aspect-ratio preservation for Class 10 PDFs."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import html
import io
import re
from typing import Sequence

from PIL import Image


@dataclass(frozen=True)
class RenderedDiagram:
    """Normalized vector SVG or raster image ready for aspect-ratio-safe PDF embedding."""

    data: bytes
    is_svg: bool
    aspect_ratio: float  # width / height
    caption: str = ""


def decode_raster_image(
    *,
    raw_bytes: bytes | None = None,
    data_uri: str = "",
) -> RenderedDiagram | None:
    """Validate and measure raster image bytes or base64 data URI without distortion."""
    img_bytes = raw_bytes
    if not img_bytes and data_uri:
        m = re.match(r"^data:image/(?:png|jpeg|jpg|webp|svg\+xml);base64,(.+)$", data_uri.strip(), re.IGNORECASE | re.DOTALL)
        if m:
            decoded = base64.b64decode(m.group(1))
            if "svg+xml" in data_uri[:40].lower():
                w, h = _svg_viewbox_size(decoded.decode("utf-8", errors="ignore"))
                return RenderedDiagram(decoded, True, (w / h) if h else 1.6)
            img_bytes = decoded

    if not img_bytes:
        return None

    try:
        with Image.open(io.BytesIO(img_bytes)) as img:
            w, h = img.size
            if w <= 0 or h <= 0:
                return None
            # Convert RGBA/P PNGs or WebP cleanly so fpdf2 always embeds reliably
            if img.format not in {"PNG", "JPEG"} or img.mode not in {"RGB", "RGBA", "L"}:
                out = io.BytesIO()
                rgb = img.convert("RGB")
                rgb.save(out, format="PNG")
                img_bytes = out.getvalue()
            return RenderedDiagram(data=img_bytes, is_svg=False, aspect_ratio=w / h)
    except Exception:
        return None


def _svg_viewbox_size(svg_text: str) -> tuple[float, float]:
    m = re.search(r'viewBox="0\s+0\s+([0-9.]+)\s+([0-9.]+)"', svg_text)
    if m:
        return float(m.group(1)), float(m.group(2))
    return 520.0, 280.0


def _svg_wrap(width: int, height: int, body: str) -> bytes:
    normalized_body = body.replace('font-family="sans-serif"', 'font-family="DejaVuMath"')
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}">'
        '<rect x="0" y="0" width="100%" height="100%" fill="#FFFFFF" rx="8"/>'
        f"{normalized_body}</svg>"
    )
    return svg.encode("utf-8")


def _human_heart_svg() -> bytes:
    body = """
    <text x="260" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Human Heart — Double Circulation Schematic</text>
    <!-- Vessels top -->
    <path d="M195,70 L195,42 L155,42" fill="none" stroke="#DC2626" stroke-width="8" stroke-linecap="round"/>
    <path d="M235,70 L235,44 L295,44" fill="none" stroke="#2563EB" stroke-width="7" stroke-linecap="round"/>
    <path d="M165,92 L130,92" fill="none" stroke="#2563EB" stroke-width="7" stroke-linecap="round"/>
    <path d="M355,92 L390,92" fill="none" stroke="#DC2626" stroke-width="7" stroke-linecap="round"/>
    <!-- Chambers -->
    <rect x="165" y="72" width="90" height="68" rx="14" fill="#DBEAFE" stroke="#2563EB" stroke-width="2.2"/>
    <rect x="265" y="72" width="90" height="68" rx="14" fill="#FEE2E2" stroke="#DC2626" stroke-width="2.2"/>
    <rect x="165" y="144" width="90" height="86" rx="16" fill="#BFDBFE" stroke="#1D4ED8" stroke-width="2.4"/>
    <rect x="265" y="144" width="90" height="86" rx="16" fill="#FECACA" stroke="#B91C1C" stroke-width="2.8"/>
    <!-- Septum -->
    <rect x="255" y="74" width="10" height="154" rx="4" fill="#64748B"/>
    <!-- Chamber labels -->
    <text x="210" y="103" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#1E3A8A">Right Atrium</text>
    <text x="210" y="118" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#1E40AF">(Deoxygenated)</text>
    <text x="310" y="103" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#991B1B">Left Atrium</text>
    <text x="310" y="118" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#991B1B">(Oxygenated)</text>
    <text x="210" y="185" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#1E3A8A">Right Ventricle</text>
    <text x="210" y="201" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#1E40AF">Pumps to Lungs</text>
    <text x="310" y="185" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#991B1B">Left Ventricle</text>
    <text x="310" y="201" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#991B1B">Thickest Wall</text>
    <!-- Callouts -->
    <text x="122" y="96" text-anchor="end" font-family="sans-serif" font-size="10" font-weight="bold" fill="#1E293B">Vena Cava</text>
    <text x="148" y="45" text-anchor="end" font-family="sans-serif" font-size="10" font-weight="bold" fill="#DC2626">Aorta (to Body)</text>
    <text x="302" y="47" text-anchor="start" font-family="sans-serif" font-size="10" font-weight="bold" fill="#2563EB">Pulmonary Artery</text>
    <text x="396" y="96" text-anchor="start" font-family="sans-serif" font-size="10" font-weight="bold" fill="#DC2626">Pulmonary Vein</text>
    <text x="260" y="252" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#475569">Septum (prevents mixing of O₂ &amp; CO₂-rich blood)</text>
    """
    return _svg_wrap(520, 270, body)


def _photosynthesis_svg() -> bytes:
    body = """
    <text x="260" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Photosynthesis in Chloroplast (Autotrophic Nutrition)</text>
    <!-- Chloroplast -->
    <ellipse cx="260" cy="145" rx="145" ry="72" fill="#ECFDF5" stroke="#0D9488" stroke-width="3"/>
    <ellipse cx="260" cy="145" rx="132" ry="60" fill="#D1FAE5" stroke="#0F766E" stroke-width="1.5" stroke-dasharray="5,3"/>
    <text x="260" y="135" text-anchor="middle" font-family="sans-serif" font-size="12" font-weight="bold" fill="#142B4F">Chlorophyll in Chloroplast</text>
    <text x="260" y="155" text-anchor="middle" font-family="sans-serif" font-size="10.5" fill="#0F766E">Light Energy -&gt; Chemical Energy</text>
    <text x="260" y="173" text-anchor="middle" font-family="sans-serif" font-size="10" fill="#1E293B">6CO₂ + 6H₂O -&gt; C₆H₁₂O₆ + 6O₂</text>
    <!-- Inputs -->
    <rect x="20" y="88" width="95" height="34" rx="6" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.5"/>
    <text x="67" y="109" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#1E3A8A">6CO₂ (Stomata)</text>
    <line x1="115" y1="105" x2="145" y2="120" stroke="#2563EB" stroke-width="2"/>
    <rect x="20" y="165" width="95" height="34" rx="6" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.5"/>
    <text x="67" y="186" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#1E3A8A">6H₂O (Xylem)</text>
    <line x1="115" y1="182" x2="145" y2="168" stroke="#2563EB" stroke-width="2"/>
    <rect x="205" y="38" width="110" height="26" rx="6" fill="#FEF3C7" stroke="#D97706" stroke-width="1.5"/>
    <text x="260" y="55" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#92400E">Sunlight Energy</text>
    <line x1="260" y1="64" x2="260" y2="82" stroke="#D97706" stroke-width="2"/>
    <!-- Outputs -->
    <rect x="405" y="88" width="100" height="34" rx="6" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.5"/>
    <text x="455" y="109" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#0F766E">Glucose C₆H₁₂O₆</text>
    <line x1="375" y1="120" x2="405" y2="105" stroke="#0D9488" stroke-width="2"/>
    <rect x="405" y="165" width="100" height="34" rx="6" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.5"/>
    <text x="455" y="186" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#0F766E">6O₂ Released</text>
    <line x1="375" y1="168" x2="405" y2="182" stroke="#0D9488" stroke-width="2"/>
    <text x="260" y="246" text-anchor="middle" font-family="sans-serif" font-size="9.8" fill="#64748B">Steps: (1) Light absorption by chlorophyll  (2) Splitting of H₂O  (3) Reduction of CO₂ to carbohydrates</text>
    """
    return _svg_wrap(520, 265, body)


def _ohms_law_circuit_svg() -> bytes:
    body = """
    <text x="260" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Ohm's Law Verification Circuit (V = IR)</text>
    <!-- Main Loop -->
    <rect x="110" y="65" width="300" height="145" fill="none" stroke="#142B4F" stroke-width="2.2"/>
    <!-- Resistor top -->
    <rect x="205" y="53" width="110" height="24" rx="4" fill="#EFF6FF" stroke="#2563EB" stroke-width="2"/>
    <text x="260" y="69" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#142B4F">Resistor (R)</text>
    <!-- Voltmeter parallel -->
    <polyline points="175,65 175,115 345,115 345,65" fill="none" stroke="#0D9488" stroke-width="1.8"/>
    <circle cx="260" cy="115" r="16" fill="#FFFFFF" stroke="#0D9488" stroke-width="2"/>
    <text x="260" y="119" text-anchor="middle" font-family="sans-serif" font-size="12" font-weight="bold" fill="#0D9488">V</text>
    <text x="260" y="142" text-anchor="middle" font-family="sans-serif" font-size="9.5" fill="#0F766E">Voltmeter (Parallel)</text>
    <!-- Ammeter right -->
    <circle cx="410" cy="138" r="16" fill="#FFFFFF" stroke="#2563EB" stroke-width="2"/>
    <text x="410" y="142" text-anchor="middle" font-family="sans-serif" font-size="12" font-weight="bold" fill="#2563EB">A</text>
    <text x="434" y="142" text-anchor="start" font-family="sans-serif" font-size="9.5" fill="#1E293B">Ammeter (Series)</text>
    <!-- Battery bottom -->
    <rect x="215" y="196" width="90" height="28" rx="4" fill="#F1F5F9" stroke="#142B4F" stroke-width="1.8"/>
    <text x="260" y="214" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#142B4F">Battery (V)</text>
    <text x="155" y="55" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#DC2626">I -&gt;</text>
    <text x="260" y="250" text-anchor="middle" font-family="sans-serif" font-size="10" fill="#64748B">At constant temperature, V is directly proportional to I (V = I × R; SI unit of R is Ω)</text>
    """
    return _svg_wrap(520, 265, body)


def _concave_mirror_svg() -> bytes:
    body = """
    <text x="260" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Concave Mirror Ray Diagram (Object Beyond C)</text>
    <!-- Principal Axis -->
    <line x1="40" y1="150" x2="470" y2="150" stroke="#64748B" stroke-width="1.5" stroke-dasharray="4,3"/>
    <!-- Concave Mirror -->
    <path d="M405,60 Q435,150 405,240" fill="none" stroke="#142B4F" stroke-width="3.5"/>
    <circle cx="420" cy="150" r="3.5" fill="#142B4F"/>
    <text x="428" y="165" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#142B4F">P</text>
    <circle cx="330" cy="150" r="3.5" fill="#2563EB"/>
    <text x="326" y="166" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#2563EB">F</text>
    <circle cx="240" cy="150" r="3.5" fill="#2563EB"/>
    <text x="236" y="166" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#2563EB">C</text>
    <!-- Object AB -->
    <line x1="145" y1="150" x2="145" y2="90" stroke="#0D9488" stroke-width="3"/>
    <polygon points="145,84 140,94 150,94" fill="#0D9488"/>
    <text x="140" y="82" font-family="sans-serif" font-size="10" font-weight="bold" fill="#0D9488">B (Object)</text>
    <text x="140" y="165" font-family="sans-serif" font-size="10" font-weight="bold" fill="#0D9488">A</text>
    <!-- Rays -->
    <line x1="145" y1="90" x2="412" y2="90" stroke="#2563EB" stroke-width="1.8"/>
    <line x1="412" y1="90" x2="262" y2="210" stroke="#2563EB" stroke-width="1.8"/>
    <line x1="145" y1="90" x2="420" y2="150" stroke="#DC2626" stroke-width="1.5"/>
    <line x1="420" y1="150" x2="262" y2="188" stroke="#DC2626" stroke-width="1.5"/>
    <!-- Real Inverted Image A'B' between C and F -->
    <line x1="286" y1="150" x2="286" y2="190" stroke="#DC2626" stroke-width="2.8"/>
    <polygon points="286,195 281,185 291,185" fill="#DC2626"/>
    <text x="286" y="210" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#DC2626">Image A'B' (Real, Inverted, Diminished)</text>
    """
    return _svg_wrap(520, 260, body)


def _right_triangle_svg() -> bytes:
    body = """
    <text x="260" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Trigonometric Ratios in Right-Angled Triangle ABC</text>
    <polygon points="120,210 340,210 340,75" fill="#EFF6FF" stroke="#142B4F" stroke-width="2.5"/>
    <rect x="324" y="194" width="16" height="16" fill="none" stroke="#142B4F" stroke-width="1.5"/>
    <path d="M162,210 A42,42 0 0,0 155,188" fill="none" stroke="#2563EB" stroke-width="2"/>
    <text x="172" y="201" font-family="sans-serif" font-size="12" font-weight="bold" fill="#2563EB">θ</text>
    <text x="108" y="218" font-family="sans-serif" font-size="11" font-weight="bold" fill="#142B4F">A</text>
    <text x="348" y="218" font-family="sans-serif" font-size="11" font-weight="bold" fill="#142B4F">B (90°)</text>
    <text x="346" y="74" font-family="sans-serif" font-size="11" font-weight="bold" fill="#142B4F">C</text>
    <text x="230" y="232" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#0D9488">Base / Adjacent (AB)</text>
    <text x="352" y="145" font-family="sans-serif" font-size="11" font-weight="bold" fill="#DC2626">Perpendicular (BC)</text>
    <text x="210" y="128" text-anchor="middle" transform="rotate(-31 210 128)" font-family="sans-serif" font-size="11" font-weight="bold" fill="#2563EB">Hypotenuse (AC)</text>
    <text x="260" y="256" text-anchor="middle" font-family="sans-serif" font-size="10" fill="#1E293B">sin θ = P/H  |  cos θ = B/H  |  tan θ = P/B  |  sin²θ + cos²θ = 1</text>
    """
    return _svg_wrap(520, 270, body)


def _quadratic_parabola_svg() -> bytes:
    body = """
    <text x="260" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Nature of Roots of ax² + bx + c = 0 (Discriminant D = b² - 4ac)</text>
    <!-- Panel 1: D > 0 -->
    <line x1="35" y1="165" x2="165" y2="165" stroke="#64748B" stroke-width="1.5"/>
    <path d="M50,75 Q100,225 150,75" fill="none" stroke="#2563EB" stroke-width="2.5"/>
    <circle cx="71" cy="165" r="4" fill="#DC2626"/>
    <circle cx="129" cy="165" r="4" fill="#DC2626"/>
    <text x="100" y="218" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#142B4F">D &gt; 0</text>
    <text x="100" y="234" text-anchor="middle" font-family="sans-serif" font-size="9.5" fill="#1E293B">2 Distinct Real Roots</text>
    <!-- Panel 2: D = 0 -->
    <line x1="195" y1="165" x2="325" y2="165" stroke="#64748B" stroke-width="1.5"/>
    <path d="M210,75 Q260,255 310,75" fill="none" stroke="#0D9488" stroke-width="2.5"/>
    <circle cx="260" cy="165" r="4.5" fill="#DC2626"/>
    <text x="260" y="218" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#142B4F">D = 0</text>
    <text x="260" y="234" text-anchor="middle" font-family="sans-serif" font-size="9.5" fill="#1E293B">2 Equal Real Roots</text>
    <!-- Panel 3: D < 0 -->
    <line x1="355" y1="165" x2="485" y2="165" stroke="#64748B" stroke-width="1.5"/>
    <path d="M370,65 Q420,195 470,65" fill="none" stroke="#DC2626" stroke-width="2.5"/>
    <text x="420" y="218" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#142B4F">D &lt; 0</text>
    <text x="420" y="234" text-anchor="middle" font-family="sans-serif" font-size="9.5" fill="#1E293B">No Real Roots</text>
    """
    return _svg_wrap(520, 250, body)


def _concept_flow_svg(title: str, labels: Sequence[str]) -> bytes:
    items = [html.escape(str(x).strip())[:36] for x in labels if str(x).strip()][:5]
    if not items:
        items = ["Input Concept", "Core Principle", "Board Application"]
    n = len(items)
    box_w = 135
    gap = 22
    total_w = max(520, n * box_w + (n - 1) * gap + 40)
    start_x = (total_w - (n * box_w + (n - 1) * gap)) / 2
    parts = [
        f'<text x="{total_w/2}" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">{html.escape(title or "Concept Flow")}</text>'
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
    return _svg_wrap(int(total_w), 130, "".join(parts))


_BUILTIN_DIAGRAMS = {
    "human_heart": ("Human Heart — Double Circulation", _human_heart_svg, 520 / 270),
    "heart": ("Human Heart — Double Circulation", _human_heart_svg, 520 / 270),
    "photosynthesis": ("Photosynthesis Process in Chloroplast", _photosynthesis_svg, 520 / 265),
    "chloroplast": ("Photosynthesis Process in Chloroplast", _photosynthesis_svg, 520 / 265),
    "ohms_law": ("Electric Circuit for Ohm's Law", _ohms_law_circuit_svg, 520 / 265),
    "circuit": ("Electric Circuit for Ohm's Law", _ohms_law_circuit_svg, 520 / 265),
    "concave_mirror": ("Concave Mirror Ray Diagram", _concave_mirror_svg, 520 / 260),
    "ray_diagram": ("Concave Mirror Ray Diagram", _concave_mirror_svg, 520 / 260),
    "right_triangle": ("Right-Angled Triangle & Trig Ratios", _right_triangle_svg, 520 / 270),
    "trigonometry": ("Right-Angled Triangle & Trig Ratios", _right_triangle_svg, 520 / 270),
    "parabola": ("Discriminant & Nature of Quadratic Roots", _quadratic_parabola_svg, 520 / 250),
    "quadratic": ("Discriminant & Nature of Quadratic Roots", _quadratic_parabola_svg, 520 / 250),
}


def render_diagram(
    *,
    diagram_key: str = "",
    title: str = "",
    caption: str = "",
    labels: Sequence[str] = (),
    image_data_uri: str = "",
    image_bytes: bytes | None = None,
) -> RenderedDiagram | None:
    """Resolve either a raster/SVG image payload or a built-in CBSE vector schematic diagram."""
    if image_bytes or image_data_uri:
        raster = decode_raster_image(raw_bytes=image_bytes, data_uri=image_data_uri)
        if raster:
            return RenderedDiagram(
                data=raster.data,
                is_svg=raster.is_svg,
                aspect_ratio=raster.aspect_ratio,
                caption=caption or title,
            )

    norm_key = re.sub(r"[^a-z0-9]+", "_", (diagram_key or title).lower()).strip("_")
    for k, (default_cap, builder, ratio) in _BUILTIN_DIAGRAMS.items():
        if k in norm_key:
            return RenderedDiagram(
                data=builder(),
                is_svg=True,
                aspect_ratio=ratio,
                caption=caption or default_cap,
            )

    if labels:
        svg_bytes = _concept_flow_svg(title or "Concept Diagram", labels)
        w, h = _svg_viewbox_size(svg_bytes.decode("utf-8"))
        return RenderedDiagram(
            data=svg_bytes,
            is_svg=True,
            aspect_ratio=(w / h) if h else 3.5,
            caption=caption or title,
        )
    return None
