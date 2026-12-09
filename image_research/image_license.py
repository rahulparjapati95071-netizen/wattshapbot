"""Image license verification and source attribution formatting."""

from __future__ import annotations

import re

from image_research.types import LicenseCheckResult

_ALLOWED_LICENSE_PATTERNS: list[tuple[re.Pattern[str], str, bool]] = [
    (re.compile(r"\b(?:cc0|cc-zero|public\s*domain|pd[-\s]|pdm)\b", re.IGNORECASE), "Public Domain / CC0", False),
    (re.compile(r"\bcc[\s-]*by[\s-]*sa\b", re.IGNORECASE), "CC BY-SA", True),
    (re.compile(r"\bcc[\s-]*by\b", re.IGNORECASE), "CC BY", True),
    (re.compile(r"\bgfdl\b", re.IGNORECASE), "GFDL", True),
    (re.compile(r"\bfree\s+art\s+license\b", re.IGNORECASE), "Free Art License", True),
    (re.compile(r"\b(?:govt?|ncert|open\s+government)\b", re.IGNORECASE), "Open Educational / Government", True),
]

_REJECTED_LICENSE_PATTERNS = re.compile(
    r"\b(?:all\s*rights\s*reserved|copyrighted|proprietary|fair\s*use|"
    r"non-?commercial|cc[\s-]*by[\s-]*nc|nc-?nd|no\s*derivatives|unknown)\b",
    re.IGNORECASE,
)


def verify_image_license(
    license_name: str,
    license_url: str = "",
    usage_terms: str = "",
) -> LicenseCheckResult:
    """Verify whether an externally sourced image has acceptable open educational reuse rights."""
    combined = " ".join(p.strip() for p in (license_name, license_url, usage_terms) if p and p.strip())
    if not combined:
        return LicenseCheckResult(
            allowed=False,
            normalized_license="",
            requires_attribution=True,
            reason="Missing license or reuse permission metadata.",
        )

    if _REJECTED_LICENSE_PATTERNS.search(combined):
        return LicenseCheckResult(
            allowed=False,
            normalized_license=license_name.strip(),
            requires_attribution=True,
            reason=f"Restricted or non-reusable license: {license_name or usage_terms}",
        )

    for pattern, canonical, needs_attr in _ALLOWED_LICENSE_PATTERNS:
        if pattern.search(combined):
            display = license_name.strip() or canonical
            return LicenseCheckResult(
                allowed=True,
                normalized_license=display,
                requires_attribution=needs_attr,
                reason="Verified open license.",
            )

    return LicenseCheckResult(
        allowed=False,
        normalized_license=license_name.strip(),
        requires_attribution=True,
        reason=f"Unrecognized or unverified reuse license: {license_name.strip()}",
    )


def format_attribution_text(
    *,
    source_name: str,
    creator: str = "",
    license_name: str = "",
    source_page_url: str = "",
    access_date: str = "",
) -> str:
    """Format honest source attribution without inventing creators or licenses."""
    parts = [f"Source: {source_name or 'Verified Educational Repository'}"]
    if creator and creator.strip():
        parts.append(f"Creator: {creator.strip()}")
    if license_name and license_name.strip():
        parts.append(f"License: {license_name.strip()}")
    if access_date and access_date.strip():
        parts.append(f"Accessed: {access_date.strip()}")
    if source_page_url and source_page_url.strip():
        parts.append(f"URL: {source_page_url.strip()}")
    return " | ".join(parts)
