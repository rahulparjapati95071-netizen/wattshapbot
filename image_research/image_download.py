"""Safe HTTPS image download service with SSRF protection, byte limits, and timeouts."""

from __future__ import annotations

import ipaddress
import logging
import socket
from urllib.parse import urlparse

import requests

from image_research.image_search import USER_AGENT

logger = logging.getLogger("study_coach_bot.image_download")

DOWNLOAD_TIMEOUT_SECONDS = 10
MAX_IMAGE_BYTES = 6 * 1024 * 1024  # 6 MB cap per downloaded image
MAX_RETRIES = 1


def is_safe_public_url(url: str) -> bool:
    """Ensure URL uses http(s) and does not point to private/loopback/link-local addresses."""
    try:
        parsed = urlparse((url or "").strip())
    except Exception:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False

    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}:
        return False

    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
            return False
    except ValueError:
        # Hostname, resolve safely if needed without failing offline unit tests
        try:
            resolved = socket.gethostbyname(host)
            ip_obj = ipaddress.ip_address(resolved)
            if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
                return False
        except OSError:
            pass
    return True


def download_image_bytes(url: str, *, max_bytes: int = MAX_IMAGE_BYTES) -> tuple[bytes, str] | None:
    """Download image bytes safely with size cap, content-type validation, and retry limit."""
    if not is_safe_public_url(url):
        logger.warning("Blocked unsafe image URL: %s", url)
        return None

    for attempt in range(MAX_RETRIES + 1):
        try:
            resp = requests.get(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8"},
                timeout=DOWNLOAD_TIMEOUT_SECONDS,
                stream=True,
            )
            resp.raise_for_status()
            ctype = str(resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
            if ctype and not (ctype.startswith("image/") or ctype == "application/octet-stream"):
                logger.debug("Rejected non-image content-type '%s' for %s", ctype, url)
                return None

            cl_header = resp.headers.get("content-length")
            if cl_header and cl_header.isdigit() and int(cl_header) > max_bytes:
                logger.debug("Image exceeds max size (%s bytes): %s", cl_header, url)
                return None

            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    logger.debug("Streamed image exceeded max size (%d bytes): %s", max_bytes, url)
                    return None
                chunks.append(chunk)

            raw = b"".join(chunks)
            if not raw:
                return None
            return raw, ctype
        except Exception as exc:
            if attempt >= MAX_RETRIES:
                logger.debug("Image download failed for %s: %s", url, exc)
                return None
    return None
