"""Automated tests for educational image search, licensing, validation, caching, placement, and 11 CBSE chapters."""

from __future__ import annotations

import io
import json
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw
import pymupdf
import pytest

from image_research.chapter_detector import detect_subject_and_chapter
from image_research.image_cache import ImageAssetCache
from image_research.image_download import is_safe_public_url
from image_research.image_license import format_attribution_text, verify_image_license
from image_research.image_relevance import score_image_relevance
from image_research.image_search import search_educational_images, search_wikimedia_commons
from image_research.image_validation import validate_image_bytes
from image_research.pipeline import enrich_study_document_with_visuals
from image_research.types import ImageAsset, SearchCandidate
from image_research.visual_planner import build_visual_content_plan
from pdf_engine.core.generator import build_study_pdf, render_study_document_pdf
from pdf_engine.core.pdf_validator import validate_pdf_bytes
from pdf_templates import DiagramBlock, ParagraphBlock, StudyDocument, StudySection, parse_study_document


def _make_textured_png(width: int = 800, height: int = 480) -> bytes:
    """Create a crisp non-blank PNG diagram with high edge variance for quality tests."""
    img = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    mx, my = max(8, width // 12), max(8, height // 12)
    draw.rectangle([mx, my, width - mx, height - my], outline=(20, 43, 79), width=4)
    draw.ellipse([width // 5, height // 5, width - width // 5, height - height // 5], fill=(219, 234, 254), outline=(37, 99, 235), width=3)
    step = max(12, width // 14)
    for x in range(mx + 4, width - mx - 4, step):
        draw.line([(x, my + 4), (min(width - mx, x + step // 2), height - my - 4)], fill=(13, 148, 136), width=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_textured_jpeg(width: int = 720, height: int = 420) -> bytes:
    img = Image.open(io.BytesIO(_make_textured_png(width, height))).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. Image Search & URL Security Tests
# ---------------------------------------------------------------------------

def test_wikimedia_search_parses_extmetadata_and_deduplicates():
    fake_wiki_resp = {
        "query": {
            "pages": {
                "101": {
                    "title": "File:Human_heart_diagram.svg",
                    "imageinfo": [{
                        "url": "https://upload.wikimedia.org/wikipedia/commons/heart.svg",
                        "thumburl": "https://upload.wikimedia.org/wikipedia/commons/thumb/heart.png",
                        "descriptionurl": "https://commons.wikimedia.org/wiki/File:Human_heart_diagram.svg",
                        "mime": "image/svg+xml",
                        "thumbwidth": 1200,
                        "thumbheight": 800,
                        "extmetadata": {
                            "ObjectName": {"value": "Human heart chambers diagram"},
                            "ImageDescription": {"value": "<p>Labelled diagram of human heart and circulation</p>"},
                            "Artist": {"value": "<a href='#'>ZooFari</a>"},
                            "LicenseShortName": {"value": "CC BY-SA 3.0"},
                            "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/3.0"},
                        },
                    }],
                }
            }
        }
    }

    class _FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return fake_wiki_resp

    with patch("image_research.image_search.requests.get", return_value=_FakeResp()):
        cands = search_wikimedia_commons("human heart labelled diagram", limit=4)
    assert len(cands) == 1
    assert cands[0].creator == "ZooFari"
    assert cands[0].license_name == "CC BY-SA 3.0"
    assert cands[0].mime_type == "image/png"

    # Deduplication across providers
    dup = SearchCandidate(
        provider="openverse",
        original_url="https://upload.wikimedia.org/wikipedia/commons/thumb/heart.png",
        source_page_url="https://commons.wikimedia.org/wiki/File:Human_heart_diagram.svg",
        source_name="Wikimedia Commons",
        title="Duplicate",
        license_name="CC BY-SA 3.0",
    )
    with (
        patch("image_research.image_search.search_wikimedia_commons", return_value=[cands[0]]),
        patch("image_research.image_search.search_openverse", return_value=[dup]),
        patch("image_research.image_search.search_bing_images", return_value=[]),
    ):
        merged = search_educational_images("human heart")
    assert len(merged) == 1


def test_search_provider_unavailable_and_ssrf_url_blocking():
    with patch("image_research.image_search.requests.get", side_effect=RuntimeError("Network down")):
        assert search_wikimedia_commons("nephron diagram") == []

    assert not is_safe_public_url("http://127.0.0.1:8080/secret.png")
    assert not is_safe_public_url("http://169.254.169.254/latest/meta-data/")
    assert not is_safe_public_url("file:///etc/passwd")
    assert is_safe_public_url("https://upload.wikimedia.org/wikipedia/commons/a/ab/test.png")


# ---------------------------------------------------------------------------
# 2. License & Validation Tests
# ---------------------------------------------------------------------------

def test_license_verification_and_attribution_formatting():
    assert verify_image_license("CC BY-SA 4.0").allowed
    assert verify_image_license("Public domain").allowed
    assert verify_image_license("CC0 1.0").allowed
    assert not verify_image_license("").allowed
    assert not verify_image_license("All rights reserved").allowed
    assert not verify_image_license("CC BY-NC-ND 4.0").allowed

    attr = format_attribution_text(
        source_name="Wikimedia Commons",
        creator="Philipp Veit",
        license_name="Public domain",
        source_page_url="https://commons.wikimedia.org/wiki/File:Germania.jpg",
        access_date="2026-12-02",
    )
    assert "Wikimedia Commons" in attr
    assert "Philipp Veit" in attr
    assert "Public domain" in attr


def test_image_validation_all_cases():
    # Valid PNG & JPEG
    png_res = validate_image_bytes(_make_textured_png(800, 480), title="Human Heart Diagram")
    assert png_res.ok and png_res.width == 800

    jpg_res = validate_image_bytes(_make_textured_jpeg(720, 420), title="Germania Painting")
    assert jpg_res.ok and jpg_res.mime_type == "image/jpeg"

    # Valid SVG
    svg_ok = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 260"><rect width="520" height="260" fill="#fff"/></svg>'
    assert validate_image_bytes(svg_ok, mime_hint="image/svg+xml").ok

    # Unsafe SVG with script tag
    svg_xss = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert not validate_image_bytes(svg_xss, mime_hint="image/svg+xml").ok

    # Corrupted image
    assert not validate_image_bytes(b"not an image at all" * 20).ok

    # Unsupported HTML error payload
    assert not validate_image_bytes(b"<html><body>404 Not Found</body></html>" * 10).ok

    # Low resolution (< 360x200)
    assert not validate_image_bytes(_make_textured_png(180, 120)).ok

    # Blank solid image
    blank = Image.new("RGB", (600, 400), (245, 245, 245))
    buf = io.BytesIO()
    blank.save(buf, format="PNG")
    assert not validate_image_bytes(buf.getvalue()).ok

    # Watermarked stock preview URL
    assert not validate_image_bytes(
        _make_textured_png(800, 480),
        url="https://www.shutterstock.com/preview/heart-123.jpg",
    ).ok


# ---------------------------------------------------------------------------
# 3. Relevance Scoring & Caching Tests
# ---------------------------------------------------------------------------

def test_relevance_scoring_and_cache(tmp_path):
    info = detect_subject_and_chapter("Life Processes")
    plan_items = build_visual_content_plan(
        info,
        StudyDocument("Life Processes", "Science", "Study Notes", sections=[StudySection("1. Transportation", [])]),
    )
    heart_plan = next(item for _, item in plan_items if "heart" in item.concept.lower())

    good_cand = SearchCandidate(
        provider="wikimedia_commons",
        original_url="https://upload.wikimedia.org/commons/heart_diagram.png",
        source_page_url="https://commons.wikimedia.org/wiki/File:Heart.png",
        source_name="Wikimedia Commons",
        title="Human heart chambers blood circulation labelled diagram",
        description="Biology diagram of human heart double circulation atrium and ventricle",
        creator="Wikimedia Author",
        license_name="CC BY-SA 4.0",
        width=1000,
        height=700,
        mime_type="image/png",
    )
    good_val = validate_image_bytes(_make_textured_png(1000, 700))
    score_good = score_image_relevance(good_cand, heart_plan, info, validation=good_val)
    assert score_good >= 75

    bad_cand = SearchCandidate(
        provider="openverse",
        original_url="https://example.com/cat_selfie.jpg",
        source_page_url="https://example.com/cat",
        source_name="Openverse",
        title="Cute kitten sleeping on sofa meme",
        license_name="CC0",
        width=800,
        height=600,
    )
    assert score_image_relevance(bad_cand, heart_plan, info) < 60

    non_english_cand = SearchCandidate(
        provider="wikimedia_commons",
        original_url="https://upload.wikimedia.org/commons/thumb/Digestive_system_diagram_bn.svg/1200px-Digestive_system_diagram_bn.svg.png",
        source_page_url="https://commons.wikimedia.org/wiki/File:Digestive_system_diagram_bn.svg",
        source_name="Wikimedia Commons",
        title="Human digestive system diagram",
        license_name="CC BY-SA 4.0",
        width=1200,
        height=900,
    )
    assert score_image_relevance(non_english_cand, heart_plan, info) < 60

    # Cache stores and reuses valid asset, rejects asset missing license/source
    cache = ImageAssetCache(cache_dir=tmp_path)
    asset = ImageAsset(
        asset_id="web_1",
        local_path="",
        original_url=good_cand.original_url,
        source_page_url=good_cand.source_page_url,
        source_name="Wikimedia Commons",
        title=good_cand.title,
        creator="Wikimedia Author",
        license_name="CC BY-SA 4.0",
        license_url="",
        attribution_text="Source: Wikimedia Commons",
        access_date="2026-12-02",
        mime_type="image/png",
        width=1000,
        height=700,
        file_size=len(good_val.normalized_bytes),
        subject="Science",
        chapter="Life Processes",
        concept=heart_plan.concept,
        relevance_score=score_good,
        validation_status="approved",
        origin_type="web_verified",
        data_bytes=good_val.normalized_bytes,
    )
    cache.put(asset)
    hit = cache.get("Science", "Life Processes", heart_plan.concept)
    assert hit is not None and hit.data_bytes == good_val.normalized_bytes

    no_license_asset = ImageAsset(**{**asset.__dict__, "license_name": "", "concept": "NoLicense"})
    cache.put(no_license_asset)
    assert cache.get("Science", "Life Processes", "NoLicense") is None


# ---------------------------------------------------------------------------
# 4. Inline Placement, Web-Verified Embedding, Attribution & Math Rule Tests
# ---------------------------------------------------------------------------

def test_inline_placement_and_sources_reference_section(tmp_path):
    png_bytes = _make_textured_png(900, 560)
    cand = SearchCandidate(
        provider="wikimedia_commons",
        original_url="https://upload.wikimedia.org/commons/germania_1848.png",
        source_page_url="https://commons.wikimedia.org/wiki/File:Germania_1848.png",
        source_name="Wikimedia Commons",
        title="Germania Philipp Veit 1848 painting allegory nationalism",
        description="1848 historical painting of Germania allegory in Rise of Nationalism in Europe",
        creator="Philipp Veit",
        license_name="Public domain",
        width=900,
        height=560,
        mime_type="image/png",
    )

    doc = StudyDocument(
        title="The Rise of Nationalism in Europe",
        subject="Social Science",
        sub_discipline="History",
        document_type="Study Notes",
        sections=[
            StudySection("1. French Revolution", [ParagraphBlock("The French Revolution of 1789 introduced collective identity.")]),
            StudySection("2. Visualising the Nation: Marianne and Germania", [ParagraphBlock("Artists personified nations as female allegories.")]),
        ],
    )

    cache = ImageAssetCache(cache_dir=tmp_path)
    enriched, assets = enrich_study_document_with_visuals(
        doc,
        topic="The Rise of Nationalism in Europe",
        enable_web_search=True,
        cache=cache,
        search_fn=lambda q: [cand] if "germania" in q.lower() else [],
        download_fn=lambda url: (png_bytes, "image/png"),
    )

    assert any(a.origin_type == "web_verified" for a in assets)
    # Germania diagram must be inside Section 2 ("Visualising the Nation"), NOT at the end of Section 1
    sec2_diags = [b for b in enriched.sections[1].blocks if isinstance(b, DiagramBlock)]
    assert sec2_diags, "Expected Germania visual placed inline inside Section 2"
    assert sec2_diags[0].creator == "Philipp Veit"
    assert sec2_diags[0].source_name == "Wikimedia Commons"

    # Must include Image Sources and References section
    assert any("image sources" in s.heading.lower() for s in enriched.sections)

    pdf_bytes, _ = render_study_document_pdf(enriched, validate=True, enrich_visuals=False)
    report = validate_pdf_bytes(pdf_bytes)
    assert report.ok, f"Validation failed: {report.errors}"

    pdf_doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    full_txt = "\n".join(p.get_text("text") for p in pdf_doc)
    assert "Philipp Veit" in full_txt
    assert "Image Sources and References" in full_txt
    assert "Figure 1." in full_txt
    pdf_doc.close()


def test_critical_mathematics_rule_skips_web_search_for_specific_problem():
    info = detect_subject_and_chapter("In the given figure, DE || BC, AD = 3 cm, DB = 6 cm, find AE")
    assert info.is_math_problem_specific
    doc = StudyDocument(
        title="Triangles Question Solution",
        subject="Mathematics",
        document_type="Question Bank",
        sections=[StudySection("1. Solution", [ParagraphBlock("Given DE parallel to BC in triangle ABC.")])],
    )
    assert build_visual_content_plan(info, doc) == []


# ---------------------------------------------------------------------------
# 5. Subject-Specific Regression Tests (All 11 Chapters from Section 15)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("chapter_title", "subject", "sub_disc", "section_heading", "section_text", "expected_diag_snippet"),
    [
        ("Mathematics — Triangles", "Mathematics", "Geometry", "1. Basic Proportionality Theorem (Thales)", "If DE is parallel to BC in triangle ABC, then AD/DB = AE/EC.", "Figure 1"),
        ("Mathematics — Statistics", "Mathematics", "Statistics & Probability", "1. Mean, Median and Mode of Grouped Data", "Modal class and cumulative frequency ogive help find median and mode.", "Figure 1"),
        ("Science — Life Processes", "Science", "Biology", "1. Nutrition, Respiration, Transportation and Excretion", "Photosynthesis, human digestive system, heart, and nephron maintain life.", "Figure 1"),
        ("Science — Electricity", "Science", "Physics", "1. Ohm's Law and Circuits", "Current I is proportional to potential difference V across a resistor R.", "Figure 1"),
        ("Science — Chemical Reactions and Equations", "Science", "Chemistry", "1. Electrolytic Decomposition", "Electrolysis of water decomposes H2O into H2 and O2 in a 2:1 ratio.", "Figure 1"),
        ("History — The Rise of Nationalism in Europe", "Social Science", "History", "1. Visualising the Nation: Marianne and Germania", "Allegories such as Marianne and Germania symbolised the nation.", "Figure 1"),
        ("Geography — Resources and Development", "Social Science", "Geography", "1. Soil Classification in India", "Alluvial, Black, Red, Laterite, and Arid soils differ by region and fertility.", "Figure 1"),
        ("Political Science — Power Sharing", "Social Science", "Political Science", "1. Forms of Power Sharing", "Horizontal power sharing divides authority across Legislature, Executive, and Judiciary.", "Figure 1"),
        ("Economics — Development", "Social Science", "Economics", "1. Income and Human Development Indicators", "HDI evaluates Per Capita Income, Health, and Education indicators.", "Figure 1"),
        ("English — A Letter to God (First Flight)", "English", "First Flight", "1. Chapter Summary & Themes", "Lencho writes a letter to God after hailstones destroy his crops.", "Lencho"),
        ("Hindi — नेताजी का चश्मा (क्षितिज)", "Hindi", "क्षितिज (Kshitij)", "1. पाठ का सारांश", "नेताजी का चश्मा पाठ में हालदार साहब और कैप्टन चश्मेवाले की देशभक्ति का वर्णन है।", "नेताजी"),
    ],
)
def test_eleven_cbse_chapter_regressions(
    chapter_title,
    subject,
    sub_disc,
    section_heading,
    section_text,
    expected_diag_snippet,
):
    payload = json.dumps(
        {
            "title": chapter_title,
            "subject": subject,
            "sub_discipline": sub_disc,
            "document_type": "Study Notes",
            "overview": f"CBSE Class 10 NCERT study notes for {chapter_title}.",
            "sections": [
                {
                    "heading": section_heading,
                    "blocks": [
                        {"type": "paragraph", "text": section_text},
                    ],
                }
            ],
        },
        ensure_ascii=False,
    )
    pdf_bytes, filename = build_study_pdf(
        chapter_title,
        payload,
        validate=True,
        enrich_visuals=True,
        enable_web_search=False,  # Offline deterministic fallback regression
    )
    assert filename.endswith(".pdf")
    report = validate_pdf_bytes(pdf_bytes)
    assert report.ok, f"{chapter_title} failed validation: {report.errors}"
    assert report.page_count >= 3

    pdf_doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    full_txt = "\n".join(p.get_text("text") for p in pdf_doc)
    assert expected_diag_snippet in full_txt, f"Expected {expected_diag_snippet!r} in {chapter_title}"
    pdf_doc.close()


def test_coach_client_generate_study_pdf_progress_and_web_enrichment(tmp_path):
    from coach_client import CoachSettings, generate_study_pdf
    from telegram_bot import extract_telegram_event, handle_telegram_event

    sample_json = json.dumps(
        {
            "title": "CBSE Class 10 Science — Life Processes",
            "subject": "Science",
            "sub_discipline": "Biology",
            "document_type": "Study Notes",
            "overview": "Key biological maintenance processes in Class 10 NCERT.",
            "sections": [
                {
                    "heading": "1. Excretion & Nephron",
                    "blocks": [
                        {"type": "paragraph", "text": "Each kidney contains about one million nephrons that filter urea."},
                    ],
                }
            ],
        }
    )
    png_bytes = _make_textured_png(860, 520)
    cand = SearchCandidate(
        provider="wikimedia_commons",
        original_url="https://upload.wikimedia.org/commons/nephron_diagram.png",
        source_page_url="https://commons.wikimedia.org/wiki/File:Nephron.png",
        source_name="Wikimedia Commons",
        title="Kidney nephron labelled biology diagram",
        description="Structure of a nephron showing glomerulus, Bowman's capsule, and collecting duct.",
        creator="Holly Fischer",
        license_name="CC BY 3.0",
        width=860,
        height=520,
        mime_type="image/png",
    )

    progress_msgs: list[str] = []
    settings = CoachSettings(api_base="https://example.com", web_app_url="https://example.com", gemini_api_key="fake")
    with (
        patch("coach_client._call_gemini", return_value=sample_json),
        patch("image_research.pipeline.ImageAssetCache", return_value=ImageAssetCache(cache_dir=tmp_path)),
        patch("image_research.pipeline.search_educational_images", return_value=[cand]),
        patch("image_research.pipeline.download_image_bytes", return_value=(png_bytes, "image/png")),
    ):
        pdf_bytes, fname = generate_study_pdf(
            "Life Processes",
            settings,
            progress_callback=progress_msgs.append,
            enable_web_search=True,
        )

    assert fname.endswith(".pdf")
    assert len(progress_msgs) == 3
    report = validate_pdf_bytes(pdf_bytes)
    assert report.ok, f"End-to-end PDF validation failed: {report.errors}"

    pdf_doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    full_txt = "\n".join(p.get_text("text") for p in pdf_doc)
    assert "Holly Fischer" in full_txt
    assert "Image Sources and References" in full_txt
    pdf_doc.close()

    # Verify Telegram end-to-end PDF delivery + progress cleanup
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot._send_or_update_progress", return_value=777) as mock_prog,
        patch("telegram_bot._delete_message_quietly") as mock_del,
        patch("telegram_bot.send_telegram_document") as mock_doc,
        patch("coach_client._call_gemini", return_value=sample_json),
        patch("image_research.pipeline.ImageAssetCache", return_value=ImageAssetCache(cache_dir=tmp_path)),
        patch("image_research.pipeline.search_educational_images", return_value=[cand]),
        patch("image_research.pipeline.download_image_bytes", return_value=(png_bytes, "image/png")),
    ):
        evt = extract_telegram_event({"message": {"chat": {"id": 999}, "text": "/pdf Life Processes"}})
        assert evt is not None
        handle_telegram_event(evt, bot_token="fake_token")
        mock_doc.assert_called_once()
        assert mock_doc.call_args.args[2].startswith(b"%PDF-")
        assert mock_prog.call_count >= 1
        mock_del.assert_called_once()

