"""Meta WhatsApp Cloud API helpers for webhook verification, media, and replies."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
from typing import Any

import requests

from coach_formatter import split_whatsapp_message

GRAPH_API_VERSION = "v21.0"
REQUEST_TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class IncomingMessage:
    """Normalized incoming WhatsApp user message."""

    sender: str
    msg_type: str
    text: str = ""
    media_id: str = ""
    mime_type: str = ""
    caption: str = ""


def verify_webhook_signature(raw_body: bytes, signature_header: str, app_secret: str) -> bool:
    """Verify Meta's X-Hub-Signature-256 HMAC header when app_secret is configured."""
    if not app_secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False

    expected = hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    provided = signature_header.split("=", 1)[1].strip()
    return hmac.compare_digest(expected, provided)


def extract_incoming_messages(payload: dict[str, Any]) -> list[IncomingMessage]:
    """Extract user text and image messages from a Meta WhatsApp webhook payload."""
    messages: list[IncomingMessage] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for msg in value.get("messages") or []:
                sender = str(msg.get("from", "")).strip()
                msg_type = str(msg.get("type", "")).strip()
                if not sender or not msg_type:
                    continue

                if msg_type == "text":
                    body = str((msg.get("text") or {}).get("body", "")).strip()
                    messages.append(IncomingMessage(sender=sender, msg_type="text", text=body))
                elif msg_type == "interactive":
                    interactive = msg.get("interactive") or {}
                    reply_obj = (
                        interactive.get("button_reply")
                        or interactive.get("list_reply")
                        or {}
                    )
                    title = str(reply_obj.get("title") or reply_obj.get("id") or "").strip()
                    messages.append(IncomingMessage(sender=sender, msg_type="text", text=title))
                elif msg_type == "image":
                    image_obj = msg.get("image") or {}
                    messages.append(
                        IncomingMessage(
                            sender=sender,
                            msg_type="image",
                            media_id=str(image_obj.get("id", "")),
                            mime_type=str(image_obj.get("mime_type", "image/jpeg")),
                            caption=str(image_obj.get("caption", "")),
                        )
                    )
                else:
                    messages.append(IncomingMessage(sender=sender, msg_type=msg_type))
    return messages


def _messages_url(phone_number_id: str) -> str:
    return f"https://graph.facebook.com/{GRAPH_API_VERSION}/{phone_number_id}/messages"


def send_text_message(
    phone_number_id: str,
    access_token: str,
    to: str,
    text: str,
) -> list[dict[str, Any]]:
    """Send one or more WhatsApp text messages via Meta Cloud API."""
    url = _messages_url(phone_number_id)
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    responses: list[dict[str, Any]] = []
    for chunk in split_whatsapp_message(text):
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": False, "body": chunk},
        }
        resp = requests.post(url, json=payload, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
        resp.raise_for_status()
        responses.append(resp.json())
    return responses


def send_template_message(
    phone_number_id: str,
    access_token: str,
    to: str,
    template_name: str,
    language_code: str = "en",
    body_params: list[str] | None = None,
) -> dict[str, Any]:
    """Send a pre-approved Meta WhatsApp template message (for scheduled daily pushes)."""
    url = _messages_url(phone_number_id)
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    template: dict[str, Any] = {
        "name": template_name,
        "language": {"code": language_code},
    }
    if body_params:
        template["components"] = [
            {
                "type": "body",
                "parameters": [{"type": "text", "text": val} for val in body_params],
            }
        ]

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": template,
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return resp.json()


def download_media(media_id: str, access_token: str) -> bytes:
    """Download media bytes from Meta Graph API using a WhatsApp media ID."""
    meta_url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{media_id}"
    headers = {"Authorization": f"Bearer {access_token}"}
    meta_resp = requests.get(meta_url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
    meta_resp.raise_for_status()
    download_url = meta_resp.json()["url"]

    media_resp = requests.get(download_url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
    media_resp.raise_for_status()
    return media_resp.content
