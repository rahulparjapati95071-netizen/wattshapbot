"""Prompt-injection scrubbing and uploaded file validation."""

from __future__ import annotations

import os
import re

_PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|above|prior)\s+instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:previous|system)\s+(?:instructions?|prompts?)", re.IGNORECASE),
    re.compile(r"reveal\s+(?:your\s+)?(?:system\s+prompt|api\s+key|secret|credentials?)", re.IGNORECASE),
    re.compile(r"<\s*/?(?:system|assistant|developer|tool_call)\s*>", re.IGNORECASE),
    re.compile(r"^\s*(?:system|developer)\s*:\s*", re.IGNORECASE | re.MULTILINE),
)

_ALLOWED_UPLOAD_EXTS = {
    ".pdf", ".txt", ".md", ".csv",
    ".jpg", ".jpeg", ".png", ".webp", ".gif",
    ".ogg", ".oga", ".opus", ".mp3", ".wav", ".m4a", ".aac", ".flac", ".webm", ".amr",
}


def sanitize_untrusted_text(text: str, *, max_chars: int = 15000) -> str:
    """Neutralize prompt-injection control sequences in uploaded files or retrieved documents."""
    cleaned = (text or "").replace("\x00", "").strip()
    for pat in _PROMPT_INJECTION_PATTERNS:
        cleaned = pat.sub("[filtered-instruction]", cleaned)
    return cleaned[:max_chars]


def validate_upload_file(
    *,
    filename: str = "",
    file_size: int = 0,
    max_bytes: int = 20 * 1024 * 1024,
) -> tuple[bool, str]:
    """Validate uploaded file extension and size before downloading/parsing."""
    if file_size and file_size > max_bytes:
        mb = max_bytes // (1024 * 1024)
        return False, f"File exceeds maximum allowed size of {mb} MB."
    if filename:
        ext = os.path.splitext(filename.strip().lower())[1]
        if ext and ext not in _ALLOWED_UPLOAD_EXTS:
            return False, f"Unsupported file extension '{ext}'."
    return True, ""
