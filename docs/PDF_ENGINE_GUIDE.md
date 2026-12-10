# PDF Generation Engine Guide

## Architecture (`pdf_engine/`)
* **Core Engine**: `fpdf2` + `uharfbuzz` (Devanagari shaping with `/ActualText` span patch for clean Hindi copy/search), `Matplotlib` + `Pillow` math/SVG rendering, `NotoSans` + `NotoSansDevanagari` fonts.
* **Facade Modules**: `content_blocks.py`, `typography.py`, `layout_engine.py`, `image_placement.py`, `diagram_renderer.py`, `pdf_builder.py`, `pdf_quality_check.py`, `pdf_metadata.py`.
* **Subject Templates**: Dedicated styling in `pdf_engine/templates/` for Mathematics, Science, Social Science, English, Hindi, and extensible generic subjects.

## Inline Image Placement & Attribution
* `place_diagram_inline` and `enrich_study_document_with_visuals` attach every visual directly inside its matching topic section immediately after the explanation.
* Numbered captions (`Figure 1.`, `Figure 2.`) and source/licence credits appear below each diagram, plus a summary `Image Sources and References` table at the end when external images are embedded.

## Quality Validation (`pdf_quality_check.py`)
Every generated PDF passes automated `validate_pdf_bytes` checks via **PyMuPDF** (`pymupdf` is included in `requirements.txt` for production parity):
* A4 dimensions (`595.28 x 841.89 pt`)
* Non-blank pages & embedded fonts
* Zero `U+FFFD` replacement characters
* Margin bounds & no image/text overlap with headers/footers
