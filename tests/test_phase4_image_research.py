"""Phase 4 tests: web image search, licence gating, Vision AI rejection, DB caching, and inline PDF integration."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw
from sqlalchemy import select

from database.models import EducationalImage
from database.session import get_db_session, init_database, reset_engine
from image_research.image_cache import ImageAssetCache
from image_research.image_ranker import VisionVerificationResult
from image_research.image_validator import compute_image_sha256, overlay_diagram_labels
from image_research.pipeline import enrich_study_document_with_visuals
from image_research.types import SearchCandidate
from pdf_engine.pdf_builder import render_study_document_pdf
from pdf_engine.pdf_quality_check import validate_pdf_bytes
from pdf_templates import DiagramBlock, ParagraphBlock, StudyDocument, StudySection


def _make_sample_diagram_png(color: tuple[int, int, int] = (230, 240, 255)) -> bytes:
    img = Image.new("RGB", (640, 420), color)
    draw = ImageDraw.Draw(img)
    for x in range(40, 600, 40):
        draw.line([(x, 40), (x, 380)], fill=(190, 205, 225), width=1)
    for y in range(40, 390, 40):
        draw.line([(40, y), (600, y)], fill=(190, 205, 225), width=1)
    draw.rectangle([80, 70, 560, 350], outline=(20, 43, 79), width=4)
    draw.ellipse([220, 120, 420, 300], fill=(220, 38, 38), outline=(20, 43, 79), width=3)
    draw.line([(120, 210), (220, 210)], fill=(37, 99, 235), width=5)
    draw.text((250, 195), "LEFT VENTRICLE / AORTA", fill=(255, 255, 255))
    draw.text((95, 85), "HUMAN HEART CHAMBERS", fill=(20, 43, 79))
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


class _FakeVisionVerifier:
    """Rejects skeleton images and approves heart/photosynthesis diagrams."""

    def verify(self, image_bytes: bytes, mime_type: str, *, topic: str, subject: str, required_labels=()):
        with Image.open(io.BytesIO(image_bytes)) as img:
            bg = img.convert("RGB").getpixel((0, 0))
        if bg == (245, 245, 240):
            return VisionVerificationResult(
                approved=False,
                relevance_score=10,
                scientific_correct=False,
                reason="Image shows human skeleton, not human heart.",
            )
        return VisionVerificationResult(approved=True, relevance_score=92, scientific_correct=True, reason="Verified diagram")


_SKELETON_BYTES = _make_sample_diagram_png((245, 245, 240))
_HEART_BYTES = _make_sample_diagram_png((255, 235, 235))


def test_vision_ai_rejects_off_topic_image_and_integrates_verified_image_inline_into_pdf(tmp_path: Path, monkeypatch):
    db_url = f"sqlite:///{(tmp_path / 'images.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    reset_engine()
    init_database(db_url)

    doc = StudyDocument(
        title="CBSE Class 10 Science - Life Processes",
        subject="Science",
        sub_discipline="Biology",
        document_type="Study Notes",
        overview="Maintenance processes in living organisms.",
        sections=[
            StudySection(
                heading="1. Transportation and Human Heart",
                blocks=[
                    ParagraphBlock(
                        "The human heart has four chambers (two atria and two ventricles) to prevent oxygenated "
                        "and deoxygenated blood from mixing."
                    ),
                ],
            )
        ],
    )

    candidates = [
        # Copyrighted image -> must be rejected by license gate
        SearchCandidate(
            provider="openverse",
            original_url="https://example.com/restricted.png",
            source_page_url="https://example.com/restricted",
            source_name="Openverse",
            title="Human Heart Chambers Diagram",
            license_name="All Rights Reserved",
            width=800,
            height=600,
        ),
        # Open-licensed but wrong subject (skeleton) -> must be rejected by Vision AI
        SearchCandidate(
            provider="wikimedia_commons",
            original_url="https://commons.wikimedia.org/skeleton.png",
            source_page_url="https://commons.wikimedia.org/wiki/File:Skeleton.png",
            source_name="Wikimedia Commons",
            title="Human heart chambers circulation skeleton diagram",
            license_name="CC BY-SA 4.0",
            width=800,
            height=600,
        ),
        # Correct open-licensed Human Heart diagram -> must pass Vision AI & be embedded inline
        SearchCandidate(
            provider="wikimedia_commons",
            original_url="https://commons.wikimedia.org/heart.png",
            source_page_url="https://commons.wikimedia.org/wiki/File:Human_Heart.png",
            source_name="Wikimedia Commons",
            title="Human Heart Double Circulation Diagram",
            creator="OpenSci Illustrator",
            license_name="CC BY 4.0",
            license_url="https://creativecommons.org/licenses/by/4.0/",
            width=800,
            height=600,
        ),
    ]

    def _fake_download(url: str):
        if "skeleton" in url:
            return _SKELETON_BYTES, "image/png"
        if "heart" in url:
            return _HEART_BYTES, "image/png"
        return None

    cache = ImageAssetCache(cache_dir=tmp_path / "img_cache")
    enriched_doc, assets = enrich_study_document_with_visuals(
        doc,
        topic="Life Processes",
        enable_web_search=True,
        cache=cache,
        search_fn=lambda _q: candidates,
        download_fn=_fake_download,
        vision_verifier=_FakeVisionVerifier(),
    )

    assert len(assets) >= 1
    assert any(a.origin_type == "web_verified" and a.creator == "OpenSci Illustrator" for a in assets)

    # Image must be embedded inside Section 1 right next to explanation, plus Attribution section at end
    sec1_diagrams = [b for b in enriched_doc.sections[0].blocks if isinstance(b, DiagramBlock)]
    assert len(sec1_diagrams) >= 1
    assert any("Image Sources and References" in s.heading for s in enriched_doc.sections)

    # DB metadata persisted cleanly with SHA-256 hash of normalized stored bytes
    web_asset = next(a for a in assets if a.origin_type == "web_verified")
    with get_db_session(db_url) as session:
        rows = list(session.scalars(select(EducationalImage)))
        assert len(rows) >= 1
        assert rows[0].licence == "CC BY 4.0"
        assert rows[0].image_hash == compute_image_sha256(web_asset.data_bytes)

    # Render full A4 PDF & validate with PyMuPDF
    pdf_bytes, filename = render_study_document_pdf(enriched_doc, validate=True, enrich_visuals=False)
    assert filename.endswith(".pdf")
    qa = validate_pdf_bytes(pdf_bytes)
    assert qa.ok is True
    assert qa.page_count >= 3

    # Pillow label overlay works cleanly
    labeled_png = overlay_diagram_labels(_HEART_BYTES, title="Human Heart", labels=["Left Atrium", "Right Ventricle", "Aorta"])
    assert labeled_png != _HEART_BYTES and len(labeled_png) > len(_HEART_BYTES)

    reset_engine()


def test_history_diagram_block_uses_curated_query_and_bullet_matching(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    from pdf_templates import BulletBlock

    doc = StudyDocument(
        title="CBSE Class 10 History - The Rise of Nationalism in Europe",
        subject="Social Science",
        sub_discipline="History",
        document_type="Study Notes",
        sections=[
            StudySection("1. French Revolution", [BulletBlock(["1789 French Revolution sparked Europe."])]),
            StudySection(
                "2. Visualising the Nation",
                [
                    ParagraphBlock("Marianne and Germania personified nations."),
                    DiagramBlock(title="Visualising the Nation: Marianne (France) vs Germania (Germany)", diagram_key="marianne_germania"),
                ],
            ),
            StudySection("3. Unification of Germany and Italy", [BulletBlock(["Bismarck led German unification in 1871; Cavour unified Italy."])]),
        ],
    )

    seen_queries: list[str] = []

    def _fake_search(q: str):
        seen_queries.append(q)
        return [
            SearchCandidate(
                provider="wikimedia_commons",
                original_url="https://commons.wikimedia.org/history_visual.png",
                source_page_url="https://commons.wikimedia.org/wiki/File:History_Visual.png",
                source_name="Wikimedia Commons",
                title=f"{q} Germania Unification Sorrieu",
                creator="Public Archive",
                license_name="Public domain",
                width=800,
                height=600,
            )
        ]

    enriched, assets = enrich_study_document_with_visuals(
        doc,
        topic="The Rise of Nationalism in Europe",
        enable_web_search=True,
        cache=ImageAssetCache(cache_dir=tmp_path / "hist_cache"),
        search_fn=_fake_search,
        download_fn=lambda _u: (_HEART_BYTES, "image/png"),
        vision_verifier=_FakeVisionVerifier(),
    )
    assert len(assets) == 3
    assert all(a.origin_type == "web_verified" for a in assets)
    assert any("Philipp Veit" in q for q in seen_queries)
    assert any("German Empire 1871" in q for q in seen_queries)
    assert any("Sorrieu" in q for q in seen_queries)
    assert any("Image Sources and References" in s.heading for s in enriched.sections)
