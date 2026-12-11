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


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")


def _svg_wrap(width: int, height: int, body: str) -> bytes:
    def _pick_font(match: re.Match[str]) -> str:
        tag = match.group(0)
        font_name = "NotoDeva" if _DEVANAGARI_RE.search(tag) else ("NotoSans" if _DEVANAGARI_RE.search(body) else "DejaVuMath")
        return tag.replace('font-family="sans-serif"', f'font-family="{font_name}"')

    normalized_body = re.sub(r"<text\b[^>]*>.*?</text>", _pick_font, body, flags=re.DOTALL)
    normalized_body = normalized_body.replace('font-family="sans-serif"', 'font-family="DejaVuMath"')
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
    <!-- Vessels top & sides -->
    <path d="M192,72 L192,42 L152,42" fill="none" stroke="#DC2626" stroke-width="7.5" stroke-linecap="round"/>
    <polygon points="146,42 156,37 156,47" fill="#DC2626"/>
    <path d="M236,72 L236,44 L300,44" fill="none" stroke="#2563EB" stroke-width="6.5" stroke-linecap="round"/>
    <polygon points="306,44 296,39 296,49" fill="#2563EB"/>
    <path d="M116,96 L152,96" fill="none" stroke="#2563EB" stroke-width="6.5" stroke-linecap="round"/>
    <polygon points="154,96 144,91 144,101" fill="#2563EB"/>
    <path d="M404,96 L368,96" fill="none" stroke="#DC2626" stroke-width="6.5" stroke-linecap="round"/>
    <polygon points="366,96 376,91 376,101" fill="#DC2626"/>
    <!-- Chambers (102 px wide each with generous inner text padding) -->
    <rect x="152" y="72" width="102" height="68" rx="14" fill="#DBEAFE" stroke="#2563EB" stroke-width="2.2"/>
    <rect x="266" y="72" width="102" height="68" rx="14" fill="#FEE2E2" stroke="#DC2626" stroke-width="2.2"/>
    <rect x="152" y="146" width="102" height="86" rx="16" fill="#BFDBFE" stroke="#1D4ED8" stroke-width="2.4"/>
    <rect x="266" y="146" width="102" height="86" rx="16" fill="#FECACA" stroke="#B91C1C" stroke-width="3.0"/>
    <!-- Valve flow indicators between atria and ventricles -->
    <polygon points="203,149 198,139 208,139" fill="#1D4ED8"/>
    <polygon points="317,149 312,139 322,139" fill="#B91C1C"/>
    <!-- Septum -->
    <rect x="255" y="74" width="10" height="156" rx="4" fill="#64748B"/>
    <!-- Chamber labels -->
    <text x="203" y="102" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#1E3A8A">Right Atrium</text>
    <text x="203" y="117" text-anchor="middle" font-family="sans-serif" font-size="8.8" fill="#1E40AF">(Deoxygenated)</text>
    <text x="317" y="102" text-anchor="middle" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#991B1B">Left Atrium</text>
    <text x="317" y="117" text-anchor="middle" font-family="sans-serif" font-size="8.8" fill="#991B1B">(Oxygenated)</text>
    <text x="203" y="185" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#1E3A8A">Right Ventricle</text>
    <text x="203" y="201" text-anchor="middle" font-family="sans-serif" font-size="8.8" fill="#1E40AF">Pumps to Lungs</text>
    <text x="317" y="185" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#991B1B">Left Ventricle</text>
    <text x="317" y="201" text-anchor="middle" font-family="sans-serif" font-size="8.8" fill="#991B1B">Thickest Wall</text>
    <!-- Callouts -->
    <text x="110" y="99" text-anchor="end" font-family="sans-serif" font-size="9.8" font-weight="bold" fill="#1E293B">Vena Cava (Body)</text>
    <text x="140" y="45" text-anchor="end" font-family="sans-serif" font-size="9.8" font-weight="bold" fill="#DC2626">Aorta (to Body)</text>
    <text x="312" y="47" text-anchor="start" font-family="sans-serif" font-size="9.8" font-weight="bold" fill="#2563EB">Pulmonary Artery (Lungs)</text>
    <text x="410" y="99" text-anchor="start" font-family="sans-serif" font-size="9.8" font-weight="bold" fill="#DC2626">Pulmonary Vein</text>
    <text x="260" y="254" text-anchor="middle" font-family="sans-serif" font-size="9.8" font-weight="bold" fill="#475569">Muscular Septum prevents mixing of O₂-rich and CO₂-rich blood</text>
    """
    return _svg_wrap(520, 270, body)


def _photosynthesis_svg() -> bytes:
    body = """
    <text x="260" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Photosynthesis in Chloroplast (Autotrophic Nutrition)</text>
    <!-- Chloroplast -->
    <ellipse cx="260" cy="145" rx="142" ry="70" fill="#ECFDF5" stroke="#0D9488" stroke-width="3"/>
    <ellipse cx="260" cy="145" rx="129" ry="58" fill="#D1FAE5" stroke="#0F766E" stroke-width="1.5" stroke-dasharray="5,3"/>
    <text x="260" y="133" text-anchor="middle" font-family="sans-serif" font-size="12" font-weight="bold" fill="#142B4F">Chlorophyll in Chloroplast</text>
    <text x="260" y="153" text-anchor="middle" font-family="sans-serif" font-size="10.2" fill="#0F766E">Light Energy → Chemical Energy</text>
    <text x="260" y="172" text-anchor="middle" font-family="sans-serif" font-size="9.8" font-weight="bold" fill="#1E293B">6CO₂ + 12H₂O → C₆H₁₂O₆ + 6O₂ + 6H₂O</text>
    <!-- Inputs -->
    <rect x="16" y="88" width="98" height="34" rx="6" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.5"/>
    <text x="65" y="109" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#1E3A8A">6CO₂ (Stomata)</text>
    <line x1="114" y1="105" x2="144" y2="120" stroke="#2563EB" stroke-width="2"/>
    <polygon points="146,121 137,121 141,114" fill="#2563EB"/>
    <rect x="16" y="165" width="98" height="34" rx="6" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.5"/>
    <text x="65" y="186" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#1E3A8A">H₂O (Xylem)</text>
    <line x1="114" y1="182" x2="144" y2="168" stroke="#2563EB" stroke-width="2"/>
    <polygon points="146,167 141,174 137,167" fill="#2563EB"/>
    <rect x="200" y="38" width="120" height="26" rx="6" fill="#FEF3C7" stroke="#D97706" stroke-width="1.5"/>
    <text x="260" y="55" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#92400E">Sunlight Energy</text>
    <line x1="260" y1="64" x2="260" y2="82" stroke="#D97706" stroke-width="2"/>
    <polygon points="260,86 256,78 264,78" fill="#D97706"/>
    <!-- Outputs -->
    <rect x="404" y="88" width="102" height="34" rx="6" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.5"/>
    <text x="455" y="109" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#0F766E">Glucose C₆H₁₂O₆</text>
    <line x1="376" y1="120" x2="402" y2="105" stroke="#0D9488" stroke-width="2"/>
    <polygon points="404,104 395,104 399,111" fill="#0D9488"/>
    <rect x="404" y="165" width="102" height="34" rx="6" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.5"/>
    <text x="455" y="186" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#0F766E">6O₂ Released</text>
    <line x1="376" y1="168" x2="402" y2="182" stroke="#0D9488" stroke-width="2"/>
    <polygon points="404,183 399,176 395,183" fill="#0D9488"/>
    <text x="260" y="246" text-anchor="middle" font-family="sans-serif" font-size="9.5" fill="#64748B">Steps: (1) Light absorption by chlorophyll  (2) Splitting of H₂O  (3) Reduction of CO₂ to carbohydrates</text>
    """
    return _svg_wrap(520, 265, body)


def _digestive_system_svg() -> bytes:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Human Digestive System — Alimentary Canal &amp; Key Enzymes</text>
    <!-- Pathway nodes (generous widths so no label crosses box border) -->
    <rect x="16" y="45" width="154" height="44" rx="8" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.8"/>
    <text x="93" y="64" text-anchor="middle" font-family="sans-serif" font-size="9.4" font-weight="bold" fill="#1E3A8A">1. Mouth (Buccal Cavity)</text>
    <text x="93" y="79" text-anchor="middle" font-family="sans-serif" font-size="7.8" fill="#1E293B">Salivary Amylase: Starch → Sugar</text>

    <line x1="170" y1="67" x2="190" y2="67" stroke="#0D9488" stroke-width="2"/>
    <polygon points="194,67 186,63 186,71" fill="#0D9488"/>

    <rect x="194" y="45" width="124" height="44" rx="8" fill="#F8FAFC" stroke="#64748B" stroke-width="1.6"/>
    <text x="256" y="64" text-anchor="middle" font-family="sans-serif" font-size="9.4" font-weight="bold" fill="#142B4F">2. Oesophagus</text>
    <text x="256" y="79" text-anchor="middle" font-family="sans-serif" font-size="7.8" fill="#475569">Peristaltic movement</text>

    <line x1="318" y1="67" x2="338" y2="67" stroke="#0D9488" stroke-width="2"/>
    <polygon points="342,67 334,63 334,71" fill="#0D9488"/>

    <rect x="342" y="45" width="162" height="44" rx="8" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.8"/>
    <text x="423" y="64" text-anchor="middle" font-family="sans-serif" font-size="9.4" font-weight="bold" fill="#991B1B">3. Stomach (Gastric Juice)</text>
    <text x="423" y="79" text-anchor="middle" font-family="sans-serif" font-size="7.8" fill="#1E293B">HCl + Pepsin (Proteins) + Mucus</text>

    <!-- Arrow down to Small Intestine -->
    <line x1="423" y1="89" x2="423" y2="122" stroke="#0D9488" stroke-width="2"/>
    <polygon points="423,126 419,118 427,118" fill="#0D9488"/>

    <!-- Associated Glands -->
    <rect x="16" y="124" width="160" height="52" rx="8" fill="#FEF3C7" stroke="#D97706" stroke-width="1.6"/>
    <text x="96" y="143" text-anchor="middle" font-family="sans-serif" font-size="9.4" font-weight="bold" fill="#92400E">Liver &amp; Gall Bladder</text>
    <text x="96" y="158" text-anchor="middle" font-family="sans-serif" font-size="8.0" fill="#1E293B">Bile Juice: Alkaline medium +</text>
    <text x="96" y="170" text-anchor="middle" font-family="sans-serif" font-size="8.0" fill="#1E293B">Emulsification of fats</text>

    <rect x="16" y="188" width="160" height="52" rx="8" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.6"/>
    <text x="96" y="207" text-anchor="middle" font-family="sans-serif" font-size="9.4" font-weight="bold" fill="#0F766E">Pancreas</text>
    <text x="96" y="222" text-anchor="middle" font-family="sans-serif" font-size="8.0" fill="#1E293B">Trypsin (Proteins) &amp;</text>
    <text x="96" y="234" text-anchor="middle" font-family="sans-serif" font-size="8.0" fill="#1E293B">Lipase (Emulsified Fats)</text>

    <line x1="176" y1="150" x2="206" y2="150" stroke="#D97706" stroke-width="1.8"/>
    <polygon points="210,150 202,146 202,154" fill="#D97706"/>
    <line x1="176" y1="214" x2="206" y2="188" stroke="#0D9488" stroke-width="1.8"/>
    <polygon points="210,185 201,187 206,193" fill="#0D9488"/>

    <!-- Small Intestine (292 px wide, wrapped neatly so zero border overflow) -->
    <rect x="212" y="126" width="292" height="72" rx="10" fill="#EFF6FF" stroke="#1D4ED8" stroke-width="2"/>
    <text x="358" y="144" text-anchor="middle" font-family="sans-serif" font-size="9.6" font-weight="bold" fill="#1E3A8A">4. Small Intestine (Complete Digestion &amp; Absorption)</text>
    <text x="358" y="160" text-anchor="middle" font-family="sans-serif" font-size="8.0" fill="#1E293B">Carbohydrates → Glucose  |  Proteins → Amino Acids</text>
    <text x="358" y="173" text-anchor="middle" font-family="sans-serif" font-size="8.0" fill="#1E293B">Emulsified Fats → Fatty Acids + Glycerol</text>
    <text x="358" y="188" text-anchor="middle" font-family="sans-serif" font-size="8.2" font-weight="bold" fill="#0F766E">Villi increase surface area for absorption into blood</text>

    <line x1="358" y1="198" x2="358" y2="214" stroke="#0D9488" stroke-width="2"/>
    <polygon points="358,218 354,210 362,210" fill="#0D9488"/>

    <rect x="212" y="218" width="292" height="38" rx="8" fill="#F1F5F9" stroke="#475569" stroke-width="1.6"/>
    <text x="358" y="234" text-anchor="middle" font-family="sans-serif" font-size="8.6" font-weight="bold" fill="#142B4F">5. Large Intestine (Water Absorption) → Rectum → Anus</text>
    <text x="358" y="248" text-anchor="middle" font-family="sans-serif" font-size="8.0" fill="#64748B">Unabsorbed solid waste expelled (egestion) via anal sphincter</text>
    """
    return _svg_wrap(520, 266, body)


def _respiratory_system_svg() -> bytes:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Human Respiratory System &amp; Alveolar Gas Exchange</text>
    <!-- Left column: Airway tract (194 px wide so Nasal Passage fits cleanly) -->
    <rect x="18" y="42" width="194" height="32" rx="6" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.6"/>
    <text x="115" y="62" text-anchor="middle" font-family="sans-serif" font-size="9.0" font-weight="bold" fill="#1E3A8A">Nasal Passage (Filtered, Warmed)</text>
    <line x1="115" y1="74" x2="115" y2="88" stroke="#2563EB" stroke-width="1.8"/>

    <rect x="18" y="88" width="194" height="30" rx="6" fill="#F8FAFC" stroke="#64748B" stroke-width="1.5"/>
    <text x="115" y="107" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">Pharynx → Larynx</text>
    <line x1="115" y1="118" x2="115" y2="132" stroke="#2563EB" stroke-width="1.8"/>

    <rect x="18" y="132" width="194" height="36" rx="6" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.8"/>
    <text x="115" y="149" text-anchor="middle" font-family="sans-serif" font-size="9.6" font-weight="bold" fill="#1E3A8A">Trachea (Windpipe)</text>
    <text x="115" y="162" text-anchor="middle" font-family="sans-serif" font-size="8.2" fill="#1E40AF">Rings of cartilage prevent collapse</text>
    <line x1="115" y1="168" x2="115" y2="184" stroke="#2563EB" stroke-width="1.8"/>

    <rect x="18" y="184" width="194" height="32" rx="6" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.6"/>
    <text x="115" y="204" text-anchor="middle" font-family="sans-serif" font-size="9.6" font-weight="bold" fill="#0F766E">Bronchi → Bronchioles</text>

    <path d="M22,236 Q115,220 208,236" fill="none" stroke="#142B4F" stroke-width="2.6"/>
    <text x="115" y="252" text-anchor="middle" font-family="sans-serif" font-size="9.0" font-weight="bold" fill="#475569">Diaphragm (Flattens on inhalation)</text>

    <!-- Connector to Alveolus zoom -->
    <line x1="212" y1="200" x2="256" y2="148" stroke="#0D9488" stroke-width="2" stroke-dasharray="4,3"/>
    <polygon points="260,144 251,147 257,153" fill="#0D9488"/>

    <!-- Right panel: Alveolus Gas Exchange -->
    <rect x="248" y="42" width="254" height="208" rx="10" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.6"/>
    <text x="375" y="61" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#142B4F">Alveolus &amp; Blood Capillary (Gas Exchange)</text>
    <circle cx="375" cy="122" r="48" fill="#FEF2F2" stroke="#DC2626" stroke-width="2.2"/>
    <text x="375" y="109" text-anchor="middle" font-family="sans-serif" font-size="10.0" font-weight="bold" fill="#991B1B">Alveolar Sac</text>
    <text x="375" y="124" text-anchor="middle" font-family="sans-serif" font-size="8.0" fill="#1E293B">Thin moist wall</text>
    <text x="375" y="136" text-anchor="middle" font-family="sans-serif" font-size="8.0" fill="#1E293B">Huge surface area</text>
    <text x="375" y="148" text-anchor="middle" font-family="sans-serif" font-size="8.0" font-weight="bold" fill="#991B1B">(~80 m²)</text>

    <!-- Capillary strip below -->
    <rect x="266" y="192" width="218" height="28" rx="12" fill="#DBEAFE" stroke="#2563EB" stroke-width="2"/>
    <text x="375" y="210" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#1E3A8A">Capillary: RBC Haemoglobin carries O₂</text>

    <!-- O2 down arrow / CO2 up arrow -->
    <line x1="347" y1="168" x2="347" y2="190" stroke="#DC2626" stroke-width="2.2"/>
    <polygon points="347,193 343,185 351,185" fill="#DC2626"/>
    <text x="328" y="182" text-anchor="end" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#DC2626">O₂ in</text>

    <line x1="403" y1="190" x2="403" y2="168" stroke="#2563EB" stroke-width="2.2"/>
    <polygon points="403,165 399,173 407,173" fill="#2563EB"/>
    <text x="420" y="182" text-anchor="start" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#2563EB">CO₂ out</text>

    <text x="375" y="238" text-anchor="middle" font-family="sans-serif" font-size="8.2" fill="#475569">Diffusion by concentration gradient across thin walls</text>
    """
    return _svg_wrap(520, 265, body)


def _excretory_system_svg() -> bytes:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Human Excretory System (Urinary Tract)</text>
    <!-- Central vessels (Aorta & Vena Cava) -->
    <rect x="245" y="45" width="12" height="110" fill="#DC2626" rx="3"/>
    <rect x="263" y="45" width="12" height="110" fill="#2563EB" rx="3"/>
    <!-- Renal vessels -->
    <line x1="245" y1="90" x2="188" y2="90" stroke="#DC2626" stroke-width="4.5"/>
    <line x1="275" y1="96" x2="332" y2="96" stroke="#2563EB" stroke-width="4.5"/>
    <!-- Left & Right Kidneys -->
    <ellipse cx="164" cy="94" rx="28" ry="38" fill="#FEE2E2" stroke="#B91C1C" stroke-width="2.4"/>
    <text x="164" y="92" text-anchor="middle" font-family="sans-serif" font-size="9.8" font-weight="bold" fill="#991B1B">Right</text>
    <text x="164" y="105" text-anchor="middle" font-family="sans-serif" font-size="9.8" font-weight="bold" fill="#991B1B">Kidney</text>

    <ellipse cx="356" cy="86" rx="28" ry="38" fill="#FEE2E2" stroke="#B91C1C" stroke-width="2.4"/>
    <text x="356" y="84" text-anchor="middle" font-family="sans-serif" font-size="9.8" font-weight="bold" fill="#991B1B">Left</text>
    <text x="356" y="97" text-anchor="middle" font-family="sans-serif" font-size="9.8" font-weight="bold" fill="#991B1B">Kidney</text>

    <!-- Ureters -->
    <path d="M180,124 Q205,165 232,193" fill="none" stroke="#D97706" stroke-width="3.5"/>
    <path d="M340,116 Q315,165 288,193" fill="none" stroke="#D97706" stroke-width="3.5"/>

    <!-- Urinary Bladder & Urethra (wider rx=54 so text sits well inside) -->
    <ellipse cx="260" cy="205" rx="54" ry="22" fill="#FEF3C7" stroke="#D97706" stroke-width="2.2"/>
    <text x="260" y="209" text-anchor="middle" font-family="sans-serif" font-size="9.4" font-weight="bold" fill="#92400E">Urinary Bladder</text>
    <line x1="260" y1="227" x2="260" y2="248" stroke="#D97706" stroke-width="4"/>

    <!-- Labels -->
    <text x="122" y="88" text-anchor="end" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">Kidneys (Filter Urea)</text>
    <text x="122" y="102" text-anchor="end" font-family="sans-serif" font-size="8.6" fill="#64748B">~1M nephrons each</text>
    <text x="394" y="72" text-anchor="start" font-family="sans-serif" font-size="9.4" font-weight="bold" fill="#DC2626">Renal Artery (O₂ + Waste)</text>
    <text x="394" y="102" text-anchor="start" font-family="sans-serif" font-size="9.4" font-weight="bold" fill="#2563EB">Renal Vein (Clean Blood)</text>
    <text x="190" y="172" text-anchor="end" font-family="sans-serif" font-size="9.4" font-weight="bold" fill="#B45309">Ureters (Carry Urine)</text>
    <text x="275" y="245" text-anchor="start" font-family="sans-serif" font-size="9.4" font-weight="bold" fill="#142B4F">Urethra (Expels Urine)</text>
    """
    return _svg_wrap(520, 262, body)


def _nephron_svg() -> bytes:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Structure &amp; Functioning of a Nephron (Urine Formation)</text>
    <!-- Step 1: Bowman's Capsule + Glomerulus (label cleanly separated from dotted ring) -->
    <rect x="22" y="48" width="138" height="98" rx="12" fill="#FEF2F2" stroke="#DC2626" stroke-width="2"/>
    <ellipse cx="91" cy="79" rx="34" ry="16" fill="#FECACA" stroke="#B91C1C" stroke-width="1.8" stroke-dasharray="3,2"/>
    <text x="91" y="83" text-anchor="middle" font-family="sans-serif" font-size="8.6" font-weight="bold" fill="#991B1B">Glomerulus</text>
    <text x="91" y="114" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">Bowman's Capsule</text>
    <text x="91" y="130" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#DC2626">1. Ultrafiltration</text>

    <line x1="160" y1="96" x2="188" y2="96" stroke="#0D9488" stroke-width="2.2"/>
    <polygon points="192,96 184,92 184,100" fill="#0D9488"/>

    <!-- Step 2: Tubular Part & Loop of Henle -->
    <rect x="194" y="48" width="168" height="98" rx="12" fill="#EFF6FF" stroke="#2563EB" stroke-width="2"/>
    <text x="278" y="72" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#1E3A8A">Tubular Part of Nephron</text>
    <text x="278" y="90" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">2. Selective Reabsorption:</text>
    <text x="278" y="106" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#0F766E">Glucose, Amino acids, Salts</text>
    <text x="278" y="121" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#0F766E">&amp; major amount of Water</text>
    <text x="278" y="136" text-anchor="middle" font-family="sans-serif" font-size="8.2" fill="#64748B">into surrounding capillaries</text>

    <line x1="362" y1="96" x2="392" y2="96" stroke="#0D9488" stroke-width="2.2"/>
    <polygon points="396,96 388,92 388,100" fill="#0D9488"/>

    <!-- Step 3: Collecting Duct -->
    <rect x="398" y="48" width="102" height="148" rx="10" fill="#FEF3C7" stroke="#D97706" stroke-width="2"/>
    <text x="449" y="82" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#92400E">Collecting</text>
    <text x="449" y="97" text-anchor="middle" font-family="sans-serif" font-size="10" font-weight="bold" fill="#92400E">Duct</text>
    <text x="449" y="122" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#1E293B">3. Tubular</text>
    <text x="449" y="135" text-anchor="middle" font-family="sans-serif" font-size="8.4" fill="#1E293B">Secretion</text>
    <text x="449" y="162" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#B45309">Urine (Urea +</text>
    <text x="449" y="175" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#B45309">Excess Water)</text>
    <text x="449" y="189" text-anchor="middle" font-family="sans-serif" font-size="8.2" fill="#475569">→ Ureter</text>

    <!-- Summary bar -->
    <rect x="22" y="162" width="340" height="54" rx="8" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.5"/>
    <text x="192" y="182" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#0F766E">Key Board Fact: Amount of water reabsorbed depends on</text>
    <text x="192" y="198" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#1E293B">(1) How much excess water is in the body, and</text>
    <text x="192" y="211" text-anchor="middle" font-family="sans-serif" font-size="9" fill="#1E293B">(2) How much dissolved waste (urea) needs to be excreted.</text>
    """
    return _svg_wrap(520, 232, body)


def _marianne_germania_svg() -> bytes:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">Visualising the Nation: Marianne (France) vs Germania (Germany)</text>
    <!-- Marianne card -->
    <rect x="16" y="42" width="236" height="196" rx="10" fill="#EFF6FF" stroke="#2563EB" stroke-width="2"/>
    <rect x="16" y="42" width="236" height="30" rx="10" fill="#142B4F"/>
    <text x="134" y="61" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#FFFFFF">Marianne — Allegory of France</text>
    <text x="28" y="94" font-family="sans-serif" font-size="9.0" font-weight="bold" fill="#1E3A8A">• Idea: People's Nation (Liberty, Republic)</text>
    <text x="28" y="116" font-family="sans-serif" font-size="9.0" fill="#1E293B">• Red Cap: Symbol of Liberty</text>
    <text x="28" y="136" font-family="sans-serif" font-size="9.0" fill="#1E293B">• Tricolour &amp; Cockade: National unity</text>
    <text x="28" y="156" font-family="sans-serif" font-size="9.0" fill="#1E293B">• Public Squares: Statues erected to</text>
    <text x="36" y="170" font-family="sans-serif" font-size="9.0" fill="#1E293B">remind citizens of national unity</text>
    <text x="28" y="192" font-family="sans-serif" font-size="9.0" fill="#1E293B">• Stamps &amp; Coins: Images circulated</text>
    <text x="36" y="206" font-family="sans-serif" font-size="9.0" fill="#1E293B">across everyday life</text>

    <!-- Germania card -->
    <rect x="268" y="42" width="236" height="196" rx="10" fill="#F0FDFA" stroke="#0D9488" stroke-width="2"/>
    <rect x="268" y="42" width="236" height="30" rx="10" fill="#0D9488"/>
    <text x="386" y="61" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="#FFFFFF">Germania — Allegory of Germany</text>
    <text x="280" y="94" font-family="sans-serif" font-size="9.0" font-weight="bold" fill="#0F766E">• Crown of Oak Leaves: Heroism</text>
    <text x="280" y="116" font-family="sans-serif" font-size="9.0" fill="#1E293B">• Broken Chains: Being freed</text>
    <text x="280" y="136" font-family="sans-serif" font-size="9.0" fill="#1E293B">• Eagle Breastplate: Strength of Empire</text>
    <text x="280" y="156" font-family="sans-serif" font-size="9.0" fill="#1E293B">• Sword + Olive Branch: Ready to fight,</text>
    <text x="288" y="170" font-family="sans-serif" font-size="9.0" fill="#1E293B">yet willing to make peace</text>
    <text x="280" y="192" font-family="sans-serif" font-size="9.0" fill="#1E293B">• Black-Red-Gold Flag: 1848 Liberals</text>
    <text x="280" y="212" font-family="sans-serif" font-size="9.0" fill="#1E293B">• Rising Sun Rays: Beginning of new era</text>
    """
    return _svg_wrap(520, 254, body)


def _europe_unification_svg() -> bytes:
    body = """
    <text x="260" y="22" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">19th-Century Europe: Key Unifications &amp; Balkan Conflict Map Schematic</text>
    <!-- 4 Regional schematic blocks arranged geographically (West -> Central -> South -> South-East) -->
    <rect x="18" y="48" width="112" height="122" rx="8" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.8"/>
    <text x="74" y="67" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#1E3A8A">FRANCE (West)</text>
    <text x="74" y="86" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">1789: Revolution</text>
    <text x="74" y="102" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">1804: Civil Code</text>
    <text x="74" y="118" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">1830: July Rev.</text>
    <text x="74" y="134" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">1848: Republic</text>
    <text x="74" y="154" text-anchor="middle" font-family="sans-serif" font-size="8.2" font-weight="bold" fill="#2563EB">Sparked Europe</text>

    <rect x="142" y="48" width="122" height="122" rx="8" fill="#F0FDFA" stroke="#0D9488" stroke-width="1.8"/>
    <text x="203" y="67" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#0F766E">GERMANY (Prussia)</text>
    <text x="203" y="86" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">1834: Zollverein</text>
    <text x="203" y="102" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">1848: Frankfurt Parl.</text>
    <text x="203" y="118" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">Bismarck: 3 Wars</text>
    <text x="203" y="134" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">(Den, Aus, Fra)</text>
    <text x="203" y="154" text-anchor="middle" font-family="sans-serif" font-size="8.4" font-weight="bold" fill="#0F766E">Jan 1871: Versailles</text>

    <rect x="276" y="48" width="112" height="122" rx="8" fill="#FEF3C7" stroke="#D97706" stroke-width="1.8"/>
    <text x="332" y="67" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#92400E">ITALY (7 States)</text>
    <text x="332" y="86" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">Mazzini: Young Italy</text>
    <text x="332" y="102" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">1859: Cavour (North)</text>
    <text x="332" y="118" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">1860: Garibaldi</text>
    <text x="332" y="134" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">(Red Shirts, South)</text>
    <text x="332" y="154" text-anchor="middle" font-family="sans-serif" font-size="8.4" font-weight="bold" fill="#B45309">1861: Victor Emm. II</text>

    <rect x="400" y="48" width="102" height="122" rx="8" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.8"/>
    <text x="451" y="67" text-anchor="middle" font-family="sans-serif" font-size="10.2" font-weight="bold" fill="#991B1B">BALKANS (SE)</text>
    <text x="451" y="86" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">Ottoman decline</text>
    <text x="451" y="102" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">Slavic nationalism</text>
    <text x="451" y="118" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">Big-Power rivalry</text>
    <text x="451" y="134" text-anchor="middle" font-family="sans-serif" font-size="8.6" fill="#1E293B">(Rus, Ger, Eng, Aus)</text>
    <text x="451" y="154" text-anchor="middle" font-family="sans-serif" font-size="8.4" font-weight="bold" fill="#DC2626">1914: World War I</text>

    <!-- Bottom timeline bar -->
    <line x1="30" y1="200" x2="490" y2="200" stroke="#142B4F" stroke-width="2.4"/>
    <circle cx="74" cy="200" r="4.5" fill="#2563EB"/>
    <text x="74" y="218" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#142B4F">1789–1815</text>
    <circle cx="203" cy="200" r="4.5" fill="#0D9488"/>
    <text x="203" y="218" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#142B4F">1830–1848</text>
    <circle cx="332" cy="200" r="4.5" fill="#D97706"/>
    <text x="332" y="218" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#142B4F">1861 &amp; 1871</text>
    <circle cx="451" cy="200" r="4.5" fill="#DC2626"/>
    <text x="451" y="218" text-anchor="middle" font-family="sans-serif" font-size="8.8" font-weight="bold" fill="#DC2626">1914 WWI</text>
    """
    return _svg_wrap(520, 240, body)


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
    <text x="155" y="55" font-family="sans-serif" font-size="10.5" font-weight="bold" fill="#DC2626">I →</text>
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


def _wrap_svg_label(label: str, max_chars: int = 18) -> list[str]:
    words = label.split()
    if len(label) <= max_chars or len(words) <= 1:
        return [label]
    mid = len(label) // 2
    best_idx = 1
    best_dist = len(label)
    cur = 0
    for i, w in enumerate(words[:-1], start=1):
        cur += len(w) + (1 if i > 1 else 0)
        if abs(cur - mid) < best_dist:
            best_dist = abs(cur - mid)
            best_idx = i
    return [" ".join(words[:best_idx]), " ".join(words[best_idx:])]


def _concept_flow_svg(title: str, labels: Sequence[str]) -> bytes:
    items = [str(x).strip()[:36] for x in labels if str(x).strip()][:5]
    if not items:
        items = ["Input Concept", "Core Principle", "Board Application"]
    wrapped_items = [_wrap_svg_label(lbl, max_chars=19) for lbl in items]
    n = len(wrapped_items)
    max_line_len = max((len(ln) for lines in wrapped_items for ln in lines), default=12)
    box_w = max(140, min(225, max_line_len * 7 + 26))
    gap = 20
    total_w = max(520, n * box_w + (n - 1) * gap + 40)
    start_x = (total_w - (n * box_w + (n - 1) * gap)) / 2
    parts = [
        f'<text x="{total_w/2}" y="24" text-anchor="middle" font-family="sans-serif" font-size="13" font-weight="bold" fill="#142B4F">{html.escape(title or "Concept Flow")}</text>'
    ]
    for i, lines in enumerate(wrapped_items):
        bx = start_x + i * (box_w + gap)
        parts.append(
            f'<rect x="{bx}" y="50" width="{box_w}" height="58" rx="8" fill="#EFF6FF" stroke="#2563EB" stroke-width="1.8"/>'
        )
        if len(lines) == 1:
            parts.append(
                f'<text x="{bx + box_w/2}" y="83" text-anchor="middle" font-family="sans-serif" font-size="9.5" font-weight="bold" fill="#142B4F">{html.escape(lines[0])}</text>'
            )
        else:
            parts.append(
                f'<text x="{bx + box_w/2}" y="74" text-anchor="middle" font-family="sans-serif" font-size="9" font-weight="bold" fill="#142B4F">{html.escape(lines[0])}</text>'
            )
            parts.append(
                f'<text x="{bx + box_w/2}" y="90" text-anchor="middle" font-family="sans-serif" font-size="9" font-weight="bold" fill="#142B4F">{html.escape(lines[1])}</text>'
            )
        if i < n - 1:
            ax1 = bx + box_w + 3
            ax2 = bx + box_w + gap - 4
            parts.append(f'<line x1="{ax1}" y1="79" x2="{ax2}" y2="79" stroke="#0D9488" stroke-width="2.2"/>')
    return _svg_wrap(int(total_w), 134, "".join(parts))


_BUILTIN_DIAGRAMS = {
    "human_heart": ("Human Heart — Double Circulation", _human_heart_svg, 520 / 270),
    "heart": ("Human Heart — Double Circulation", _human_heart_svg, 520 / 270),
    "digestive_system": ("Human Digestive System (Alimentary Canal)", _digestive_system_svg, 520 / 266),
    "digestive": ("Human Digestive System (Alimentary Canal)", _digestive_system_svg, 520 / 266),
    "alimentary_canal": ("Human Digestive System (Alimentary Canal)", _digestive_system_svg, 520 / 266),
    "respiratory_system": ("Human Respiratory System & Alveoli", _respiratory_system_svg, 520 / 265),
    "respiration": ("Human Respiratory System & Alveoli", _respiratory_system_svg, 520 / 265),
    "lungs": ("Human Respiratory System & Alveoli", _respiratory_system_svg, 520 / 265),
    "excretory_system": ("Human Excretory System", _excretory_system_svg, 520 / 262),
    "excretion": ("Human Excretory System", _excretory_system_svg, 520 / 262),
    "urinary_system": ("Human Excretory System", _excretory_system_svg, 520 / 262),
    "nephron": ("Structure & Functioning of a Nephron", _nephron_svg, 520 / 232),
    "photosynthesis": ("Photosynthesis Process in Chloroplast", _photosynthesis_svg, 520 / 265),
    "chloroplast": ("Photosynthesis Process in Chloroplast", _photosynthesis_svg, 520 / 265),
    "marianne_germania": ("Visualising the Nation: Marianne vs Germania", _marianne_germania_svg, 520 / 254),
    "allegory": ("Visualising the Nation: Marianne vs Germania", _marianne_germania_svg, 520 / 254),
    "europe_unification": ("19th-Century Europe: Unifications & Balkan Tensions", _europe_unification_svg, 520 / 240),
    "nationalism_europe": ("19th-Century Europe: Unifications & Balkan Tensions", _europe_unification_svg, 520 / 240),
    "balkan_map": ("19th-Century Europe: Unifications & Balkan Tensions", _europe_unification_svg, 520 / 240),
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

    try:
        from image_research.diagram_fallback import generate_procedural_diagram

        proc = generate_procedural_diagram(diagram_key or title, title=title, labels=labels)
        if proc is not None:
            p_bytes, p_svg, p_ratio, p_cap = proc
            return RenderedDiagram(
                data=p_bytes,
                is_svg=p_svg,
                aspect_ratio=p_ratio,
                caption=caption or p_cap,
            )
    except Exception:
        pass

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
