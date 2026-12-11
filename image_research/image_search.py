"""Multi-provider educational web image search (Wikimedia Commons, Openverse, optional Bing)."""

from __future__ import annotations

import html
import logging
import os
import re
from typing import Any

import requests

from image_research.types import SearchCandidate

logger = logging.getLogger("study_coach_bot.image_search")

USER_AGENT = "CBSEClass10StudyCoachBot/1.0 (https://cbse-ai-study-coach-cbqj.vercel.app; educational-pdf)"
SEARCH_TIMEOUT_SECONDS = 8


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    no_tags = re.sub(r"<[^>]+>", " ", str(raw))
    unescaped = html.unescape(no_tags)
    return " ".join(unescaped.split()).strip()


def search_wikimedia_commons(query: str, *, limit: int = 6) -> list[SearchCandidate]:
    """Search Wikimedia Commons File namespace with extmetadata (creator, license, dimensions)."""
    clean_q = (query or "").strip()
    if not clean_q:
        return []

    params: dict[str, Any] = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",  # File: namespace
        "gsrsearch": f"{clean_q} filetype:bitmap|drawing",
        "gsrlimit": max(1, min(limit, 10)),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": 1200,
    }
    try:
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=SEARCH_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        pages = ((resp.json().get("query") or {}).get("pages")) or {}
    except Exception as exc:
        logger.warning("Wikimedia Commons search failed for '%s': %s", clean_q, exc)
        return []

    results: list[SearchCandidate] = []
    for page in pages.values():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        mime = str(info.get("mime") or "").lower()
        # Prefer PNG/JPEG thumbnail URL when Wikimedia gives an SVG or large file so fpdf2 embeds cleanly
        thumb_url = str(info.get("thumburl") or "").strip()
        orig_url = str(info.get("url") or "").strip()
        download_url = thumb_url or orig_url
        if not download_url:
            continue

        meta = info.get("extmetadata") or {}
        title_raw = str(page.get("title") or "").replace("File:", "").rsplit(".", 1)[0]
        obj_name = _strip_html(((meta.get("ObjectName") or {}).get("value")) or "")
        desc = _strip_html(((meta.get("ImageDescription") or {}).get("value")) or "")
        artist = _strip_html(((meta.get("Artist") or {}).get("value")) or "")[:120]
        lic_short = _strip_html(((meta.get("LicenseShortName") or {}).get("value")) or "")
        lic_url = str(((meta.get("LicenseUrl") or {}).get("value")) or "").strip()
        usage_terms = _strip_html(((meta.get("UsageTerms") or {}).get("value")) or "")

        w = int(info.get("thumbwidth") or info.get("width") or 0)
        h = int(info.get("thumbheight") or info.get("height") or 0)
        desc_page = str(info.get("descriptionurl") or "").strip()

        results.append(
            SearchCandidate(
                provider="wikimedia_commons",
                original_url=download_url,
                source_page_url=desc_page or orig_url,
                source_name="Wikimedia Commons",
                title=(obj_name or title_raw)[:160],
                description=desc[:400],
                creator=artist,
                license_name=lic_short,
                license_url=lic_url,
                usage_terms=usage_terms,
                width=w,
                height=h,
                mime_type="image/png" if (thumb_url and "svg" in mime) else mime,
                is_svg=(not thumb_url and "svg" in mime),
            )
        )
    return results


def search_openverse(query: str, *, limit: int = 5) -> list[SearchCandidate]:
    """Search Openverse API for open-licensed educational images (CC0/PDM/CC-BY/CC-BY-SA)."""
    clean_q = (query or "").strip()
    if not clean_q:
        return []

    params = {
        "q": clean_q,
        "license": "cc0,pdm,by,by-sa",
        "page_size": max(1, min(limit, 8)),
    }
    try:
        resp = requests.get(
            "https://api.openverse.org/v1/images/",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=SEARCH_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        items = resp.json().get("results") or []
    except Exception as exc:
        logger.debug("Openverse search failed for '%s': %s", clean_q, exc)
        return []

    results: list[SearchCandidate] = []
    for item in items:
        img_url = str(item.get("url") or "").strip()
        if not img_url:
            continue
        lic = str(item.get("license") or "").upper()
        lic_ver = str(item.get("license_version") or "").strip()
        lic_name = f"CC {lic} {lic_ver}".strip() if lic not in {"CC0", "PDM"} else lic
        results.append(
            SearchCandidate(
                provider="openverse",
                original_url=img_url,
                source_page_url=str(item.get("foreign_landing_url") or img_url).strip(),
                source_name=str(item.get("source") or "Openverse").title(),
                title=str(item.get("title") or clean_q)[:160],
                description=str(item.get("title") or "")[:300],
                creator=str(item.get("creator") or "")[:120],
                license_name=lic_name,
                license_url=str(item.get("license_url") or "").strip(),
                usage_terms=lic_name,
                width=int(item.get("width") or 0),
                height=int(item.get("height") or 0),
                mime_type="image/jpeg",
                is_svg=img_url.lower().endswith(".svg"),
            )
        )
    return results


def search_bing_images(query: str, *, limit: int = 5) -> list[SearchCandidate]:
    """Optional Bing Image Search API filtered to Creative Commons/Public Domain if key is set."""
    api_key = os.environ.get("BING_IMAGE_SEARCH_KEY", "").strip()
    if not api_key or not (query or "").strip():
        return []

    try:
        resp = requests.get(
            "https://api.bing.microsoft.com/v7.0/images/search",
            params={
                "q": query.strip(),
                "count": max(1, min(limit, 8)),
                "license": "ShareCommercially",
                "safeSearch": "Strict",
            },
            headers={"Ocp-Apim-Subscription-Key": api_key, "User-Agent": USER_AGENT},
            timeout=SEARCH_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        values = resp.json().get("value") or []
    except Exception as exc:
        logger.warning("Bing Image Search failed for '%s': %s", query, exc)
        return []

    results: list[SearchCandidate] = []
    for item in values:
        content_url = str(item.get("contentUrl") or "").strip()
        host_url = str(item.get("hostPageUrl") or content_url).strip()
        if not content_url:
            continue
        results.append(
            SearchCandidate(
                provider="bing_images",
                original_url=content_url,
                source_page_url=host_url,
                source_name=str(item.get("hostPageDomainFriendlyName") or "Bing Educational Search"),
                title=str(item.get("name") or query)[:160],
                description=str(item.get("name") or "")[:300],
                creator="",
                license_name="CC BY (ShareCommercially)",
                license_url="",
                usage_terms="Creative Commons ShareCommercially filter",
                width=int(item.get("width") or 0),
                height=int(item.get("height") or 0),
                mime_type=f"image/{str(item.get('encodingFormat') or 'jpeg').lower()}",
                is_svg=False,
            )
        )
    return results


def _simplify_query(query: str) -> str:
    stop = {"educational", "diagram", "schematic", "illustration", "the", "and", "of", "in", "for", "with", "vs"}
    words = [w for w in re.findall(r"[a-zA-Z0-9]+", query or "") if w.lower() not in stop]
    return " ".join(words[:5]).strip()


def search_educational_images(query: str, *, limit: int = 6) -> list[SearchCandidate]:
    """Search configured educational image providers and deduplicate candidate URLs."""
    candidates: list[SearchCandidate] = []
    seen_urls: set[str] = set()

    queries_to_try = [query.strip()]
    simplified = _simplify_query(query)
    if simplified and simplified.lower() != query.strip().lower():
        queries_to_try.append(simplified)

    for q_idx, active_q in enumerate(queries_to_try):
        if not active_q:
            continue
        for provider_fn in (search_wikimedia_commons, search_openverse, search_bing_images):
            if len(candidates) >= limit:
                break
            for cand in provider_fn(active_q, limit=limit):
                if cand.original_url and cand.original_url not in seen_urls:
                    seen_urls.add(cand.original_url)
                    candidates.append(cand)
        if candidates or q_idx > 0:
            break
    return candidates
