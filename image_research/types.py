"""Data types for CBSE Class 10 educational visual planning, web research, and asset caching."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SubjectChapterInfo:
    """Detected CBSE Class 10 subject, sub-discipline, chapter, and document context."""

    subject: str
    sub_discipline: str = ""
    chapter: str = ""
    document_type: str = "Study Notes"
    topics: tuple[str, ...] = ()
    is_math_problem_specific: bool = False


@dataclass(frozen=True)
class VisualPlanItem:
    """Single planned educational visual for a section/concept inside a chapter PDF."""

    concept: str
    image_type: str  # "diagram" | "photograph" | "map" | "graph" | "illustration" | "flowchart" | "chart"
    search_query: str
    preferred_sources: tuple[str, ...] = ("Wikimedia Commons", "Open Educational Repository")
    placement_hint: str = ""
    caption: str = ""
    importance: str = "useful"  # "essential" | "useful" | "optional"
    fallback_diagram_key: str = ""
    allow_web_search: bool = True
    prefer_generated_diagram: bool = False
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True)
class SearchCandidate:
    """Candidate educational image returned by a web image search provider."""

    provider: str
    original_url: str
    source_page_url: str
    source_name: str
    title: str
    description: str = ""
    creator: str = ""
    license_name: str = ""
    license_url: str = ""
    usage_terms: str = ""
    width: int = 0
    height: int = 0
    mime_type: str = ""
    is_svg: bool = False


@dataclass(frozen=True)
class LicenseCheckResult:
    """Result of verifying image reuse permission and attribution requirements."""

    allowed: bool
    normalized_license: str
    requires_attribution: bool
    reason: str = ""


@dataclass(frozen=True)
class ImageValidationResult:
    """Result of validating downloaded image file integrity, resolution, and visual quality."""

    ok: bool
    width: int = 0
    height: int = 0
    mime_type: str = ""
    file_size: int = 0
    is_svg: bool = False
    blur_score: float = 0.0
    reasons: tuple[str, ...] = ()
    normalized_bytes: bytes = b""


@dataclass(frozen=True)
class ImageAsset:
    """Verified, scored, and cached educational image ready for PDF embedding."""

    asset_id: str
    local_path: str
    original_url: str
    source_page_url: str
    source_name: str
    title: str
    creator: str
    license_name: str
    license_url: str
    attribution_text: str
    access_date: str
    mime_type: str
    width: int
    height: int
    file_size: int
    subject: str
    chapter: str
    concept: str
    relevance_score: int
    validation_status: str  # "approved" | "generated" | "rejected"
    origin_type: str = "web_verified"  # "web_verified" | "generated_diagram"
    caption: str = ""
    labels: tuple[str, ...] = ()
    data_bytes: bytes = field(default=b"", repr=False)
