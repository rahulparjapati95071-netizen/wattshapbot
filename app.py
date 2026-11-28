"""24/7 FastAPI webhook server bridging Meta WhatsApp Cloud API & Class 10 AI Coach."""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from coach_client import (
    CoachSettings,
    build_menu_text,
    inspect_homework_image,
    route_user_text,
)
from coach_formatter import days_until_board_exam
from whatsapp_cloud import (
    IncomingMessage,
    download_media,
    extract_incoming_messages,
    send_text_message,
    verify_webhook_signature,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("whatsapp_coach")

app = FastAPI(title="CBSE Class 10 AI Study Coach — WhatsApp Bot")


def _process_single_message(msg: IncomingMessage) -> None:
    """Resolve a student's WhatsApp message and reply via Meta Cloud API."""
    access_token = os.environ.get("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    if not access_token or not phone_number_id:
        logger.error("Missing WHATSAPP_ACCESS_TOKEN or WHATSAPP_PHONE_NUMBER_ID.")
        return

    settings = CoachSettings.from_env()
    try:
        if msg.msg_type == "text":
            reply = route_user_text(msg.text, settings)
        elif msg.msg_type == "image" and msg.media_id:
            image_bytes = download_media(msg.media_id, access_token)
            reply = inspect_homework_image(image_bytes, msg.mime_type, msg.caption, settings)
        else:
            reply = (
                "Abhi main text questions aur homework photos support karta hoon.\n\n"
                + build_menu_text(settings.web_app_url)
            )
    except Exception:
        logger.exception("Failed generating study coach reply for %s", msg.sender)
        reply = (
            "Abhi AI server busy ya wake-up mode mein hai (30 sec baad try karein), "
            f"ya seedha web app use karein: {settings.web_app_url}/ai-coach"
        )

    try:
        send_text_message(phone_number_id, access_token, msg.sender, reply)
    except Exception:
        logger.exception("Failed sending WhatsApp reply to %s", msg.sender)


@app.get("/")
@app.get("/health")
def health() -> dict[str, Any]:
    """Health check endpoint for Render and uptime monitors."""
    return {
        "status": "ok",
        "service": "cbse-class10-whatsapp-coach",
        "days_to_boards": days_until_board_exam(),
    }


@app.get("/webhook", response_class=PlainTextResponse)
def verify_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
) -> str:
    """Verify Meta WhatsApp Cloud API webhook subscription."""
    expected_token = os.environ.get("WHATSAPP_VERIFY_TOKEN", "").strip()
    if hub_mode == "subscribe" and expected_token and hub_verify_token == expected_token:
        return hub_challenge
    raise HTTPException(status_code=403, detail="Webhook verification failed.")


@app.post("/webhook")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks) -> dict[str, str]:
    """Accept incoming Meta WhatsApp webhook events and process replies asynchronously."""
    raw_body = await request.body()
    app_secret = os.environ.get("WHATSAPP_APP_SECRET", "").strip()
    signature = request.headers.get("X-Hub-Signature-256", "")

    if not verify_webhook_signature(raw_body, signature, app_secret):
        raise HTTPException(status_code=403, detail="Invalid webhook signature.")

    payload = await request.json()
    for msg in extract_incoming_messages(payload):
        background_tasks.add_task(_process_single_message, msg)

    return {"status": "accepted"}
