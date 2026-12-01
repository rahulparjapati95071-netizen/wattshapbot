"""Academic A4 Design System: Page geometry, 20mm margins, typography scale, and palette."""

from __future__ import annotations

from dataclasses import dataclass

RGB = tuple[int, int, int]

# Page geometry (A4 in millimeters)
PAGE_WIDTH_MM: float = 210.0
PAGE_HEIGHT_MM: float = 297.0
MARGIN_TOP_MM: float = 20.0
MARGIN_BOTTOM_MM: float = 20.0
MARGIN_LEFT_MM: float = 20.0
MARGIN_RIGHT_MM: float = 20.0

CONTENT_WIDTH_MM: float = PAGE_WIDTH_MM - MARGIN_LEFT_MM - MARGIN_RIGHT_MM  # 170.0 mm
PRINTABLE_BOTTOM_MM: float = PAGE_HEIGHT_MM - MARGIN_BOTTOM_MM            # 277.0 mm
PRINTABLE_HEIGHT_MM: float = PRINTABLE_BOTTOM_MM - MARGIN_TOP_MM          # 257.0 mm

PX_TO_MM_300DPI: float = 25.4 / 300.0


@dataclass(frozen=True)
class ColorSystem:
    """Official CBSE Class 10 Study Coach academic color system."""

    primary: RGB = (20, 43, 79)         # Deep Navy (#142B4F)
    secondary: RGB = (37, 99, 235)      # Royal Blue (#2563EB)
    accent: RGB = (13, 148, 136)        # Teal (#0D9488)
    background: RGB = (255, 255, 255)   # White (#FFFFFF)
    light_bg: RGB = (241, 245, 249)     # Light section background (#F1F5F9)
    card_bg: RGB = (248, 250, 252)      # Subtle card surface (#F8FAFC)
    blue_soft: RGB = (239, 246, 255)    # Soft blue tint (#EFF6FF)
    teal_soft: RGB = (240, 253, 250)    # Soft teal tint (#F0FDFA)
    text_main: RGB = (30, 41, 59)       # Main text (#1E293B)
    text_secondary: RGB = (100, 116, 139)  # Secondary text (#64748B)
    warning: RGB = (220, 38, 38)        # Important warning (#DC2626)
    warning_soft: RGB = (254, 242, 242) # Soft warning tint (#FEF2F2)
    border: RGB = (203, 213, 225)       # Hairline border (#CBD5E1)
    white: RGB = (255, 255, 255)


@dataclass(frozen=True)
class TypographyScale:
    """Consistent academic typography scale (sizes in pt, line heights in mm)."""

    doc_title_pt: float = 27.0          # Spec: 26-30 pt
    doc_title_compact_pt: float = 22.0  # Auto-stepdown for extra-long titles
    subject_heading_pt: float = 21.0    # Spec: 20-24 pt
    chapter_heading_pt: float = 18.0    # Spec: 17-20 pt
    section_heading_pt: float = 15.0    # Spec: 14-16 pt
    subheading_pt: float = 12.8         # Spec: 12-14 pt
    body_pt: float = 10.8               # Spec: 10.5-11.5 pt
    body_compact_pt: float = 10.5       # Tables / dense cards (within 10.5-11.5 pt)
    caption_pt: float = 9.5             # Spec: 9-10 pt
    footer_pt: float = 8.5              # Spec: 8-9 pt

    body_lh: float = 5.8
    compact_lh: float = 5.3
    section_lh: float = 7.4
    subheading_lh: float = 6.4
    caption_lh: float = 4.8


COLORS = ColorSystem()
TYPE_SCALE = TypographyScale()
