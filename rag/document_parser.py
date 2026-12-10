"""Multi-format educational document parser (PDF, DOCX, TXT, Markdown, CSV, HTML)."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
import io
from pathlib import Path
import re
from typing import Any

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class ParsedSection:
    """Normalized parsed section preserving heading, page number, and metadata."""

    heading: str
    content: str
    page_number: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def parse_document_file(path: Path | str) -> list[ParsedSection]:
    """Parse PDF, DOCX, TXT, MD, CSV, or HTML into structured ParsedSection objects."""
    file_path = Path(path)
    ext = file_path.suffix.lower()

    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        sections: list[ParsedSection] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), f"Page {idx}")[:120]
                sections.append(ParsedSection(heading=first_line, content=text, page_number=idx))
        return sections

    if ext == ".docx":
        from docx import Document

        doc = Document(str(file_path))
        sections = []
        current_h = file_path.stem
        buf: list[str] = []
        for para in doc.paragraphs:
            style_name = (para.style.name if para.style else "") or ""
            txt = (para.text or "").strip()
            if not txt:
                continue
            if "heading" in style_name.lower():
                if buf:
                    sections.append(ParsedSection(heading=current_h, content="\n".join(buf)))
                    buf = []
                current_h = txt[:200]
            else:
                buf.append(txt)
        if buf:
            sections.append(ParsedSection(heading=current_h, content="\n".join(buf)))
        return sections

    raw_text = file_path.read_text(encoding="utf-8", errors="replace")
    if ext in {".md", ".markdown"}:
        sections = []
        current_h = file_path.stem
        buf = []
        for line in raw_text.splitlines():
            m = re.match(r"^#{1,4}\s+(.+)$", line.strip())
            if m:
                if buf:
                    sections.append(ParsedSection(heading=current_h, content="\n".join(buf).strip()))
                    buf = []
                current_h = m.group(1).strip()[:200]
            else:
                buf.append(line)
        if buf and "\n".join(buf).strip():
            sections.append(ParsedSection(heading=current_h, content="\n".join(buf).strip()))
        return sections

    if ext == ".csv":
        reader = csv.reader(io.StringIO(raw_text))
        rows = [row for row in reader if any(c.strip() for c in row)]
        if not rows:
            return []
        headers = rows[0]
        body_lines = [
            " | ".join(f"{headers[i] if i < len(headers) else f'Col{i+1}'}: {val.strip()}" for i, val in enumerate(r) if val.strip())
            for r in rows[1:]
        ]
        return [ParsedSection(heading=file_path.stem, content="\n".join(body_lines))]

    if ext in {".html", ".htm"}:
        soup = BeautifulSoup(raw_text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer"]):
            tag.decompose()
        title = (soup.title.string.strip() if soup.title and soup.title.string else file_path.stem)
        text = "\n".join(ln.strip() for ln in soup.get_text("\n").splitlines() if ln.strip())
        return [ParsedSection(heading=title[:200], content=text)] if text else []

    # Plain text fallback (.txt etc.)
    clean = raw_text.strip()
    return [ParsedSection(heading=file_path.stem, content=clean)] if clean else []
