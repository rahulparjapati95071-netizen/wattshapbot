"""End-to-end educational visual research, fallback diagramming, and inline PDF placement pipeline."""

from __future__ import annotations

import base64
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import logging
import time
from typing import Callable

from diagram_renderer import render_diagram
from image_research.chapter_detector import detect_subject_and_chapter
from image_research.image_cache import ImageAssetCache
from image_research.image_download import download_image_bytes
from image_research.image_license import format_attribution_text, verify_image_license
from image_research.image_ranker import GeminiVisionVerifier, VisionVerifier, rank_image_candidate
from image_research.image_relevance import (
    RELEVANCE_ACCEPTABLE_THRESHOLD,
    RELEVANCE_GOOD_THRESHOLD,
    score_image_relevance,
)
from image_research.image_search import search_educational_images
from image_research.image_validation import validate_image_bytes
from image_research.image_validator import compute_image_sha256, overlay_diagram_labels
from image_research.types import ImageAsset, SearchCandidate, SubjectChapterInfo, VisualPlanItem
from image_research.visual_planner import build_visual_content_plan
from pdf_templates import (
    BulletBlock,
    ContentBlock,
    DefinitionBlock,
    DiagramBlock,
    FormulaBlock,
    ParagraphBlock,
    ReactionBlock,
    StudyDocument,
    StudySection,
    TableBlock,
    TimelineBlock,
)

logger = logging.getLogger("study_coach_bot.visual_pipeline")

DEFAULT_RESEARCH_TIME_BUDGET_SECONDS = 90.0


def _bytes_to_data_uri(data: bytes, mime_type: str) -> str:
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{mime_type};base64,{b64}"


def _build_generated_asset(
    plan_item: VisualPlanItem,
    chapter_info: SubjectChapterInfo,
    *,
    required_labels: tuple[str, ...] = (),
    allow_ai_illustration: bool = False,
) -> ImageAsset | None:
    """Try building an original procedural SVG/Matplotlib diagram (or labeled AI illustration) for `plan_item`."""
    key = plan_item.fallback_diagram_key or plan_item.concept
    # Do not replace archival historical photographs with a generic 3-box concept flow diagram
    render_labels = () if (plan_item.image_type in ("photograph", "illustration", "map") and not plan_item.fallback_diagram_key) else required_labels
    rendered = render_diagram(
        diagram_key=key,
        title=plan_item.concept,
        caption=plan_item.caption or plan_item.concept,
        labels=render_labels,
    )
    if rendered is not None:
        mime = "image/svg+xml" if rendered.is_svg else "image/png"
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        aid = hashlib.sha256(f"gen::{chapter_info.chapter}::{plan_item.concept}".encode("utf-8")).hexdigest()[:12]
        return ImageAsset(
            asset_id=f"gen_{aid}",
            local_path="",
            original_url="",
            source_page_url="",
            source_name="CBSE Class 10 AI Study Coach (Original Educational Illustration)",
            title=plan_item.concept,
            creator="CBSE Class 10 AI Study Coach Diagram Engine",
            license_name="Original Generated Educational Diagram",
            license_url="",
            attribution_text="Original Educational Illustration (Generated for NCERT Study Notes)",
            access_date=today,
            mime_type=mime,
            width=520,
            height=int(round(520 / max(0.3, rendered.aspect_ratio))),
            file_size=len(rendered.data),
            subject=chapter_info.subject,
            chapter=chapter_info.chapter,
            concept=plan_item.concept,
            relevance_score=95,
            validation_status="generated",
            origin_type="generated_diagram",
            caption=rendered.caption or plan_item.caption or plan_item.concept,
            labels=tuple(required_labels),
            data_bytes=rendered.data,
        )

    if allow_ai_illustration:
        try:
            from coach_client import CoachSettings, generate_study_image

            raw_img, mime, engine = generate_study_image(plan_item.search_query or plan_item.concept, CoachSettings.from_env())
            labeled = overlay_diagram_labels(raw_img, title=plan_item.concept, labels=required_labels)
            out_mime = "image/png" if (required_labels and labeled != raw_img) else mime
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            aid = compute_image_sha256(labeled)[:12]
            return ImageAsset(
                asset_id=f"ai_{aid}",
                local_path="",
                original_url="",
                source_page_url="",
                source_name=f"CBSE Study Coach ({engine})",
                title=plan_item.concept,
                creator=engine,
                license_name="Original Generated Educational Illustration",
                license_url="",
                attribution_text=f"AI Illustration ({engine}) with verified key labels",
                access_date=today,
                mime_type=out_mime,
                width=800,
                height=600,
                file_size=len(labeled),
                subject=chapter_info.subject,
                chapter=chapter_info.chapter,
                concept=plan_item.concept,
                relevance_score=80,
                validation_status="generated",
                origin_type="generated_diagram",
                caption=plan_item.caption or plan_item.concept,
                labels=tuple(required_labels),
                data_bytes=labeled,
            )
        except Exception:
            logger.debug("AI illustration fallback skipped for '%s'", plan_item.concept, exc_info=True)
    return None


def research_visual_for_plan_item(
    plan_item: VisualPlanItem,
    chapter_info: SubjectChapterInfo,
    *,
    enable_web_search: bool = True,
    cache: ImageAssetCache | None = None,
    search_fn: Callable[[str], list[SearchCandidate]] | None = None,
    download_fn: Callable[[str], tuple[bytes, str] | None] | None = None,
    vision_verifier: VisionVerifier | None = None,
    allow_ai_illustration: bool = False,
    required_labels: tuple[str, ...] = (),
) -> ImageAsset | None:
    """Resolve a single VisualPlanItem via cache, verified web search, Vision AI check, or diagram fallback."""
    active_cache = cache or ImageAssetCache()
    if plan_item.allow_web_search and not plan_item.prefer_generated_diagram:
        cached = active_cache.get(chapter_info.subject, chapter_info.chapter, plan_item.concept)
        if cached is not None:
            return cached

    if plan_item.prefer_generated_diagram or not plan_item.allow_web_search or not enable_web_search:
        gen_asset = _build_generated_asset(
            plan_item,
            chapter_info,
            required_labels=required_labels,
            allow_ai_illustration=allow_ai_illustration,
        )
        if gen_asset is not None:
            return gen_asset
        if not plan_item.allow_web_search or not enable_web_search:
            return None

    do_search = search_fn or (lambda q: search_educational_images(q, limit=6))
    do_download = download_fn or download_image_bytes
    verifier = vision_verifier if vision_verifier is not None else GeminiVisionVerifier()

    candidates = do_search(plan_item.search_query)
    scored_candidates: list[tuple[int, SearchCandidate]] = []
    for cand in candidates:
        lic = verify_image_license(cand.license_name, cand.license_url, cand.usage_terms)
        if not lic.allowed:
            continue
        pre_score = score_image_relevance(cand, plan_item, chapter_info, validation=None)
        if pre_score < 45:
            continue
        scored_candidates.append((pre_score, cand))

    scored_candidates.sort(key=lambda item: item[0], reverse=True)
    best_fallback_asset: ImageAsset | None = None
    seen_hashes: set[str] = set()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for _pre_score, cand in scored_candidates[:3]:
        lic = verify_image_license(cand.license_name, cand.license_url, cand.usage_terms)

        dl = do_download(cand.original_url)
        if dl is None:
            continue
        raw_bytes, dl_mime = dl

        val = validate_image_bytes(
            raw_bytes,
            mime_hint=dl_mime or cand.mime_type,
            url=cand.original_url,
            title=cand.title,
            description=cand.description,
        )
        if not val.ok:
            continue

        img_hash = compute_image_sha256(val.normalized_bytes)
        if img_hash in seen_hashes:
            continue
        seen_hashes.add(img_hash)

        vis_res = verifier.verify(
            val.normalized_bytes,
            val.mime_type,
            topic=plan_item.concept,
            subject=chapter_info.subject,
            required_labels=required_labels,
        )
        ok_rank, final_score, _reason = rank_image_candidate(
            cand,
            plan_item,
            chapter_info,
            val,
            vision_result=vis_res,
        )
        if not ok_rank or final_score < RELEVANCE_ACCEPTABLE_THRESHOLD:
            continue

        aid = img_hash[:14]
        attr = format_attribution_text(
            source_name=cand.source_name,
            creator=cand.creator,
            license_name=lic.normalized_license,
            source_page_url=cand.source_page_url,
            access_date=today,
        )
        asset = ImageAsset(
            asset_id=f"web_{aid}",
            local_path="",
            original_url=cand.original_url,
            source_page_url=cand.source_page_url,
            source_name=cand.source_name,
            title=cand.title or plan_item.concept,
            creator=cand.creator,
            license_name=lic.normalized_license,
            license_url=cand.license_url,
            attribution_text=attr,
            access_date=today,
            mime_type=val.mime_type,
            width=val.width,
            height=val.height,
            file_size=val.file_size,
            subject=chapter_info.subject,
            chapter=chapter_info.chapter,
            concept=plan_item.concept,
            relevance_score=final_score,
            validation_status="approved",
            origin_type="web_verified",
            caption=plan_item.caption or cand.title or plan_item.concept,
            labels=tuple(required_labels),
            data_bytes=val.normalized_bytes,
        )

        if final_score >= RELEVANCE_GOOD_THRESHOLD:
            return active_cache.put(asset)

        if best_fallback_asset is None or final_score > best_fallback_asset.relevance_score:
            best_fallback_asset = asset

    if best_fallback_asset is not None:
        return active_cache.put(best_fallback_asset)

    # Academic & technical fallback to original generated diagram (or labeled AI illustration)
    return _build_generated_asset(
        plan_item,
        chapter_info,
        required_labels=required_labels,
        allow_ai_illustration=allow_ai_illustration,
    )


def _asset_to_diagram_block(asset: ImageAsset, plan_item: VisualPlanItem) -> DiagramBlock:
    data_uri = _bytes_to_data_uri(asset.data_bytes, asset.mime_type) if asset.data_bytes else ""
    return DiagramBlock(
        title=plan_item.concept,
        diagram_key=plan_item.fallback_diagram_key or plan_item.concept,
        caption=asset.caption or plan_item.caption or asset.title,
        labels=list(asset.labels),
        image_data_uri=data_uri,
        source_name=asset.source_name,
        creator=asset.creator,
        license_name=asset.license_name,
        source_url=asset.source_page_url or asset.original_url,
        access_date=asset.access_date,
        origin_type=asset.origin_type,
        relevance_score=asset.relevance_score,
    )


def _find_matching_diagram_idx(blocks: list[ContentBlock], plan_item: VisualPlanItem) -> int | None:
    fb = (plan_item.fallback_diagram_key or "").lower()
    concept_low = plan_item.concept.lower()
    for i, blk in enumerate(blocks):
        if not isinstance(blk, DiagramBlock):
            continue
        b_key = (blk.diagram_key or "").lower()
        b_title = (blk.title or "").lower()
        if (fb and (fb in b_key or fb in b_title)) or concept_low in b_title or b_title in concept_low:
            return i
    return None


def _insert_block_near_explanation(blocks: list[ContentBlock], new_block: DiagramBlock) -> list[ContentBlock]:
    """Place a DiagramBlock after the first explanatory block (and after any prior inserted DiagramBlock)."""
    out = list(blocks)
    insert_at = len(out)
    for idx, blk in enumerate(out):
        if isinstance(blk, (ParagraphBlock, DefinitionBlock, FormulaBlock, ReactionBlock, TimelineBlock, BulletBlock)):
            insert_at = idx + 1
            while insert_at < len(out) and isinstance(out[insert_at], DiagramBlock):
                insert_at += 1
            break
    out.insert(insert_at, new_block)
    return out


def enrich_study_document_with_visuals(
    doc: StudyDocument,
    *,
    topic: str = "",
    enable_web_search: bool = True,
    time_budget_seconds: float = DEFAULT_RESEARCH_TIME_BUDGET_SECONDS,
    cache: ImageAssetCache | None = None,
    search_fn: Callable[[str], list[SearchCandidate]] | None = None,
    download_fn: Callable[[str], tuple[bytes, str] | None] | None = None,
    vision_verifier: VisionVerifier | None = None,
    allow_ai_illustration: bool = False,
) -> tuple[StudyDocument, list[ImageAsset]]:
    """Plan, research, validate, and place educational images inline inside a StudyDocument."""
    if not doc.sections:
        return doc, []

    info = detect_subject_and_chapter(topic or doc.title, doc)
    plan = build_visual_content_plan(info, doc)
    if not plan:
        return doc, []

    started = time.monotonic()
    resolved_assets: list[ImageAsset] = []
    updated_sections = [StudySection(sec.heading, list(sec.blocks)) for sec in doc.sections]

    for sec_idx, plan_item in plan:
        allow_web_now = enable_web_search and ((time.monotonic() - started) < time_budget_seconds)
        try:
            asset = research_visual_for_plan_item(
                plan_item,
                info,
                enable_web_search=allow_web_now,
                cache=cache,
                search_fn=search_fn,
                download_fn=download_fn,
                vision_verifier=vision_verifier,
                allow_ai_illustration=allow_ai_illustration,
            )
        except Exception as exc:
            logger.warning("Visual research skipped for '%s': %s", plan_item.concept, exc)
            asset = _build_generated_asset(plan_item, info)

        if asset is None:
            continue

        resolved_assets.append(asset)
        target_sec = updated_sections[min(sec_idx, len(updated_sections) - 1)]
        diag_blk = _asset_to_diagram_block(asset, plan_item)

        existing_idx = _find_matching_diagram_idx(target_sec.blocks, plan_item)
        if existing_idx is not None:
            existing = target_sec.blocks[existing_idx]
            assert isinstance(existing, DiagramBlock)
            # Only overwrite if existing block has no raster image yet
            if not existing.image_data_uri:
                target_sec.blocks[existing_idx] = replace(
                    diag_blk,
                    title=existing.title or diag_blk.title,
                    caption=existing.caption or diag_blk.caption,
                    labels=existing.labels or diag_blk.labels,
                )
        else:
            # Check if another content section already holds a placeholder for this same visual
            placed_elsewhere = False
            for other_sec in updated_sections:
                other_idx = _find_matching_diagram_idx(other_sec.blocks, plan_item)
                if other_idx is not None:
                    existing = other_sec.blocks[other_idx]
                    assert isinstance(existing, DiagramBlock)
                    if not existing.image_data_uri:
                        other_sec.blocks[other_idx] = replace(
                            diag_blk,
                            title=existing.title or diag_blk.title,
                            caption=existing.caption or diag_blk.caption,
                            labels=existing.labels or diag_blk.labels,
                        )
                    placed_elsewhere = True
                    break
            if not placed_elsewhere:
                target_sec.blocks = _insert_block_near_explanation(target_sec.blocks, diag_blk)

    # Number all DiagramBlocks sequentially, deduplicate leftovers, and normalize origin badges
    fig_num = 1
    ref_rows: list[list[str]] = []
    seen_diag_titles: set[str] = set()
    seen_diag_uris: set[str] = set()
    for sec in updated_sections:
        numbered_blocks: list[ContentBlock] = []
        for blk in sec.blocks:
            if isinstance(blk, DiagramBlock):
                title_key = (blk.title or blk.diagram_key or "").strip().lower()
                if title_key in {"none", "n/a", "na", "null", "nil", "no diagram"}:
                    continue
                if title_key and title_key in seen_diag_titles:
                    continue
                if blk.image_data_uri and blk.image_data_uri in seen_diag_uris:
                    continue
                if not blk.origin_type and not blk.image_data_uri:
                    # Do not convert un-resolved "(photograph)" or "(map)" placeholders into 3-box concept flowcharts
                    is_photo_placeholder = any(tok in (blk.caption or "").lower() for tok in ("(photograph)", "(map)"))
                    rendered_check = render_diagram(
                        diagram_key=blk.diagram_key,
                        title=blk.title,
                        caption=blk.caption,
                        labels=() if is_photo_placeholder else blk.labels,
                    )
                    if rendered_check is None:
                        continue
                    blk = replace(
                        blk,
                        origin_type="generated_diagram",
                        source_name=blk.source_name or "CBSE Class 10 AI Study Coach (Original Educational Illustration)",
                        license_name=blk.license_name or "Original Generated Educational Diagram",
                    )
                if title_key:
                    seen_diag_titles.add(title_key)
                if blk.image_data_uri:
                    seen_diag_uris.add(blk.image_data_uri)
                numbered = replace(blk, figure_number=fig_num)
                numbered_blocks.append(numbered)
                if numbered.origin_type == "web_verified" and (numbered.source_url or numbered.source_name):
                    src_detail = numbered.source_name or "Verified Source"
                    creator_detail = numbered.creator or "Not specified by source"
                    ref_rows.append([
                        f"Fig. {fig_num}",
                        f"{numbered.title} ({src_detail}; Creator: {creator_detail})",
                        numbered.license_name or "Verified Open License",
                        numbered.source_url or "-",
                    ])
                fig_num += 1
            else:
                numbered_blocks.append(blk)
        sec.blocks = numbered_blocks

    has_ref_section = any("image sources" in s.heading.lower() for s in updated_sections)
    if ref_rows and not has_ref_section:
        updated_sections.append(
            StudySection(
                heading="Image Sources and References",
                blocks=[
                    ParagraphBlock(
                        "All externally sourced educational visuals in this PDF were verified for academic "
                        "relevance, visual clarity, and reuse permission."
                    ),
                    TableBlock(
                        headers=["Fig.", "Visual & Attribution", "License", "Source URL"],
                        rows=ref_rows,
                        caption="External Educational Image Attributions",
                    ),
                ],
            )
        )

    enriched_doc = replace(doc, sections=updated_sections)
    return enriched_doc, resolved_assets
