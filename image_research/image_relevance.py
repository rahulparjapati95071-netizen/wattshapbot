"""Image relevance scoring engine (0-100) for CBSE Class 10 educational visuals."""

from __future__ import annotations

import re

from image_research.image_validation import has_watermark_or_ad_signals
from image_research.types import ImageValidationResult, SearchCandidate, SubjectChapterInfo, VisualPlanItem

RELEVANCE_EXCELLENT_THRESHOLD = 90
RELEVANCE_GOOD_THRESHOLD = 75
RELEVANCE_ACCEPTABLE_THRESHOLD = 60

_TRUSTED_SOURCE_SCORES: dict[str, int] = {
    "wikimedia commons": 10,
    "ncert": 10,
    "wikipedia": 9,
    "nasa": 10,
    "openverse": 8,
}

_NEGATIVE_OFF_TOPIC_TERMS = re.compile(
    r"\b(?:meme|cartoon|selfie|wallpaper|logo|clipart\s*sale|poster\s*template|t-shirt|mug)\b",
    re.IGNORECASE,
)

# Localized Wikimedia / educational filenames in non-English languages (e.g. *_bn.svg, *_es.svg, *_fr.png)
_NON_EN_LANG_SUFFIX_RE = re.compile(
    r"(?:^|[_\-.])(ar|az|be|bg|bn|ca|cs|cy|da|de|el|eo|es|et|eu|fa|fi|fr|gl|gu|he|hr|hu|"
    r"hy|id|it|ja|ka|kk|kn|ko|lt|lv|mk|ml|mn|mr|ms|my|ne|nl|no|or|pa|pl|pt|ro|ru|si|sk|"
    r"sl|sq|sr|sv|sw|ta|te|th|tl|tr|uk|ur|uz|vi|zh)(?:[_\-.](?:svg|png|jpe?g)|\.(?:svg|png|jpe?g))",
    re.IGNORECASE,
)


def score_image_relevance(
    candidate: SearchCandidate,
    plan_item: VisualPlanItem,
    chapter_info: SubjectChapterInfo,
    validation: ImageValidationResult | None = None,
) -> int:
    """Compute a 0-100 relevance and educational quality score for a candidate image."""
    if has_watermark_or_ad_signals(candidate.original_url, candidate.title, candidate.description):
        return 0

    haystack = f"{candidate.title} {candidate.description} {candidate.original_url}".lower()
    if _NEGATIVE_OFF_TOPIC_TERMS.search(haystack):
        return 25

    if chapter_info.subject != "Hindi":
        lang_m = _NON_EN_LANG_SUFFIX_RE.search(f"{candidate.original_url} {candidate.source_page_url}")
        if lang_m:
            return 20

    score = 0

    # 1. Concept keyword match (up to 38 pts)
    concept_tokens = [
        tok for tok in re.findall(r"[a-z0-9]{3,}", plan_item.concept.lower())
        if tok not in {"and", "the", "for", "with", "from", "structure", "diagram", "system"}
    ]
    kw_tokens = list({*(t.lower() for t in plan_item.keywords), *concept_tokens})
    if kw_tokens:
        hits = sum(1 for kw in kw_tokens if kw in haystack)
        ratio = hits / max(1, min(len(kw_tokens), 4))
        score += int(min(38, round(38 * min(1.0, ratio))))
        if hits == 0:
            # Zero overlap with concept keywords -> strongly penalize
            return min(40, score + 15)

    # 2. Subject & chapter context match (up to 20 pts)
    chap_tokens = [
        t for t in re.findall(r"[a-z0-9]{4,}", f"{chapter_info.chapter} {chapter_info.sub_discipline} {chapter_info.subject}".lower())
        if t not in {"class", "cbse", "science", "social", "mathematics"}
    ]
    chap_hits = sum(1 for t in chap_tokens if t in haystack)
    score += min(20, chap_hits * 7 + (6 if chapter_info.sub_discipline.lower() in haystack else 0))

    # 3. Educational visual format match (up to 17 pts)
    type_hints = {
        "diagram": ("diagram", "labelled", "labeled", "schematic", "anatomy", "cross", "section", "structure", "svg"),
        "map": ("map", "india", "distribution", "empire", "europe", "territory"),
        "graph": ("graph", "parabola", "plot", "coordinate", "axis", "curve"),
        "chart": ("chart", "histogram", "scale", "ogive", "graph"),
        "photograph": ("photo", "1930", "1848", "historical", "archive", "march"),
        "illustration": ("painting", "veit", "allegory", "germania", "marianne", "illustration"),
        "flowchart": ("flowchart", "diagram", "cycle", "structure", "model"),
    }
    expected_hints = type_hints.get(plan_item.image_type, ("diagram",))
    if any(h in haystack for h in expected_hints) or candidate.is_svg:
        score += 17
    elif "diagram" in haystack or "illustration" in haystack:
        score += 11
    else:
        score += 6

    # 4. Resolution & print clarity (up to 15 pts)
    w = validation.width if validation else candidate.width
    h = validation.height if validation else candidate.height
    if (validation and validation.is_svg) or (w >= 800 and h >= 450):
        score += 15
    elif w >= 500 and h >= 300:
        score += 11
    elif w >= 360 and h >= 200:
        score += 7

    # 5. Source reliability (up to 10 pts)
    src_low = candidate.source_name.lower()
    src_pts = 5
    for k, pts in _TRUSTED_SOURCE_SCORES.items():
        if k in src_low:
            src_pts = pts
            break
    score += src_pts

    return max(0, min(100, score))
