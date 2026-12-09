"""Unit and FastAPI webhook tests for the CBSE Class 10 WhatsApp Study Coach."""

from __future__ import annotations

from datetime import datetime
import hashlib
import hmac
import json
import os
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app import app
from coach_client import (
    AudioActionResult,
    CoachSettings,
    ask_study_coach_api,
    extract_image_prompt,
    extract_pdf_topic,
    inspect_audio_message,
    inspect_homework_file,
    inspect_homework_image,
    load_dotenv_if_present,
    needs_live_web_search,
    route_user_text,
    understand_audio_with_intent,
)
from coach_formatter import (
    IST,
    days_until_board_exam,
    format_coach_reply,
    latex_to_unicode,
    split_whatsapp_message,
)
from math_renderer import latex_to_clean_unicode, render_latex_to_png, sanitize_latex
from pdf_generator import build_study_pdf
from telegram_bot import (
    clear_seen_updates,
    extract_telegram_event,
    fetch_and_handle_updates,
    handle_telegram_event,
    whatsapp_md_to_telegram_html,
)
from whatsapp_cloud import extract_incoming_messages, verify_webhook_signature

client = TestClient(app)


def test_latex_and_countdown():
    converted = latex_to_unicode(
        r"x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}, V \propto I \implies a^2 = 5b^2"
    )
    assert "±" in converted
    assert "√(b² - 4ac)" in converted
    assert "∝" in converted
    assert "⇒" in converted

    fixed = datetime(2027, 2, 6, 6, 0, tzinfo=IST)
    assert days_until_board_exam(fixed) == 10

    chem = latex_to_unicode(
        r"6CO_2 + 6H_2O \xrightarrow[\text{Chlorophyll}]{\text{Sunlight}} C_6H_{12}O_6 + 6O_2"
    )
    assert "6CO₂ + 6H₂O" in chem
    assert "Sunlight / Chlorophyll" in chem
    assert "C₆H₁₂O₆ + 6O₂" in chem


def test_format_coach_reply_parses_structured_json():
    raw_json = json.dumps(
        {
            "title": "Ohm's Law",
            "intro": "Short board answer:",
            "sections": [
                {
                    "type": "definition",
                    "term": "Ohm's Law",
                    "definition": "Current is proportional to voltage.",
                    "formula": r"V \propto I",
                },
                {
                    "type": "step_by_step",
                    "title": "Steps",
                    "steps": [{"number": 1, "title": "Formula", "step": "Use V=IR"}],
                },
                {"type": "exam_tip", "title": "Tip", "content": "Mention constant temp."},
            ],
            "summary": "V = IR",
            "examTip": "Write SI units.",
        }
    )
    formatted = format_coach_reply(raw_json)
    assert "*Ohm's Law*" in formatted
    assert "V ∝ I" in formatted
    assert "1. *Formula:* Use V=IR" in formatted
    assert "*Examiner Tip:* Write SI units." in formatted


def test_split_whatsapp_message_chunks_cleanly():
    long_text = "\n".join(f"Line {i} " + ("x" * 60) for i in range(80))
    chunks = split_whatsapp_message(long_text, max_chars=500)
    assert len(chunks) > 1
    assert all(len(c) <= 500 for c in chunks)


def test_route_commands_and_api_forwarding():
    settings = CoachSettings(
        api_base="https://example.com/api",
        web_app_url="https://cbse-ai-study-coach-cbqj.vercel.app",
    )

    menu = route_user_text("menu", settings)
    assert "CBSE Class 10 AI Study Coach" in menu
    assert "pyq" in menu

    links = route_user_text("app", settings)
    assert "/notes-studio" in links
    assert "/tests" in links

    with patch("coach_client.ask_study_coach_api", return_value="Mocked Solution") as mock_ask:
        assert route_user_text("pyq Trigonometry", settings) == "Mocked Solution"
        assert "Trigonometry" in mock_ask.call_args.args[0]

        assert route_user_text("notes Electricity", settings) == "Mocked Solution"
        assert "Electricity" in mock_ask.call_args.args[0]


def test_webhook_verification_and_signature():
    secret = "test_secret"
    body = b'{"entry":[]}'
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    assert verify_webhook_signature(body, sig, secret) is True
    assert verify_webhook_signature(body, "sha256=bad", secret) is False
    assert verify_webhook_signature(body, "", "") is True


def test_extract_incoming_messages_text_and_image():
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {"from": "919507114920", "type": "text", "text": {"body": "pyq"}},
                                {
                                    "from": "919507114920",
                                    "type": "image",
                                    "image": {
                                        "id": "media_123",
                                        "mime_type": "image/jpeg",
                                        "caption": "Solve Q3",
                                    },
                                },
                            ]
                        }
                    }
                ]
            }
        ]
    }
    msgs = extract_incoming_messages(payload)
    assert len(msgs) == 2
    assert msgs[0].msg_type == "text" and msgs[0].text == "pyq"
    assert msgs[1].msg_type == "image" and msgs[1].media_id == "media_123"


def test_fastapi_health_and_webhook_endpoints(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "my_token")
    monkeypatch.delenv("WHATSAPP_APP_SECRET", raising=False)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    ok_verify = client.get(
        "/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "my_token", "hub.challenge": "999"},
    )
    assert ok_verify.status_code == 200
    assert ok_verify.text == "999"

    bad_verify = client.get(
        "/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "999"},
    )
    assert bad_verify.status_code == 403

    webhook_payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {"from": "919507114920", "type": "text", "text": {"body": "menu"}}
                            ]
                        }
                    }
                ]
            }
        ]
    }
    with patch("app._process_single_message") as mock_bg:
        post_resp = client.post("/webhook", json=webhook_payload)
        assert post_resp.status_code == 200
        assert post_resp.json() == {"status": "accepted"}
        mock_bg.assert_called_once()


def test_format_coach_reply_handles_fenced_and_malformed_json():
    fenced = '```json\n{"title": "Photosynthesis", "sections": [{"type": "definition", "term": "Photosynthesis", "definition": "Plants make glucose.", "formula": "6CO_2 + 6H_2O \\xrightarrow[Chlorophyll]{Sunlight} C_6H_{12}O_6 + 6O_2"}]}\n```'
    formatted = format_coach_reply(fenced)
    assert "*Photosynthesis*" in formatted
    assert "6CO₂ + 6H₂O" in formatted
    assert not formatted.startswith("{")

    truncated = '{"title": "Photosynthesis", "intro": "Plants make food using sunlight.", "sections": [{"type": "definition"'
    recovered = format_coach_reply(truncated)
    assert "Photosynthesis" in recovered
    assert "Plants make food using sunlight." in recovered
    assert '"responseType"' not in recovered
    assert not recovered.startswith("{")

    md_text = "### Heading\n\n* **Point:** Details\n\nLine 2"
    normalized = format_coach_reply(md_text)
    assert "*Heading*\n\n• *Point:* Details\n\nLine 2" == normalized


def test_ask_study_coach_api_uses_english_gemini_when_configured():
    settings = CoachSettings(
        api_base="https://example.com/api",
        web_app_url="https://cbse-ai-study-coach-cbqj.vercel.app",
        gemini_api_key="gem_test_key",
    )
    with patch("coach_client._call_gemini", return_value="*Photosynthesis*\nPlants make food.") as mock_gem:
        reply = ask_study_coach_api("What is photosynthesis?", settings)
        assert "*Photosynthesis*" in reply
        assert "clear, concise, student-friendly English" in mock_gem.call_args.args[0][0]["text"]


def test_telegram_html_and_slash_commands():
    rendered = whatsapp_md_to_telegram_html(
        "*Title* <test> `V = IR` & 2*3 _Explain Ohm's Law_ cbse_class10_coach_bot"
    )
    assert "<b>Title</b>" in rendered
    assert "&lt;test&gt;" in rendered
    assert "<code>V = IR</code>" in rendered
    assert "2*3" in rendered
    assert "<i>Explain Ohm&#x27;s Law</i>" in rendered
    assert "cbse_class10_coach_bot" in rendered

    settings = CoachSettings(
        api_base="https://example.com/api",
        web_app_url="https://cbse-ai-study-coach-cbqj.vercel.app",
    )
    assert "CBSE Class 10 AI Study Coach" in route_user_text("/start@cbse_bot", settings)
    assert "/notes Quadratic Equations" in route_user_text("/notes@cbse_bot", settings)

    with patch("coach_client.ask_study_coach_api", return_value="Mocked PYQ") as mock_ask:
        assert route_user_text("/pyq@cbse_bot Light", settings) == "Mocked PYQ"
        assert "Light" in mock_ask.call_args.args[0]


def test_telegram_event_extraction_and_webhook(monkeypatch):
    text_evt = extract_telegram_event(
        {"message": {"chat": {"id": 12345}, "text": "/start"}}
    )
    assert text_evt is not None and text_evt.event_type == "text" and text_evt.chat_id == "12345"

    id_evt = extract_telegram_event(
        {"message": {"chat": {"id": 12345}, "text": "/id@mybot"}}
    )
    assert id_evt is not None and id_evt.event_type == "id"

    photo_evt = extract_telegram_event(
        {
            "message": {
                "chat": {"id": 12345},
                "photo": [{"file_id": "small"}, {"file_id": "large_123"}],
                "caption": "Solve Q2",
            }
        }
    )
    assert photo_evt is not None and photo_evt.event_type == "image"
    assert photo_evt.file_id == "large_123"

    cb_evt = extract_telegram_event(
        {
            "callback_query": {
                "id": "cb_99",
                "data": "cmd:pyq",
                "message": {"chat": {"id": 12345}},
            }
        }
    )
    assert cb_evt is not None and cb_evt.event_type == "callback" and cb_evt.callback_id == "cb_99"

    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "sec_123")
    bad = client.post("/telegram/webhook", json={"message": {"chat": {"id": 1}, "text": "hi"}})
    assert bad.status_code == 403

    with patch("app.handle_telegram_event") as mock_tg:
        ok = client.post(
            "/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "sec_123"},
            json={"message": {"chat": {"id": 1}, "text": "/menu"}},
        )
        assert ok.status_code == 200
        assert ok.json() == {"status": "ok"}
        mock_tg.assert_called_once()


def test_telegram_handle_event(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "bot_tok")

    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.send_telegram_message") as mock_send_tg,
    ):
        evt = extract_telegram_event({"message": {"chat": {"id": 999888}, "text": "/start"}})
        assert evt is not None
        handle_telegram_event(evt, bot_token="bot_tok")
        mock_send_tg.assert_called_once()
        _, kwargs = mock_send_tg.call_args
        assert kwargs["reply_markup"] is not None


def test_dotenv_loading_and_polling_updates(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text('CUSTOM_A="val_a"\nCUSTOM_B=val_b\n', encoding="utf-8")
    monkeypatch.setenv("CUSTOM_A", "keep_existing")
    monkeypatch.delenv("CUSTOM_B", raising=False)

    load_dotenv_if_present(env_file)
    assert os.environ["CUSTOM_A"] == "keep_existing"
    assert os.environ["CUSTOM_B"] == "val_b"

    fake_resp = Mock()
    fake_resp.json.return_value = {
        "ok": True,
        "result": [
            {"update_id": 41, "message": {"chat": {"id": 555}, "text": "/start"}},
        ],
    }
    fake_resp.raise_for_status.return_value = None

    with (
        patch("telegram_bot.requests.get", return_value=fake_resp) as mock_get,
        patch("telegram_bot.handle_telegram_event") as mock_handle,
    ):
        next_offset = fetch_and_handle_updates("bot_tok", offset=40, timeout=10)
        assert next_offset == 42
        mock_get.assert_called_once()
        mock_handle.assert_called_once()


def test_pdf_generation_and_intent_extractors():
    pdf_bytes, filename = build_study_pdf(
        "Photosynthesis (2026–27)",
        "*Definition*\n"
        "**Subheading**\n"
        "6CO₂ + 6H₂O → C₆H₁₂O₆ + 6O₂ 🌱\n"
        "Zeros: α + β = -b/a, Σfx / Σf, x̄, aₙ, Radius ⊥ Tangent\n\n"
        "| Angle | 0° | 30° |\n"
        "| :--- | :--- | :--- |\n"
        "| sin θ | 0 | 1/2 |\n\n"
        "• Sunlight is trapped by chlorophyll.",
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert filename == "CBSE_Class10_Photosynthesis_2026_27.pdf"

    assert extract_pdf_topic("/pdf Photosynthesis") == "Photosynthesis"
    assert extract_pdf_topic("make a pdf of Quadratic Equations") == "Quadratic Equations"
    assert extract_pdf_topic("make a all formula sheet pdf of math in english") == "all formula sheet math in english"
    assert extract_pdf_topic("/pdf") == ""
    assert extract_pdf_topic("What is photosynthesis?") is None

    assert extract_image_prompt("/image Human heart") == "Human heart"
    assert extract_image_prompt("create an image of concave mirror ray diagram") == "concave mirror ray diagram"
    assert extract_image_prompt("draw solar system") == "solar system"
    assert extract_image_prompt("/image") == ""
    assert extract_image_prompt("Explain Ohm's Law") is None


def test_web_search_detection_and_grounding_sources():
    assert needs_live_web_search("latest CBSE Class 10 2026-27 exam pattern") is True
    assert needs_live_web_search("Explain Ohm's Law") is False

    settings = CoachSettings(
        api_base="https://example.com/api",
        web_app_url="https://cbse-ai-study-coach-cbqj.vercel.app",
        gemini_api_key="gem_key",
    )
    fake_gemini = Mock()
    fake_gemini.raise_for_status.return_value = None
    fake_gemini.json.return_value = {
        "candidates": [
            {
                "content": {"parts": [{"text": "*CBSE 2026-27 Pattern*\n50% competency questions."}]},
                "groundingMetadata": {
                    "groundingChunks": [
                        {"web": {"title": "CBSE Academic", "uri": "https://cbseacademic.nic.in"}}
                    ]
                },
            }
        ]
    }
    with patch("coach_client.requests.post", return_value=fake_gemini) as mock_post:
        reply = route_user_text("/search CBSE Class 10 2026-27 exam pattern", settings)
        assert "CBSE 2026-27 Pattern" in reply
        assert "https://cbseacademic.nic.in" in reply
        sent_payload = mock_post.call_args.kwargs["json"]
        assert sent_payload["tools"] == [{"google_search": {}}]


def test_telegram_pdf_and_image_dispatch(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "bot_tok")

    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.generate_study_pdf", return_value=(b"%PDF-1.4", "notes.pdf")) as mock_pdf,
        patch("telegram_bot.send_telegram_document") as mock_doc,
    ):
        evt = extract_telegram_event({"message": {"chat": {"id": 111}, "text": "/pdf Electricity"}})
        assert evt is not None
        handle_telegram_event(evt, bot_token="bot_tok")
        mock_pdf.assert_called_once()
        mock_doc.assert_called_once()

    with (
        patch("telegram_bot.send_chat_action"),
        patch(
            "telegram_bot.generate_study_image",
            return_value=(b"imgbytes", "image/jpeg", "Pollinations AI"),
        ) as mock_img,
        patch("telegram_bot.send_telegram_photo") as mock_photo,
    ):
        evt = extract_telegram_event(
            {"message": {"chat": {"id": 111}, "text": "create an image of human heart"}}
        )
        assert evt is not None
        handle_telegram_event(evt, bot_token="bot_tok")
        mock_img.assert_called_once()
        mock_photo.assert_called_once()


def test_latex_math_renderer_and_sanitization():
    sanitized = sanitize_latex(r"\left(x + \frac{1}{x}\right) = \sqrt{b^2 - 4ac}")
    assert r"\left" not in sanitized
    assert r"\right" not in sanitized

    rendered = render_latex_to_png(r"x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}")
    assert rendered.png_bytes is not None
    assert rendered.png_bytes.startswith(b"\x89PNG")
    assert rendered.width_px > 50 and rendered.height_px > 20
    assert "±" in rendered.fallback_unicode

    broken_cleaned = latex_to_clean_unicode(r"\left(\frac{a}{b}\right) \unknowncmd")
    assert r"\left" not in broken_cleaned
    assert r"\right" not in broken_cleaned
    assert r"\frac" not in broken_cleaned
    assert r"\unknowncmd" not in broken_cleaned

    trig_clean = latex_to_clean_unicode(r"\sin^2\theta + \cos^2\theta = 1, 30^\circ, \frac{1}{2}")
    assert "sin²θ + cos²θ = 1" in trig_clean
    assert "30°" in trig_clean
    assert "0^°" not in trig_clean
    assert "1/2" in trig_clean

    san_text = sanitize_latex(r"\text{Unique solution}")
    assert r"\mathrm{Unique\ solution}" in san_text

    # Prose-heavy equations must stay spaced Unicode rather than getting mashed in mathtext
    prose_eq = render_latex_to_png("Area of sector = (θ / 360°) × πr²")
    assert prose_eq.png_bytes is None
    assert "Area of sector = (θ / 360°) × πr²" == prose_eq.fallback_unicode

    # Truncated JSON recovery must never dump raw JSON braces into the PDF
    from pdf_templates import parse_study_document

    truncated_json = (
        '{"title": "Maths Formula Sheet", "subject": "Mathematics", "sections": ['
        '{"heading": "1. Real Numbers", "blocks": [{"type": "formula", "name": "HCF x LCM", "latex": "a \\\\times b = HCF \\\\times LCM"}]}, '
        '{"heading": "2. Polynomials", "blocks": [{"type": "definition", "term": "Zero"'
    )
    recovered_doc = parse_study_document("make a all formula in the my taex book", truncated_json)
    assert recovered_doc.title == "Maths Formula Sheet"
    assert len(recovered_doc.sections) == 1
    assert recovered_doc.sections[0].heading == "1. Real Numbers"


def test_premium_pdfs_all_five_subjects_and_long_document():
    import json

    subject_docs = [
        (
            "Maths Formula Sheet",
            json.dumps(
                {
                    "title": "CBSE Class 10 Mathematics Formula Sheet",
                    "subject": "Mathematics",
                    "document_type": "Formula Sheet",
                    "overview": "Complete NCERT formulas and solved examples.",
                    "sections": [
                        {
                            "heading": "1. Quadratic Equations",
                            "blocks": [
                                {
                                    "type": "formula",
                                    "name": "Quadratic Formula",
                                    "latex": r"x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}",
                                    "note": "Discriminant D = b² - 4ac",
                                },
                                {
                                    "type": "table",
                                    "caption": "Trigonometric Values",
                                    "headers": ["Angle", "0°", "30°", "45°", "60°", "90°"],
                                    "rows": [["sin θ", "0", "1/2", "1/√2", "√3/2", "1"]],
                                },
                                {
                                    "type": "qa",
                                    "marks": "3M",
                                    "question": "Find roots of 3x² - 4x - 4 = 0.",
                                    "formula": r"D = b^2 - 4ac = 64",
                                    "answer": "x = 2 or x = -2/3.",
                                },
                            ],
                        }
                    ],
                }
            ),
        ),
        (
            "Chemical Reactions and Photosynthesis",
            json.dumps(
                {
                    "title": "Life Processes: Photosynthesis",
                    "subject": "Science",
                    "document_type": "Study Notes",
                    "sections": [
                        {
                            "heading": "1. Autotrophic Nutrition",
                            "blocks": [
                                {
                                    "type": "definition",
                                    "term": "Photosynthesis",
                                    "definition": "Process by which green plants prepare glucose using sunlight.",
                                    "example": "Takes place in chloroplasts.",
                                },
                                {
                                    "type": "reaction",
                                    "name": "Photosynthesis Equation",
                                    "equation": r"6\text{CO}_2 + 6\text{H}_2\text{O} \xrightarrow{\text{Sunlight}} \text{C}_6\text{H}_{12}\text{O}_6 + 6\text{O}_2",
                                    "conditions": "Sunlight & Chlorophyll",
                                    "explanation": "Solar energy converts into chemical energy.",
                                },
                            ],
                        }
                    ],
                }
            ),
        ),
        (
            "Nationalism in India",
            json.dumps(
                {
                    "title": "Nationalism in India",
                    "subject": "Social Science",
                    "document_type": "Revision Guide",
                    "sections": [
                        {
                            "heading": "1. Freedom Movement Timeline",
                            "blocks": [
                                {
                                    "type": "timeline",
                                    "title": "Major Events (1919–1931)",
                                    "events": [
                                        {"year": "1919", "event": "Rowlatt Act & Jallianwala Bagh"},
                                        {"year": "1930", "event": "Dandi Salt March"},
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ),
        ),
        (
            "English Grammar Tenses",
            json.dumps(
                {
                    "title": "Tenses & Reported Speech",
                    "subject": "English",
                    "document_type": "Study Notes",
                    "sections": [
                        {
                            "heading": "1. Present Perfect Tense",
                            "blocks": [
                                {
                                    "type": "grammar",
                                    "rule": "Use has/have + V3 for completed actions linked to present.",
                                    "structure": "Subject + has/have + Past Participle (V3)",
                                    "examples": ["She has finished her homework."],
                                }
                            ],
                        }
                    ],
                }
            ),
        ),
        (
            "Hindi Grammar Alankar",
            json.dumps(
                {
                    "title": "हिंदी व्याकरण — अलंकार",
                    "subject": "Hindi",
                    "document_type": "Study Notes",
                    "overview": "काव्य की शोभा बढ़ाने वाले तत्व अलंकार कहलाते हैं।",
                    "sections": [
                        {
                            "heading": "1. अनुप्रास अलंकार",
                            "blocks": [
                                {
                                    "type": "grammar",
                                    "rule": "जहाँ एक ही वर्ण की आवृत्ति बार-बार हो, वहाँ अनुप्रास अलंकार होता है।",
                                    "examples": ["तरनि तनूजा तट तमाल तरुवर बहु छाए।"],
                                }
                            ],
                        }
                    ],
                }
            ),
        ),
    ]

    for topic, content in subject_docs:
        pdf_bytes, filename = build_study_pdf(topic, content)
        assert pdf_bytes.startswith(b"%PDF-")
        assert filename.endswith(".pdf")
        assert len(pdf_bytes) > 5000

    # Long multi-page document stress test (14 sections with formulas)
    long_sections = [
        {
            "heading": f"{i}. Chapter {i} Key Formula",
            "blocks": [
                {"type": "formula", "name": f"Identity {i}", "latex": rf"a_{i}^2 + b_{i}^2 = c_{i}^2"},
                {"type": "bullets", "items": [f"Point {j} for chapter {i} explanation." for j in range(1, 5)]},
            ],
        }
        for i in range(1, 15)
    ]
    long_pdf, _ = build_study_pdf(
        "Complete Class 10 Long Revision Guide",
        json.dumps({"title": "Complete Class 10 Long Revision Guide", "subject": "Mathematics", "sections": long_sections}),
    )
    assert long_pdf.startswith(b"%PDF-")
    assert len(long_pdf) > 20000


def test_geometry_latex_markdown_and_image_formatting():
    raw_gemini_reply = (
        "### **Problem Statement**\n"
        "In the given figure, **MNOP is a parallelogram and AB || MP. Prove that QC || PO**.\n\n"
        "---\n\n"
        "### **Key Formulas & Concepts Used**\n"
        "1. **Basic Proportionality Theorem (BPT):**\n"
        r"$$\text{If } DE \parallel BC \text{ in } \triangle ABC, \text{ then } \frac{AD}{DB} = \frac{AE}{EC}$$"
        "\n\n"
        "2. **Properties of a Parallelogram:**\n"
        r"$$\text{MN \parallel PO \text{ and } MP \parallel NO}$$"
        "\n\n"
        "* **MNOP** is a parallelogram, which means:\n"
        r"* $MN \parallel PO$ (or $MQ \parallel PO$), $\angle A = 90^\circ$, $\therefore x = 2 \cdot 3$"
    )
    formatted = format_coach_reply(raw_gemini_reply)
    assert "$$" not in formatted
    assert "$" not in formatted
    assert "\\text" not in formatted
    assert "\\parallel" not in formatted
    assert "\\triangle" not in formatted
    assert "\\frac" not in formatted
    assert "###" not in formatted
    assert "---" not in formatted
    assert "**" not in formatted
    assert "*Problem Statement*" in formatted
    assert "If DE ∥ BC in △ABC, then AD/DB = AE/EC" in formatted
    assert "MN ∥ PO and MP ∥ NO" in formatted
    assert "• *MNOP* is a parallelogram, which means:" in formatted
    assert "• MN ∥ PO (or MQ ∥ PO), ∠A = 90°, ∴ x = 2 · 3" in formatted

    html_out = whatsapp_md_to_telegram_html(formatted)
    assert "<b>Problem Statement</b>" in html_out
    assert "<b>MNOP</b>" in html_out
    assert "*<b>" not in html_out
    assert "2 * 3" in whatsapp_md_to_telegram_html("2 * 3 + 4 * 5")

    settings = CoachSettings(
        api_base="https://example.com/api",
        web_app_url="https://cbse-ai-study-coach-cbqj.vercel.app",
        gemini_api_key="gem_key",
    )
    with patch("coach_client._call_gemini", return_value=raw_gemini_reply):
        img_reply = inspect_homework_image(b"fake_jpg", "image/jpeg", "Solve it", settings)
    assert "$$" not in img_reply
    assert "\\frac" not in img_reply
    assert "AD/DB = AE/EC" in img_reply
    assert "*Problem Statement*" in img_reply

    with patch("coach_client._call_gemini", return_value=r"$\sin^2\theta + \cos^2\theta = 1$"):
        txt_reply = inspect_homework_file(
            b"Prove sin^2 theta + cos^2 theta = 1",
            "text/plain",
            "Solve",
            settings,
            filename="question.txt",
        )
    assert "sin²θ + cos²θ = 1" in txt_reply
    assert "$" not in txt_reply


def test_telegram_document_upload_and_reply_message_handling(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "bot_tok")
    monkeypatch.setenv("GEMINI_API_KEY", "gem_tok")

    # 1. Uploaded PDF document is extracted and inspected cleanly.
    pdf_evt = extract_telegram_event(
        {
            "message": {
                "chat": {"id": 42},
                "document": {
                    "file_id": "doc_pdf_1",
                    "file_name": "worksheet.pdf",
                    "mime_type": "application/pdf",
                    "file_size": 1024,
                },
                "caption": "Solve Q1",
            }
        }
    )
    assert pdf_evt is not None
    assert pdf_evt.event_type == "document"
    assert pdf_evt.file_id == "doc_pdf_1"
    assert pdf_evt.mime_type == "application/pdf"

    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=b"%PDF-1.4 sample") as mock_dl,
        patch("telegram_bot.inspect_homework_file", return_value="*Solution*\nAD/DB = AE/EC") as mock_inspect,
        patch("telegram_bot.send_telegram_message") as mock_send,
    ):
        handle_telegram_event(pdf_evt, bot_token="bot_tok")
        mock_dl.assert_called_once_with("bot_tok", "doc_pdf_1")
        mock_inspect.assert_called_once()
        assert "AD/DB = AE/EC" in mock_send.call_args.args[2]

    # 2. Replying to a previous bot message passes reply context without falsely triggering search.
    reply_text_evt = extract_telegram_event(
        {
            "message": {
                "chat": {"id": 42},
                "text": "Explain step 2 in simple words",
                "quote": {"text": "MN ∥ PO"},
                "reply_to_message": {
                    "message_id": 88,
                    "from": {"id": 999, "is_bot": True},
                    "text": "CBSE 2026-27 Pattern: Step 1: MN ∥ PO. Step 2: Apply BPT.",
                },
            }
        }
    )
    assert reply_text_evt is not None
    assert reply_text_evt.event_type == "text"
    assert "MN ∥ PO" in reply_text_evt.reply_to_text
    assert "Step 2: Apply BPT." in reply_text_evt.reply_to_text

    with (
        patch("telegram_bot.send_chat_action"),
        patch("coach_client._call_gemini", return_value="*Step 2 Explained*\nIn △AOB, OM/MA = OP/PB.") as mock_gem,
        patch("telegram_bot.send_telegram_message") as mock_send,
    ):
        handle_telegram_event(reply_text_evt, bot_token="bot_tok")
        prompt_sent = mock_gem.call_args.args[0][0]["text"]
        assert "Replied-to message context:" in prompt_sent
        assert "Step 2: Apply BPT." in prompt_sent
        assert "Explain step 2 in simple words" in prompt_sent
        assert mock_gem.call_args.kwargs.get("use_search") is False
        assert "Step 2 Explained" in mock_send.call_args.args[2]

    # 3. Replying to an earlier photo message re-inspects that photo with the new follow-up text.
    reply_photo_evt = extract_telegram_event(
        {
            "message": {
                "chat": {"id": 42},
                "text": "Now solve Q3 from this photo",
                "reply_to_message": {
                    "message_id": 89,
                    "photo": [{"file_id": "old_small"}, {"file_id": "old_large"}],
                    "caption": "Solve Q1",
                },
            }
        }
    )
    assert reply_photo_evt is not None
    assert reply_photo_evt.reply_to_file_id == "old_large"
    assert reply_photo_evt.reply_to_caption == "Solve Q1"

    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=b"img_bytes") as mock_dl,
        patch("telegram_bot.inspect_homework_file", return_value="*Q3 Solution*\nx = 5") as mock_inspect,
        patch("telegram_bot.send_telegram_message") as mock_send,
    ):
        handle_telegram_event(reply_photo_evt, bot_token="bot_tok")
        mock_dl.assert_called_once_with("bot_tok", "old_large")
        assert mock_inspect.call_args.args[2] == "Now solve Q3 from this photo"
        assert mock_inspect.call_args.kwargs["reply_context"] == "Solve Q1"
        assert "Q3 Solution" in mock_send.call_args.args[2]

    # 4. Replying with "make a pdf of this" derives topic and passes replied content to PDF generator.
    reply_pdf_evt = extract_telegram_event(
        {
            "message": {
                "chat": {"id": 42},
                "text": "make a pdf of this",
                "reply_to_message": {
                    "message_id": 90,
                    "text": "*Triangles BPT Notes*\nIf DE ∥ BC in △ABC, then AD/DB = AE/EC.",
                },
            }
        }
    )
    assert reply_pdf_evt is not None
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.generate_study_pdf", return_value=(b"%PDF-1.4", "bpt.pdf")) as mock_pdf,
        patch("telegram_bot.send_telegram_document") as mock_doc,
    ):
        handle_telegram_event(reply_pdf_evt, bot_token="bot_tok")
        assert mock_pdf.call_args.args[0] == "Triangles BPT Notes"
        assert "AD/DB = AE/EC" in mock_pdf.call_args.kwargs["source_context"]
        mock_doc.assert_called_once()


def test_telegram_audio_voice_multilingual_and_deduplication(monkeypatch):
    clear_seen_updates()
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "bot_tok")
    monkeypatch.setenv("GEMINI_API_KEY", "gem_tok")
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET", raising=False)

    # 1. Telegram voice note, audio file, and audio document are all extracted as event_type="audio"
    voice_evt = extract_telegram_event(
        {
            "update_id": 9001,
            "message": {
                "chat": {"id": 77},
                "voice": {"file_id": "voice_1", "mime_type": "audio/ogg", "file_size": 4096},
            },
        }
    )
    assert voice_evt is not None
    assert voice_evt.event_type == "audio"
    assert voice_evt.file_id == "voice_1"
    assert voice_evt.mime_type == "audio/ogg"
    assert voice_evt.update_id == 9001

    mp3_evt = extract_telegram_event(
        {
            "update_id": 9002,
            "message": {
                "chat": {"id": 77},
                "audio": {
                    "file_id": "audio_mp3_1",
                    "file_name": "pregunta.mp3",
                    "mime_type": "audio/mpeg",
                    "file_size": 8192,
                },
                "caption": "Explica paso a paso",
            },
        }
    )
    assert mp3_evt is not None
    assert mp3_evt.event_type == "audio"
    assert mp3_evt.file_name == "pregunta.mp3"
    assert mp3_evt.mime_type == "audio/mpeg"

    doc_audio_evt = extract_telegram_event(
        {
            "update_id": 9003,
            "message": {
                "chat": {"id": 77},
                "document": {
                    "file_id": "doc_m4a_1",
                    "file_name": "japanese_doubt.m4a",
                    "mime_type": "application/octet-stream",
                    "file_size": 2048,
                },
            },
        }
    )
    assert doc_audio_evt is not None
    assert doc_audio_evt.event_type == "audio"
    assert doc_audio_evt.file_id == "doc_m4a_1"

    # 2. Audio inspection allows any language in the world and preserves native script output
    settings = CoachSettings(
        api_base="https://example.com/api",
        web_app_url="https://cbse-ai-study-coach-cbqj.vercel.app",
        gemini_api_key="gem_tok",
    )
    japanese_reply = "*聞いた内容:* 「オームの法則を説明してください。」\n\n*説明:*\n電圧 V は電流 I に比例します（V = IR）。"
    with patch("coach_client._call_gemini", return_value=japanese_reply) as mock_gem:
        out = inspect_audio_message(b"OggS_audio_bytes", "audio/ogg", "", settings)
        parts_sent = mock_gem.call_args.args[0]
        assert "ANY language or dialect in the world" in parts_sent[0]["text"]
        assert parts_sent[1]["inline_data"]["mime_type"] == "audio/ogg"
        assert "聞いた内容" in out
        assert "V = IR" in out

    # MP3 via inspect_homework_file (e.g. replying to an audio message) normalizes audio/mpeg -> audio/mp3
    spanish_reply = "*Escuchado:* ¿Qué es la fotosíntesis?\n\nLas plantas usan luz solar para producir glucosa."
    with patch("coach_client._call_gemini", return_value=spanish_reply) as mock_gem:
        out_es = inspect_homework_file(
            b"ID3_mp3_bytes",
            "audio/mpeg",
            "Responde en español",
            settings,
            filename="pregunta.mp3",
        )
        parts_sent = mock_gem.call_args.args[0]
        assert parts_sent[1]["inline_data"]["mime_type"] == "audio/mp3"
        assert "fotosíntesis" in out_es

    # 3. Large audio (> 12 MB) uses Gemini Files API upload rather than oversized inline_data
    with (
        patch("coach_client._upload_gemini_media_file", return_value="https://generativelanguage.googleapis.com/v1beta/files/abc123") as mock_upload,
        patch("coach_client._call_gemini", return_value="*Heard:* Long lecture\n\nSummary here.") as mock_gem,
    ):
        large_bytes = b"a" * (12 * 1024 * 1024 + 10)
        large_out = inspect_audio_message(large_bytes, "audio/x-wav", "", settings, filename="lecture.wav")
        mock_upload.assert_called_once()
        assert mock_upload.call_args.args[1] == "audio/wav"
        parts_sent = mock_gem.call_args.args[0]
        assert parts_sent[1]["file_data"]["file_uri"].endswith("/abc123")
        assert "Summary here." in large_out

    # 4. Telegram handle_telegram_event processes audio instead of sending the "unsupported" menu
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=b"OggS_bytes") as mock_dl,
        patch(
            "telegram_bot.understand_audio_with_intent",
            return_value=AudioActionResult(
                action="reply",
                transcript="Explain Ohm's Law",
                reply_text="*Heard:* Explain Ohm's Law\n\nV = IR",
            ),
        ) as mock_audio,
        patch("telegram_bot.send_telegram_message") as mock_send,
    ):
        handle_telegram_event(voice_evt, bot_token="bot_tok")
        mock_dl.assert_called_once_with("bot_tok", "voice_1")
        mock_audio.assert_called_once()
        sent_text = mock_send.call_args.args[2]
        assert "V = IR" in sent_text
        assert "Right now I support" not in sent_text

    # 5. Webhook deduplicates repeated update_id deliveries so the bot never replies twice
    webhook_update = {
        "update_id": 9010,
        "message": {
            "chat": {"id": 77},
            "voice": {"file_id": "voice_dup", "mime_type": "audio/ogg", "file_size": 500},
        },
    }
    with patch("app.handle_telegram_event") as mock_bg:
        r1 = client.post("/telegram/webhook", json=webhook_update)
        r2 = client.post("/telegram/webhook", json=webhook_update)
        assert r1.status_code == 200 and r2.status_code == 200
        mock_bg.assert_called_once()

    # 6. Polling advances offset even if one update raises an error, and ignores duplicate update_ids
    poll_resp = Mock()
    poll_resp.raise_for_status.return_value = None
    poll_resp.json.return_value = {
        "ok": True,
        "result": [
            {"update_id": 9020, "message": {"chat": {"id": 77}, "text": "hello"}},
            {"update_id": 9020, "message": {"chat": {"id": 77}, "text": "hello"}},
            {"update_id": 9021, "message": {"chat": {"id": 77}, "text": "world"}},
        ],
    }
    with (
        patch("telegram_bot.requests.get", return_value=poll_resp),
        patch("telegram_bot.handle_telegram_event", side_effect=[RuntimeError("network blip"), None]) as mock_poll_handle,
    ):
        next_offset = fetch_and_handle_updates("bot_tok", offset=9020, timeout=5)
        assert next_offset == 9022
        assert mock_poll_handle.call_count == 2


def test_audio_and_text_file_pdf_image_search_integration(monkeypatch):
    clear_seen_updates()
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "bot_tok")
    monkeypatch.setenv("GEMINI_API_KEY", "gem_tok")

    settings = CoachSettings(
        api_base="https://example.com/api",
        web_app_url="https://cbse-ai-study-coach-cbqj.vercel.app",
        gemini_api_key="gem_tok",
    )

    # 1. understand_audio_with_intent parses JSON intent for "make a PDF of Class 10 chapter Life Processes"
    pdf_intent_json = json.dumps(
        {
            "action": "pdf",
            "target": "Class 10 Chapter Life Processes",
            "transcript": "Make a PDF of Class 10 chapter Life Processes",
            "uses_attached_context": False,
            "reply_text": "",
        }
    )
    with patch("coach_client._call_gemini", return_value=pdf_intent_json):
        res = understand_audio_with_intent(b"OggS_voice", "audio/ogg", "", settings)
        assert res.action == "pdf"
        assert res.target == "Class 10 Chapter Life Processes"

    # 2. Voice/audio message requesting a PDF triggers full PDF creation & delivery
    audio_pdf_evt = extract_telegram_event(
        {
            "update_id": 9101,
            "message": {
                "chat": {"id": 88},
                "voice": {"file_id": "voice_pdf_1", "mime_type": "audio/ogg", "file_size": 2048},
            },
        }
    )
    assert audio_pdf_evt is not None
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=b"OggS_voice"),
        patch("coach_client._call_gemini", return_value=pdf_intent_json),
        patch("telegram_bot.generate_study_pdf", return_value=(b"%PDF-1.4", "life_processes.pdf")) as mock_pdf,
        patch("telegram_bot.send_telegram_document") as mock_doc,
    ):
        handle_telegram_event(audio_pdf_evt, bot_token="bot_tok")
        assert mock_pdf.call_args.args[0] == "Class 10 Chapter Life Processes"
        mock_doc.assert_called_once()

    # 3. Uploading a .txt file with caption "make a pdf of Class 10 chapter Life Processes" uses its text as source_context
    txt_content = b"Life Processes Notes\nNutrition, Respiration, Transportation, Excretion in humans and plants."
    txt_caption_evt = extract_telegram_event(
        {
            "update_id": 9102,
            "message": {
                "chat": {"id": 89},
                "document": {
                    "file_id": "txt_doc_1",
                    "file_name": "life_processes.txt",
                    "mime_type": "text/plain",
                    "file_size": len(txt_content),
                },
                "caption": "make a pdf of Class 10 chapter Life Processes",
            },
        }
    )
    assert txt_caption_evt is not None
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=txt_content),
        patch("telegram_bot.generate_study_pdf", return_value=(b"%PDF-1.4", "life_processes.pdf")) as mock_pdf,
        patch("telegram_bot.send_telegram_document") as mock_doc,
    ):
        handle_telegram_event(txt_caption_evt, bot_token="bot_tok")
        assert mock_pdf.call_args.args[0] == "Class 10 chapter Life Processes"
        assert "Nutrition, Respiration" in mock_pdf.call_args.kwargs["source_context"]
        mock_doc.assert_called_once()

    # 4. Sharing a .txt file first, then sending an audio message "make a pdf of this" (without swipe-reply)
    txt_only_evt = extract_telegram_event(
        {
            "update_id": 9103,
            "message": {
                "chat": {"id": 90},
                "document": {
                    "file_id": "txt_doc_2",
                    "file_name": "chapter6_life_processes.txt",
                    "mime_type": "text/plain",
                    "file_size": len(txt_content),
                },
            },
        }
    )
    assert txt_only_evt is not None
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=txt_content),
        patch("telegram_bot.inspect_homework_file", return_value="*Summary*\nFour life processes."),
        patch("telegram_bot.send_telegram_message"),
    ):
        handle_telegram_event(txt_only_evt, bot_token="bot_tok")

    followup_audio_evt = extract_telegram_event(
        {
            "update_id": 9104,
            "message": {
                "chat": {"id": 90},
                "voice": {"file_id": "voice_pdf_2", "mime_type": "audio/ogg", "file_size": 1024},
            },
        }
    )
    assert followup_audio_evt is not None
    vague_audio_pdf_json = json.dumps(
        {
            "action": "pdf",
            "target": "",
            "transcript": "Make a PDF of this text file",
            "uses_attached_context": True,
            "reply_text": "",
        }
    )
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=b"OggS_voice_2"),
        patch("coach_client._call_gemini", return_value=vague_audio_pdf_json),
        patch("telegram_bot.generate_study_pdf", return_value=(b"%PDF-1.4", "life_processes.pdf")) as mock_pdf,
        patch("telegram_bot.send_telegram_document") as mock_doc,
    ):
        handle_telegram_event(followup_audio_evt, bot_token="bot_tok")
        assert mock_pdf.call_args.args[0] == "Life Processes Notes"
        assert "Nutrition, Respiration" in mock_pdf.call_args.kwargs["source_context"]
        mock_doc.assert_called_once()

    # 5. Replying "make a pdf of this" (text) directly to an uploaded text file
    reply_txt_pdf_evt = extract_telegram_event(
        {
            "update_id": 9105,
            "message": {
                "chat": {"id": 91},
                "text": "make a pdf of this",
                "reply_to_message": {
                    "message_id": 201,
                    "document": {
                        "file_id": "replied_txt_1",
                        "file_name": "life_processes.txt",
                        "mime_type": "text/plain",
                        "file_size": len(txt_content),
                    },
                },
            },
        }
    )
    assert reply_txt_pdf_evt is not None
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=txt_content),
        patch("telegram_bot.generate_study_pdf", return_value=(b"%PDF-1.4", "life_processes.pdf")) as mock_pdf,
        patch("telegram_bot.send_telegram_document") as mock_doc,
    ):
        handle_telegram_event(reply_txt_pdf_evt, bot_token="bot_tok")
        assert mock_pdf.call_args.args[0] == "Life Processes Notes"
        assert "Nutrition, Respiration" in mock_pdf.call_args.kwargs["source_context"]
        mock_doc.assert_called_once()

    # 6. Voice message asking for diagram image or web search routes properly
    audio_img_evt = extract_telegram_event(
        {
            "update_id": 9106,
            "message": {
                "chat": {"id": 92},
                "voice": {"file_id": "voice_img_1", "mime_type": "audio/ogg", "file_size": 1000},
            },
        }
    )
    assert audio_img_evt is not None
    img_intent_json = json.dumps(
        {
            "action": "image",
            "target": "Human heart labeled diagram",
            "transcript": "Draw human heart diagram",
            "uses_attached_context": False,
            "reply_text": "",
        }
    )
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=b"OggS_img"),
        patch("coach_client._call_gemini", return_value=img_intent_json),
        patch("telegram_bot.generate_study_image", return_value=(b"img", "image/jpeg", "Pollinations AI")) as mock_img,
        patch("telegram_bot.send_telegram_photo") as mock_photo,
    ):
        handle_telegram_event(audio_img_evt, bot_token="bot_tok")
        mock_img.assert_called_once()
        mock_photo.assert_called_once()

    audio_search_evt = extract_telegram_event(
        {
            "update_id": 9107,
            "message": {
                "chat": {"id": 93},
                "voice": {"file_id": "voice_search_1", "mime_type": "audio/ogg", "file_size": 1000},
            },
        }
    )
    assert audio_search_evt is not None
    search_intent_json = json.dumps(
        {
            "action": "search",
            "target": "CBSE Class 10 2026-27 latest exam pattern",
            "transcript": "Search latest CBSE 2026-27 exam pattern",
            "uses_attached_context": False,
            "reply_text": "",
        }
    )
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.download_telegram_file", return_value=b"OggS_search"),
        patch("coach_client._call_gemini", return_value=search_intent_json),
        patch("telegram_bot.ask_study_coach_api", return_value="*CBSE 2026-27 Pattern*\nUpdated.") as mock_ask,
        patch("telegram_bot.send_telegram_message") as mock_send,
    ):
        handle_telegram_event(audio_search_evt, bot_token="bot_tok")
        assert mock_ask.call_args.kwargs["use_search"] is True
        assert "Updated." in mock_send.call_args.args[2]
