"""Phase 8 end-to-end staging test: voice Life Processes PDF with web images, RAG, DB, and Telegram delivery."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from coach_client import AudioActionResult
from database.repository import get_or_create_telegram_user, list_conversation_history
from database.session import get_db_session, init_database, reset_engine
from image_research.types import SearchCandidate
from pdf_engine.pdf_quality_check import validate_pdf_bytes
from rag.embeddings import DeterministicHashEmbeddingProvider
from rag.ingestion import ingest_directory
from telegram_bot import clear_seen_updates, extract_telegram_event, handle_telegram_event


def _make_diagram_png() -> bytes:
    img = Image.new("RGB", (640, 420), (240, 248, 255))
    draw = ImageDraw.Draw(img)
    for x in range(30, 610, 35):
        draw.line([(x, 30), (x, 390)], fill=(180, 200, 225), width=1)
    draw.rectangle([70, 60, 570, 360], outline=(20, 43, 79), width=4)
    draw.ellipse([180, 110, 460, 310], fill=(13, 148, 136), outline=(20, 43, 79), width=3)
    draw.text((220, 200), "LIFE PROCESSES DIAGRAM", fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_end_to_end_voice_life_processes_pdf_with_web_images_and_db(tmp_path: Path, monkeypatch):
    clear_seen_updates()
    db_url = f"sqlite:///{(tmp_path / 'staging.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "staging_bot_tok")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    reset_engine()
    init_database(db_url)

    # Seed starter NCERT RAG knowledge pack
    kb_dir = Path(__file__).resolve().parents[1] / "knowledge_base" / "class10"
    with get_db_session(db_url) as session:
        ingest_directory(session, kb_dir, embedding_provider=DeterministicHashEmbeddingProvider())

    sample_png = _make_diagram_png()
    candidates = [
        SearchCandidate(
            provider="wikimedia_commons",
            original_url="https://commons.wikimedia.org/life_processes.png",
            source_page_url="https://commons.wikimedia.org/wiki/File:Life_Processes.png",
            source_name="Wikimedia Commons",
            title="Human Digestive Respiratory Heart Nephron Photosynthesis Diagram",
            creator="Wikimedia Contributor",
            license_name="CC BY-SA 4.0",
            width=800,
            height=600,
        )
    ]

    structured_life_processes = {
        "title": "CBSE Class 10 Science - Life Processes",
        "subject": "Science",
        "sub_discipline": "Biology",
        "document_type": "Study Notes",
        "overview": "Complete Class 10 NCERT notes on Nutrition, Respiration, Transportation, and Excretion.",
        "sections": [
            {
                "heading": "1. Autotrophic Nutrition & Photosynthesis",
                "blocks": [
                    {"type": "paragraph", "text": "Green plants synthesize glucose using CO2, water, sunlight, and chlorophyll."},
                    {"type": "diagram", "title": "Photosynthesis in Chloroplast", "diagram_key": "photosynthesis", "caption": "Photosynthesis"},
                ],
            },
            {
                "heading": "2. Human Heart & Double Circulation",
                "blocks": [
                    {"type": "paragraph", "text": "The four-chambered human heart separates oxygenated and deoxygenated blood."},
                ],
            },
        ],
    }

    import json
    sent_docs: list[tuple[bytes, str, str]] = []

    def _fake_send_doc(token, chat_id, doc_bytes, filename, caption=""):
        sent_docs.append((doc_bytes, filename, caption))
        return {"ok": True}

    evt = extract_telegram_event(
        {
            "update_id": 99001,
            "message": {
                "chat": {"id": 888777},
                "from": {"id": 888777, "username": "class10_student", "first_name": "Aarav", "language_code": "en"},
                "voice": {"file_id": "voice_life_proc", "mime_type": "audio/ogg", "file_size": 4096},
            },
        }
    )
    assert evt is not None and evt.event_type == "audio"

    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=b"OggS-fake-voice"),
        patch(
            "telegram_bot.understand_audio_with_intent",
            return_value=AudioActionResult(
                action="pdf",
                target="Class 10 Science Life Processes",
                transcript="Make Class 10 Science Life Processes complete notes PDF with all important diagrams in easy English.",
            ),
        ),
        patch("coach_client._call_gemini", return_value=json.dumps(structured_life_processes)),
        patch("image_research.image_search.search_educational_images", return_value=candidates),
        patch("image_research.image_download.download_image_bytes", return_value=(sample_png, "image/png")),
        patch("telegram_bot.send_telegram_document", side_effect=_fake_send_doc),
        patch("telegram_bot._send_or_update_progress", return_value=101),
        patch("telegram_bot._delete_message_quietly"),
    ):
        handle_telegram_event(evt, bot_token="staging_bot_tok")

    assert len(sent_docs) == 1
    pdf_bytes, filename, caption = sent_docs[0]
    assert filename.startswith("CBSE_Class10_") and filename.endswith(".pdf")
    assert "Life Processes" in caption
    qa = validate_pdf_bytes(pdf_bytes)
    assert qa.ok is True
    assert qa.page_count >= 3

    with get_db_session(db_url) as session:
        user, _ = get_or_create_telegram_user(session, telegram_user_id=888777)
        _, msg_total = list_conversation_history(session, user_id=user.id)
        assert msg_total >= 1

    reset_engine()
