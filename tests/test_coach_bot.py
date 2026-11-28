"""Unit and FastAPI webhook tests for the CBSE Class 10 WhatsApp Study Coach."""

from __future__ import annotations

from datetime import datetime
import hashlib
import hmac
import json
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app import app
from coach_client import CoachSettings, route_user_text
from coach_formatter import (
    IST,
    days_until_board_exam,
    format_coach_reply,
    latex_to_unicode,
    split_whatsapp_message,
)
from daily_push import main as daily_push_main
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


def test_daily_push_dry_run_and_send(monkeypatch, capsys):
    with patch("daily_push.ask_study_coach_api", return_value="*PYQ:* State Lenz Law"):
        assert daily_push_main(["--dry-run"]) == 0
        out = capsys.readouterr().out
        assert "CBSE Class 10 Daily Board Booster" in out
        assert "State Lenz Law" in out

        monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "tok")
        monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "12345")
        monkeypatch.setenv("DEFAULT_RECIPIENT_PHONE", "919507114920")
        monkeypatch.delenv("WHATSAPP_TEMPLATE_NAME", raising=False)

        with patch("daily_push.send_text_message") as mock_send:
            assert daily_push_main(["--send"]) == 0
            mock_send.assert_called_once()
