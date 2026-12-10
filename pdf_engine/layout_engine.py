"""PDF layout engine facade over pdf_engine.core.layout_manager."""

from pdf_engine.core.layout_manager import (
    draw_section_heading,
    draw_styled_card,
    draw_subheading,
    ensure_space,
    render_block,
    render_diagram_block,
    render_table_block,
)

__all__ = [
    "draw_section_heading",
    "draw_styled_card",
    "draw_subheading",
    "ensure_space",
    "render_block",
    "render_diagram_block",
    "render_table_block",
]
